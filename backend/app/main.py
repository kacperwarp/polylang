import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI

from app.api import meta, sets
from app.config import get_settings
from app.db import engine
from app.errors import register_error_handlers
from app.llm.base import load_provider
from app.ratelimit import SlidingWindowLimiter

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")


@asynccontextmanager
async def lifespan(app: FastAPI):
    settings = get_settings()
    app.state.provider = load_provider(settings)
    app.state.limiter = SlidingWindowLimiter(settings.rate_limit_per_ip_per_hour, window_seconds=3600)
    logging.getLogger(__name__).info(
        "LLM provider: %s (%s)", app.state.provider.name, app.state.provider.model
    )
    try:
        yield
    finally:
        await engine.dispose()


app = FastAPI(title="PolyLang API", version="2.0.0", lifespan=lifespan)
register_error_handlers(app)
app.include_router(meta.router)
app.include_router(sets.router)
