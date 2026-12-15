# PolyLang

[![CI](https://github.com/kacperwarp/polylang/actions/workflows/ci.yml/badge.svg)](https://github.com/kacperwarp/polylang/actions/workflows/ci.yml)
[![Quality gate](https://sonarcloud.io/api/project_badges/measure?project=kacperwarp_polylang&metric=alert_status)](https://sonarcloud.io/summary/new_code?id=kacperwarp_polylang)

AI-assisted vocabulary builder. Pick the language you are learning, the language of translations and a situation ("checking in at a hotel"), and PolyLang generates words or phrases with translations, transliteration for non-Latin scripts and audio playback. Every set gets its own shareable link, and more words can be added to it, up to 40.

The interface is available in English and Polish. Eight languages are offered, in any pair: English (British and American), Polish, German, French, Spanish, Italian and Russian.

**Live demo:** https://polylang-web.niceground-0a816c2c.switzerlandnorth.azurecontainerapps.io, running on Azure with Gemini 3.5 Flash-Lite. The apps sleep when nobody uses them, so the first page may take a few seconds. Generation is limited per visitor and per day ([how it is deployed](#deployment-on-azure)).

![A set of Spanish words with English translations](.github/screenshot.png)

> This is a rewrite of a project I started in 2023, in high school. See [History](#history).

## Quick start

Requirements: [Docker](https://docs.docker.com/get-docker/) with Compose v2.24+.

```bash
docker compose up --build
```

Open http://localhost:3000. Without an API key the app runs in **demo mode** and shows sample restaurant vocabulary.

## Connect a real AI model (Gemini, free)

1. Open [Google AI Studio](https://aistudio.google.com/apikey), sign in with a Google account and click **Create API key**.
2. Copy the example settings and paste your key:
   ```bash
   cp .env.example .env
   ```
   ```dotenv
   LLM_PROVIDER=gemini
   LLM_API_KEY=paste-your-key-here
   ```
3. Restart:
   ```bash
   docker compose up -d
   ```

That's it: the "Demo mode" note disappears and words match the topic you type. The free tier allows roughly 500 sets a day. `.env` is git-ignored, and the key stays in the backend, never in the browser.

Limits, costs, terms for EU users and troubleshooting: [More about Gemini](#more-about-gemini).

## How it works

```
browser ──► Next.js (TypeScript) ──/api/* rewrite──► FastAPI (Python) ──► LLM (Gemini / mock)
            view only                                      │
            server components ──── internal URL ──────────►│
                                                       PostgreSQL
```

| Part | Stack | Responsibility |
|---|---|---|
| `backend/` | FastAPI, Pydantic, SQLAlchemy 2 (async), Alembic, psycopg 3 | validation, LLM calls, response processing, limits, storage |
| `frontend/` | Next.js 16 (App Router), React 19, TypeScript, next-intl | rendering only: no route handlers, no server actions |
| `db` | PostgreSQL 18 | sets, words, a log of every model call |

## Key decisions

- **All logic lives in the backend.** The frontend calls `/api/*` on its own origin; `next.config.ts` rewrites it to FastAPI, so there is no CORS and the API key never reaches the browser. Server components (the `/zestaw/{id}` page) call FastAPI directly at `API_INTERNAL_URL`. The rewrite target is fixed at build time, so Docker passes it as a build argument.
- **Structured output, not text parsing.** The model gets a JSON Schema and must answer with matching JSON. The answer is still validated with Pydantic, because a schema reduces mistakes but does not rule them out.
- **Response processing is a separate, pure module** ([`processing.py`](backend/app/processing.py)): validate → clean (whitespace, list numbering, quotes, empty and garbled items) → drop case-insensitive duplicates → trim. [`generation.py`](backend/app/generation.py) adds one retry on invalid JSON, one top-up request (with the list of words already used) when items are missing, and a timeout.
- **One provider interface.** `LLM_PROVIDER=gemini` imports `app/llm/gemini.py`; adding OpenAI or Claude means adding one file with a `create_provider(settings)` function. The default `mock` provider returns real restaurant vocabulary, so the app works without a key; such sets are stored with `demo = true` and shown as "Demo sample: restaurant", never under the topic the user typed.
- **The prompt is data-driven** ([`system_prompt.md`](backend/app/llm/system_prompt.md)). User input is sent as a JSON object, never pasted into the instruction, and the instruction tells the model to treat the context as a topic only.
- **One language list** in [`languages.py`](backend/app/languages.py). 19 languages are defined, but only the `ENABLED` ones are offered: checks with Gemini 3.5 Flash-Lite showed mistakes (wrong articles, invented words), so the MVP keeps languages that were tested; the others stay defined so older sets still render. The backend accepts only enabled codes, the frontend gets them from `/api/languages` and as an enum in the generated TypeScript types; a test checks that every code has a name in both translation files. Two variants of one language (en-GB and en-US) never form a pair.
- **Types from OpenAPI.** `frontend/openapi.json` is exported from FastAPI and `openapi-typescript` generates `src/lib/api-types.ts`. CI fails if either is out of date.
- **Error codes, not messages.** The API answers e.g. `{"error": {"code": "RATE_LIMITED", "fields": []}}`; the frontend translates the code. No stack traces or provider messages reach users or logs with secrets.
- **Interface language** comes from a cookie, or from `Accept-Language` on the first visit, so server-rendered pages are in the right language straight away. No locale prefix in URLs keeps shared links language-neutral.
- **Adding words to a set** (`POST /api/sets/{id}/words`) sends the terms the set already has as an exclusion list and drops any repeats from the answer. A set stops at 40 items; then the user starts a new one. A row lock keeps concurrent additions from colliding.
- **Model "thinking"** is set to `medium` (`LLM_THINKING_LEVEL`). In our checks it removed most mistakes of the default `minimal` level for about one extra second per set; the number of requests (the free-tier limit) does not change.
- **Every model call is logged** in `generations` (provider, model, tokens, estimated cost, status, duration), including failed calls and retries. Prices per token are configuration, not code.
- **The proxy waits longer than the backend.** Next.js cuts proxied requests after 30 s by default; `experimental.proxyTimeout` is raised to 150 s, so a slow model ends in a proper `LLM_TIMEOUT` error instead of a bare 500.

### Limits and the client IP behind the proxy

- A per-IP sliding-window limit (in memory; fine for one API process, would move to Redis for several) and a global daily limit counted in the database, so it survives restarts. Both are configurable.
- Next.js rewrites forward the browser's own `X-Forwarded-For` header but **do not add the client address** (checked with Next.js 16.4). The API therefore trusts `X-Forwarded-For` only from the web container (`FORWARDED_ALLOW_IPS` in `docker-compose.yml`) and Uvicorn takes the right-most untrusted address.
- In production an edge proxy (Caddy, nginx or the hosting platform) in front of Next.js must append the real client address to `X-Forwarded-For`; then a spoofed value from the browser is ignored. In the local Docker setup there is no edge proxy, so all browsers share one per-IP bucket unless they send the header themselves. That is acceptable locally and the daily limit still caps costs.

## Deployment on Azure

The demo runs on Azure Container Apps. It was set up by hand with the Azure CLI; describing it as code (Bicep) and deploying from GitHub Actions is the next step.

```
browser ──HTTPS──► polylang-web (public) ──HTTP, inside the environment──► polylang-api (internal) ──TLS──► PostgreSQL
```

| Part | Azure service | Settings |
|---|---|---|
| `polylang-web` | Container App, external ingress | 0.25 vCPU, 0.5 GiB, scales to zero |
| `polylang-api` | Container App, internal ingress: only reachable from the web app | 0.25 vCPU, 0.5 GiB, scales to zero, at most 1 replica (the per-IP limit is kept in memory) |
| database | Azure Database for PostgreSQL, Flexible Server | Burstable B1ms, 32 GB, PostgreSQL 18 |
| images | GitHub Container Registry (`ghcr.io/kacperwarp/polylang-api`, `-web`) | public, built for `linux/amd64` |

- **Secrets** (the database URL with its password and the Gemini key) are Container Apps secrets, passed to the API as environment variables. They are not in the repository or the images.
- **The frontend finds the API by its app name**, `http://polylang-api`. The rewrite target is fixed at build time, so the web image is built with `--build-arg API_INTERNAL_URL=http://polylang-api`.
- **Client IP:** the Azure edge proxy appends the real client address to `X-Forwarded-For`, and every hop after it has a private address. The API therefore sets `FORWARDED_ALLOW_IPS` to the private ranges, and the per-IP limit counts each visitor separately.
- **Costs:** the apps scale to zero, and B1ms is covered by Azure's free PostgreSQL allowance for 12 months. Model calls have a daily limit.

Releasing a new version: [docs/release.md](docs/release.md).

## Development

### Run with hot reload

For working on the code: changes show up without rebuilding the images. To just run the app, use the [Quick start](#quick-start).

```bash
docker compose up -d db                       # PostgreSQL only

cd backend
uv sync
uv run alembic upgrade head
uv run uvicorn app.main:app --reload          # http://localhost:8000

# in a second terminal, from the repository root
cd frontend
npm ci --ignore-scripts
npm run dev                                   # http://localhost:3000
```

After changing API models: `uv run python -m app.export_openapi ../frontend/openapi.json` in `backend/`, then `npm run gen:api` in `frontend/`.

### Tests and checks

```bash
# backend (needs the db container; tests use a separate polylang_test database)
cd backend
uv run pytest
uv run ruff check . && uv run ruff format --check .

# frontend
cd ../frontend
npm test            # Vitest + Testing Library
npm run lint
npm run typecheck
npm run format:check
npm run build
```

The backend tests never call a real model: they use the `mock` provider, a scripted provider (invalid JSON, duplicates, missing items, timeouts, provider errors) and a fake Gemini client. GitHub Actions ([ci.yml](.github/workflows/ci.yml)) runs all of the above, checks that the OpenAPI schema and generated types are up to date, and starts the whole stack with Docker Compose for a smoke test.

### Code and security scans

- **[SonarQube Cloud](https://sonarcloud.io/project/overview?id=kacperwarp_polylang)** analyses the code after every push. Valid findings are fixed; the ones left on purpose, such as the password of the local development database, are marked there with a reason.
- **[Trivy](https://trivy.dev)** runs in GitHub Actions and scans the lock files and both Docker images. The build fails on a high or critical vulnerability that already has a fix.
- **Smaller attack surface:** the images install system security updates and do not contain `pip` or `npm`, which the running apps do not need. Third-party actions are pinned to a commit.

## Data model

| Table | Columns |
|---|---|
| `sets` | `id` (UUID), `learn_language`, `translation_language`, `context`, `kind`, `demo`, `created_at` |
| `words` | `set_id`, `position`, `term`, `translation`, `transliteration` |
| `generations` | `id`, `provider`, `model`, `input_tokens`, `output_tokens`, `cost_usd`, `status`, `duration_ms`, `created_at`, `set_id` (NULL when the call failed) |

User accounts can be added later with a `users` table and a nullable `sets.user_id`.

SQL for cost, latency and failure rate per model: [docs/cost-queries.md](docs/cost-queries.md).

## More about Gemini

### Settings

All optional, in `.env` (see [`.env.example`](.env.example)):

| Variable | Default | Meaning |
|---|---|---|
| `LLM_MODEL` | `gemini-3.5-flash-lite` | Any Gemini model that supports structured output. |
| `LLM_THINKING_LEVEL` | `medium` | `minimal`, `low`, `medium` or `high`. Higher levels made fewer language mistakes in our checks and add about a second. |
| `LLM_TIMEOUT_SECONDS` | `30` | Per model call. Above 35, raise `proxyTimeout` in `frontend/next.config.ts` too (150 s). |
| `LLM_PRICE_INPUT_PER_MTOK`, `LLM_PRICE_OUTPUT_PER_MTOK` | `0` | USD per 1M tokens, used for the cost estimate in `generations`. Gemini 3.5 Flash-Lite paid tier: `0.30` and `2.50`. |
| `RATE_LIMIT_PER_IP_PER_HOUR` | `20` | Generations per client per hour. |
| `DAILY_GENERATION_LIMIT` | `500` | Model calls per day for the whole app (retries included). |

### Free tier, costs and terms

- **Free tier.** Google no longer lists the numbers in its docs; independent readings from autumn 2026 report about **500 requests a day and 10–15 a minute** for Gemini 3.5 Flash-Lite. Your exact limits are at https://aistudio.google.com/rate-limit. The daily quota resets at midnight Pacific time. One set is usually one request; the thinking level does not change the count.
- **Cost on the paid tier.** About 450 input tokens and 800–1,200 output tokens (including "thinking") per set of 10 words, so **about $0.003 per set**, or roughly 300 sets per dollar. Check real numbers with the [cost queries](docs/cost-queries.md).
- **Users in the EEA, Switzerland or the UK.** The Gemini API Additional Terms (effective March 23, 2026) say: *"You may use only Paid Services when making API Clients available to users in the European Economic Area, Switzerland, or the United Kingdom."* Running PolyLang for yourself with your own key is fine on the free tier. If you host it for other people there, enable billing in your Google Cloud project, set a budget alert and keep the app limits low.

### Troubleshooting

Check the logs with `docker compose logs api --tail 50`. The key is never logged.

| Symptom | In the logs | Fix |
|---|---|---|
| `api` container does not start | `LLM_API_KEY is required` | `LLM_PROVIDER=gemini` is set without a key. |
| `api` container does not start | `Unknown LLM_PROVIDER` | Allowed values: `mock`, `gemini`. |
| "The AI model is temporarily unavailable" | `HTTP 400` | Usually an invalid key. Copy it again, without spaces or quotes. |
| same | `HTTP 401` / `HTTP 403` | Expired key or no access for the project. Create a new key. |
| same | `HTTP 404` | Unknown model name in `LLM_MODEL`. |
| same | `HTTP 429` | Gemini rate limit or quota reached. Wait a minute or until the daily reset. |
| same | `HTTP 500` / `HTTP 503` | Google-side problem. Try again later. |
| "The model took too long to answer" | `timeout` in `generations` | Raise `LLM_TIMEOUT_SECONDS`. |
| "The model returned an invalid answer" | `Invalid LLM output` | Invalid JSON twice in a row. Try again or another model. |
| Changes in `.env` have no effect | – | Use `docker compose up -d`; `docker compose restart` does not reload `.env`. |

### Adding another provider (OpenAI, Claude, …)

Add one file, `backend/app/llm/<name>.py`, and set `LLM_PROVIDER=<name>`. The file needs a `create_provider(settings)` function returning an object with `name`, `model` and `async generate(prompt) -> LlmResponse`. Use [`gemini.py`](backend/app/llm/gemini.py) as the template: send `prompt.system`, `prompt.user_message` and the JSON Schema `prompt.response_schema` using the provider's structured-output feature, and turn SDK errors into `LlmProviderError` without the response body. Validation, cleanup, retries, cost logging and limits are shared.

## Project layout

```
backend/
  app/
    api/            HTTP endpoints (sets, languages, meta, health)
    llm/            provider interface, mock and Gemini providers, prompt
    processing.py   validation and cleanup of model answers
    generation.py   retry, top-up and timeout around model calls
    languages.py    the single list of supported languages
    models.py       SQLAlchemy tables; alembic/ holds migrations
  tests/
frontend/
  messages/         pl.json and en.json
  src/app/          pages: / and /zestaw/[id]
  src/components/   form, language picker, word cards, …
  src/lib/          API client, generated types, speech, recent sets
  tests/
docs/               release steps, cost queries
docker-compose.yml
```

## History

I started PolyLang in 2023, in high school, soon after ChatGPT came out. The first version was a React + Vite app that called the OpenAI API (gpt-3.5-turbo) straight from the browser and asked for word pairs separated by commas. The model did not always keep that format, and turning its text into a reliable list was the part I could not solve then. The version in the git history therefore shows a fixed sample list. It still won an award in a school competition, and the [2023 site](https://papaya-peony-79cef0.netlify.app) is still online.

In 2026 I came back to the idea and rewrote it from scratch:

- the model is called by a FastAPI backend, so the API key never reaches the browser and usage can be limited;
- the model answers in JSON that matches a schema, and every answer is validated and cleaned, instead of parsing free text;
- sets are stored in PostgreSQL and get their own links;
- tests run without a real model, and the app is deployed on Azure.

| 2023 | 2026 |
|---|---|
| ![The 2023 version: a form and a fixed list of English words](.github/screenshot-2023.png) | ![The 2026 version: a form and generated word cards](.github/screenshot.png) |

## Not in this stage

Quizzes, texts using the words and user accounts.
