#!/bin/sh
# ==============================================================================
# MediNexus AI API v2 - Production Container Entrypoint
# Validates production runtime conditions and forwards OS signals to Uvicorn
# ==============================================================================
set -e

# Pre-flight environment check
if [ "$ENVIRONMENT" = "production" ]; then
    if [ -z "$JWT_SECRET" ] || [ "$JWT_SECRET" = "change-me-in-production-at-least-32-chars-long-secret" ]; then
        echo "[WARN] [SECURITY] JWT_SECRET is unset or using development fallback in production mode." >&2
    fi
    if [ -z "$DATABASE_URL" ] && [ -z "$POSTGRES_SERVER" ]; then
        echo "[WARN] [CONFIG] Neither DATABASE_URL nor POSTGRES_SERVER is configured." >&2
    fi
fi

# Pass control directly to CMD (replaces shell PID with uvicorn for graceful SIGTERM)
exec "$@"
