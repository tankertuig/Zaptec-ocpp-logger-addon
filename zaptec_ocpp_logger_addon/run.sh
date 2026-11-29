#!/usr/bin/with-contenv bash
set -e
OPTIONS=/data/options.json
export HA_URL="$(jq -r '.ha_url' "$OPTIONS")"
export HA_TOKEN="$(jq -r '.ha_token' "$OPTIONS")"
export ENERGY_ENTITY="$(jq -r '.energy_entity' "$OPTIONS")"
export TX_ENTITY="$(jq -r '.transaction_entity' "$OPTIONS")"
export POWER_ENTITY="$(jq -r '.power_entity' "$OPTIONS")"
export POLL_SECONDS="$(jq -r '.poll_seconds' "$OPTIONS")"
exec python -u /app/logger.py
