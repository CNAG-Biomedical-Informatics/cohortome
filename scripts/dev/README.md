# Development identity providers

## Keycloak (isolated synthetic test)

Uses Keycloak 26.8.2, loopback port 8186 and a separate Compose project. It does
not reuse OmicsDM's running realm, users, clients or code-of-conduct extension.
The fixture credentials are public, invented test values. Never deploy this
realm or `start-dev` configuration for research users.

```bash
docker compose -p cohortome-oidc-test -f scripts/dev/docker-compose.keycloak.yml up -d
# Wait until http://127.0.0.1:8186/realms/cohortome-test/.well-known/openid-configuration responds.
COHORTOME_TEST_KEYCLOAK=1 PYTHONPATH=.deps:. python3 -m pytest -q tests/test_keycloak_browser.py
docker compose -p cohortome-oidc-test -f scripts/dev/docker-compose.keycloak.yml down
```

The browser test starts COHORTome on port 8016 with a disposable runtime, verifies
enrollment and permissions, rejects an unenrolled user, and checks local logout.
Install the project's test dependencies and Playwright Chromium first. The realm
is ephemeral; no persistent volume or existing user profile is used.

## Dex

This directory contains a local Dex OpenID Connect provider for COHORTome
development.

Start Dex from the repository root:

```bash
docker compose -f scripts/dev/docker-compose.dex.yml up
```

Then start COHORTome with OIDC auth:

```bash
export COHORTOME_AUTH_MODE=oidc
export COHORTOME_OIDC_PROVIDER_NAME=Dex
export COHORTOME_OIDC_ISSUER=http://127.0.0.1:5556/dex
export COHORTOME_OIDC_CLIENT_ID=cohortome
export COHORTOME_OIDC_CLIENT_SECRET=cohortome-secret
export COHORTOME_OIDC_REDIRECT_URI=http://127.0.0.1:8000/auth/oidc/callback
export COHORTOME_AUTH_LOCAL_FALLBACK=true
export COHORTOME_SESSION_SECRET="$(python3 -c 'import secrets; print(secrets.token_urlsafe(32))')"
PYTHONPATH=.deps uvicorn app.main:app --host 127.0.0.1 --port 8000 --reload
```

Dev login:

- email: `manuel.rueda@cnag.eu`
- password: `password`

COHORTome still uses `state/auth/users.json` for authorization. Link an enabled
COHORTome account explicitly to issuer `http://127.0.0.1:5556/dex` and subject
`cohortome-dev-mrueda` in Admin > Users. Email matching is not supported.
This example's local fallback is for development only; disable it for OIDC-only use.
