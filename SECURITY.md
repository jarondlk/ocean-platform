# Security Policy

## Reporting a Vulnerability

Do not open a public issue for a suspected vulnerability or include secrets,
tokens, private datasets, or exploit details in public discussion.

Use the repository's private GitHub security-advisory reporting flow when it is
available. If private reporting is unavailable, contact the maintainers through
an established private project channel and include:

- the affected commit or version;
- the vulnerable route or component;
- the minimum steps needed to reproduce the issue;
- the expected and observed security boundary;
- whether any credentials or real data may have been exposed.

The maintainers should acknowledge a report privately, assess its severity,
prepare a fix without disclosing exploit details, rotate affected credentials,
and publish an advisory after users have a safe upgrade path.

## Supported Version

Security fixes are made for the version that runs at oceaninfobio.com, on the default
branch. Older commits and the previous site (tag `v0.7.8-legacy`) are not maintained.

## Security Documentation

How the site is operated, released and restored: [`docs/RUNBOOK.md`](docs/RUNBOOK.md).
How dev and live are kept apart:
[`deploy/gcp-v1/dev-environment/README.md`](deploy/gcp-v1/dev-environment/README.md).
[`docs/SECURITY.md`](docs/SECURITY.md) describes the previous site.
