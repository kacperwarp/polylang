# Releasing a new version

How the demo is set up: [Deployment on Azure](../README.md#deployment-on-azure). Publishing needs write access to the images and to the Azure subscription.

Example for the frontend, with the next tag. Run it from the repository root:

```bash
docker buildx build --platform linux/amd64 --build-arg API_INTERNAL_URL=http://polylang-api \
  -t ghcr.io/kacperwarp/polylang-web:v2 --push ./frontend
az containerapp update -g polylang -n polylang-web --image ghcr.io/kacperwarp/polylang-web:v2
```

The API is released the same way from `./backend`, without the build argument. Migrations run when the API container starts.
