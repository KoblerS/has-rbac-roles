---
title: Sessions & persistent groups
---

# What persists across restarts

OIDC proves the identity at login. Home Assistant then creates its own access and refresh tokens for the HA session. The integration separately stores verified group names for dashboard and role decisions.

| Data | Storage/behavior |
| --- | --- |
| Raw OIDC ID token / access token | Used during the login flow; not durably stored by this integration. |
| Verified OIDC groups | `/config/.storage/auth_oidc.group_memberships`, with verification time and provider/client/claim context. |
| HA authentication and refresh-token data | Managed by HA under `/config/.storage/auth`. |
| Client credentials and integration settings | Managed by HA in its configuration entries. |
| Original HA groups before scoped changes | Stored for restoration when scope management ends. |

## Normal HA restarts

Verified memberships are loaded before scoped permissions are reconciled. Existing HA sessions can retain their roles without another OIDC login.

After the first upgrade to this feature, complete one successful OIDC login to seed the cache. Older versions did not save group memberships, so they cannot be reconstructed from an old HA session alone.

A cached membership can authorize an existing HA session. It cannot authenticate a new OIDC login or replace token validation.

## Changes in the identity provider

A successful OIDC login replaces the stored groups, including an empty list or removed groups. Refreshing a HA access token does not query Keycloak for new memberships. Existing sessions use the last verified groups until another OIDC login occurs.

## Changes in the integration

Client credentials and authentication settings apply immediately for new sign-ins. The running OIDC client is replaced, and unfinished login states are canceled so they cannot finish with mixed settings. Start a fresh login attempt after changing these settings.

Changing the provider/client identity or group claim separates the membership context and may require fresh verification. Changing a secret for the same client does not itself create a new membership context.

Installing new plugin code still needs one HA restart. The temporary, unfinished OIDC login state is intentionally not a durable authenticated session.
