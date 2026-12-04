# Keep a separate internal worker credential across restarts and upgrades.
# This is a one-way derivation; the worker never receives the owner setup secret.
export APP_AD5X_WORKER_SECRET="$(printf '%s' "ad5x-link-worker-v1:${APP_PASSWORD}" | sha256sum | cut -d ' ' -f1)"
