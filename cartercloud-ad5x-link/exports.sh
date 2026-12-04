# Umbrel sources exports before APP_PASSWORD is assigned. Use its seeded,
# app-specific derivation directly; the worker never receives the owner secret.
export APP_AD5X_WORKER_SECRET="$(derive_entropy 'app-cartercloud-ad5x-link-worker-v1')"
