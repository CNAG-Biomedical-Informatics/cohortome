---
title: Institutional sign-in (OIDC)
---

# Institutional sign-in (OIDC)

**Optional, Web only.** Use this when your institution requires single sign-on.
Otherwise, keep [local accounts](./local-auth-and-groups).

OIDC verifies identity. COHORTome still controls roles, groups and dataset
permissions. Users must already have enabled COHORTome accounts; provider login
does not automatically create them.

## Configure

Ask your identity-service administrator to register COHORTome as an OIDC client.
Add these settings to the deployment's private environment file:

```dotenv
COHORTOME_AUTH_MODE=oidc
COHORTOME_OIDC_PROVIDER_NAME=Institutional sign-in
COHORTOME_OIDC_ISSUER=https://identity.example.org
COHORTOME_OIDC_CLIENT_ID=your-client-id
COHORTOME_OIDC_CLIENT_SECRET=your-client-secret
COHORTOME_OIDC_REDIRECT_URI=https://cohortome.example.org/auth/oidc/callback
COHORTOME_PUBLIC_BASE_URL=https://cohortome.example.org
```

The callback must exactly match the URL registered with the provider.
Each COHORTome account must match the provider's identity by
**issuer + subject**, not email. SAML or LDAP services need an OIDC bridge.

## Keycloak

1. In your chosen realm, create an **OpenID Connect** client for COHORTome.
2. Enable **Client authentication** and **Standard flow**. Disable direct access
   grants and implicit flow; set the PKCE method to **S256**.
3. Register the exact callback URL above, without wildcards. Copy the client
   secret into the deployment environment, not the browser or repository.
4. Set the issuer to `https://identity.example.org/realms/YOUR-REALM` and the
   provider name to `Keycloak`. Configure MFA in Keycloak if required.
5. In **Admin > Users**, create an institutional account, or edit an existing
   account to retain its username and saved work. Under **Institutional identity**,
   enter that issuer and the Keycloak user's **ID** as the subject. Save.

For a fresh deployment, seed its first administrator through the private
`COHORTOME_LOCAL_USERS_JSON` setting with `username`, `role: "admin"`,
`auth_source: "oidc"`, `external_issuer` and `external_subject`. No local password
is needed. Seeding only applies before the user store exists.

**Keycloak authenticates; COHORTome authorizes.** Provider roles/groups do not
grant COHORTome privileges. Unenrolled or disabled accounts are rejected.
Keep `COHORTOME_AUTH_LOCAL_FALLBACK=false` for an OIDC-only deployment.
This configuration does not connect COHORTome to OmicsDM or alter its realm.

Use HTTPS in production and set `COHORTOME_PUBLIC_BASE_URL` to the HTTPS app URL
so session cookies are Secure. Plain HTTP is accepted only for loopback testing.

COHORTome verifies the ID-token signature, issuer, audience, expiry and nonce.
Sessions expire no later than the ID token or one hour; users can sign in again
through Keycloak. Signing out clears the COHORTome session, **not** the shared
Keycloak session. Back-channel logout and immediate provider-side revocation are
not implemented; disabling an account in COHORTome blocks its next request.

Apply the configuration to both web and worker services. With Docker, use
`docker compose ... up -d`, not just `restart`.

## Changing an existing installation

1. Back up the runtime and configuration.
2. Keep the runtime directory, session secret and existing usernames.
3. Explicitly link each account's issuer and subject to the new provider.
4. If your policy permits, set `COHORTOME_AUTH_LOCAL_FALLBACK=true` temporarily
   and verify that an administrator has a working local password.
5. Test OIDC in a separate browser session. Confirm the username, dataset access
   and existing saved work before disabling temporary fallback.

Returning to local login requires a local password on the **same** account.
Editing bootstrap settings does not update an existing user database.

For an isolated synthetic Keycloak test, see the
[development recipe](https://github.com/CNAG-Biomedical-Informatics/cohortome/blob/main/scripts/dev/README.md).
