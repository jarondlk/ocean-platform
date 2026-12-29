# Deployment configuration

- Operating the live site: [docs/RUNBOOK.md](../docs/RUNBOOK.md).
- `gcp-v1/` — OCEAN v1 cloud configuration, runbooks and CLI automation.
- `gcp/beta/` — OCEAN v1 image packagers, data preparation and smoke checks.
- `gcp/` (top level) — history of the legacy v0.7 GCP deployment; its
  templates were removed on 2026-12-03 and live in tag `v0.7.8-legacy`.
- `compose/ollama.yml` — optional local Ollama overlay.

The root `compose.yml` is the local PostgreSQL service (`podman compose up -d`).
The legacy application compose files (`compose/app.yml`, `compose/production.yml`)
and `env/production.example` are in tag `v0.7.8-legacy`.
