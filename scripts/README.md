# Scripts

The OCEAN v1 operator and contract tools. Nothing here runs automatically.
The legacy v0.7 pipeline, acquisition and database scripts were removed from
`main` on 2026-12-03; they remain in tag `v0.7.8-legacy`.

| Script | Purpose |
| --- | --- |
| `bootstrap_dev.sh` | Create the local `.venv` from the hashed dev lock. |
| `gcloud_beta.sh` | Run `gcloud` as the beta automation identity (see `AGENTS.md` and `deploy/gcp-v1/CLI_AUTOMATION.md`). |
| `render_gcp_v1.py` | Validate and render the v1 Cloud configuration locally; never applies resources. |
| `build_source_register.py` | Build `catalogue_sources/register.json`, the reviewed provenance register shown in the Context Catalog. |
| `save_catalogue_summary.py` | Save the `POST /catalogue/summary` response as `catalogue_sources/catalogue_summary.json`, shipped with each API release. |
| `export_catalogue_types.py` | Generate `frontend-v1/src/catalogue-contract.generated.ts` from the catalogue schema; `--check` in CI. |
| `export_context_catalogue.py` | Generate the C08 shared catalogue JSON Schema; `--check` in CI. |
| `export_catalogue_examples.py` | Generate the C08 valid/invalid wire examples; `--check` in CI. |
| `export_catalogue_snapshot.py` | Generate the C09 snapshot schema and synthetic examples; `--check` in CI. |
| `export_catalogue_adapter.py` | Generate the C10 frozen adapter schema and examples (contract tests). |
| `export_sst_catalogue.py` | Generate the C11 SST catalogue schema and examples (contract tests). |
| `export_edna_catalogue.py` | Generate the C12 eDNA catalogue schema and examples (contract tests). |
| `export_scientific_catalogue.py` | Generate the C13 scientific index contract and examples (contract tests). |
