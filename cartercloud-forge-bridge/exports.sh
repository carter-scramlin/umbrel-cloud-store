# Use the dependency's resolved data location, including moved app storage.
# Earlier umbrelOS releases keep data in the app directory.
export APP_FORGE_PANCAKE_DATA="${UMBREL_ROOT}/app-data/cartercloud-pancakeslicer/data"
if [[ -n "${SCRIPT_APP_DATA_ROOTS:-}" ]]; then
  APP_FORGE_PANCAKE_DATA="$(printf '%s' "$SCRIPT_APP_DATA_ROOTS" | jq -er --arg fallback "$APP_FORGE_PANCAKE_DATA" '.["cartercloud-pancakeslicer"] // $fallback')"
fi
