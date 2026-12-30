---
title: OIDC setup wizard
---

# Connect your identity provider

Register a client in your identity provider before starting the HA wizard. The callback URL is:

```text
https://YOUR-HA-HOST/auth/oidc/callback
```

Use the actual public or local URL that the browser uses to reach Home Assistant. Keep an existing local administrator login available while verifying the connection.

## 1. Choose a provider

The wizard offers Authentik, Authelia, Pocket ID and generic OpenID Connect. For Keycloak, select **OpenID Connect (SSO)** and follow the [Keycloak client and group-mapper instructions](keycloak.md).

## 2. Enter the discovery URL

Use your provider's OpenID configuration endpoint. The wizard fetches discovery metadata and the JSON Web Key Set before continuing.

For Keycloak:

```text
https://YOUR-KEYCLOAK-HOST/realms/YOUR-REALM/.well-known/openid-configuration
```

If validation fails, check the host, realm, network access and TLS certificate before proceeding.

## 3. Enter client credentials

Choose the client type that matches your identity provider:

| Client type | Client secret | Login protection |
| --- | --- | --- |
| Public | Not used | PKCE is enabled by default. |
| Confidential | Required | Client authentication plus PKCE. |

For Confidential, copy the secret from the provider's client credentials page. The field is masked. Do not paste a secret into an issue, screenshot or chat.

## 4. Configure authentication options

Provider-specific group-mapping options appear when the selected provider supports them in the wizard. These map groups to the initial HA account role; they are separate from our dashboard roles.

For generic OIDC/Keycloak, use [dashboard role scopes](roles.md) to assign global HA permissions. The Keycloak dedicated group mapper can supply the `groups` claim without the wizard requesting a separate groups scope.

**Automatic user linking** links an OIDC identity to an existing HA account using an exact username match. Leave it disabled unless you are deliberately migrating accounts. **Prevent creation of new HA users** requires an existing linked or linkable account.

## Change settings later

Open **Configure** on the integration:

- **Client credentials** changes the client ID, type and secret.
- **Authentication settings** changes available group mappings and linking behavior.
- Dashboard role options manage access independently.

A blank confidential-secret edit keeps the existing secret. Switching to Public removes it. Settings apply immediately to new logins; unfinished login attempts are canceled and must be restarted. Existing HA sessions remain connected.
