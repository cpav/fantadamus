#!/bin/sh
# The endpoint's app under uvicorn, which the Lambda Web Adapter runs and forwards each request to
# (mvp-online design C4; ADR-0003).
exec python3 -m uvicorn --factory fantadamus.mcp.endpoint:app --host 127.0.0.1 --port "${AWS_LWA_PORT:-8080}" --log-level warning
