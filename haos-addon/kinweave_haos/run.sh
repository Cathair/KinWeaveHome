#!/command/with-contenv bashio
set -euo pipefail

bashio::log.info "Starting KinWeave Home Assistant Bridge 0.1.0"
bashio::log.info "Ingress panel: port 8099; machine API: port 8098 (bearer token required)"

if [[ -z "${SUPERVISOR_TOKEN:-}" ]]; then
  bashio::log.error "SUPERVISOR_TOKEN is missing. Check homeassistant_api: true in config.yaml."
  exit 1
fi

exec python3 -u -m app.server
