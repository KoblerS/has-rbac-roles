---
title: Troubleshooting
---

# Troubleshoot login and missing dashboards

Use **My access** for group/role status and **Settings → System → Logs** for login errors. Never include a full JWT, client secret or HA refresh token in an issue.

## `401 unauthorized_client` / invalid client credentials

The identity provider rejected the token exchange.

For Keycloak, verify:

1. The discovery URL refers to the same realm as the client.
2. Client ID is the **Client ID**, not a display name or internal UUID.
3. **Client authentication ON** matches **Confidential** in HA, with the current secret from that client's Credentials tab.
4. **Client authentication OFF** matches **Public** in HA.
5. The configured callback URL is your actual HA URL ending in `/auth/oidc/callback`.

Save through **Configure → Client credentials** and start a new login. On current versions this applies live. If you just updated the plugin, first restart HA to load the new code.

## Login succeeds, but My access shows no groups

An identity provider account's group membership does not guarantee a groups claim in the ID token/userinfo. Add the [Keycloak group mapper](keycloak.md#add-a-group-membership-mapper), assign it to the client and sign in through OIDC again.

Compare `guests` with `/guests`. **Full group path OFF** produces simple names; otherwise match the full path exactly.

## Groups are present, but no matching roles

Check the role's **OIDC groups** values, including case and whitespace. For direct assignments, select the correct HA account: an OIDC login can create a separate account when automatic linking is disabled.

Confirm that **Allowed dashboards** contains the intended dashboard, then enable dashboard RBAC. A role with an empty dashboard selection grants no dashboard access.

## A permitted dashboard does not appear

Check **My access → Allowed dashboards** for a note about administrator-only or sidebar settings. Turn off HA's dashboard **Require admin / Only administrators** setting if ordinary users need to see that dashboard.

Reload the browser if its panel list is stale. Administrators retain dashboard API access; an Administrator role is unsuitable for restricting someone to one dashboard.

## Energy, Activity, History or Media are still visible

A Dashboard-only assignment hides system panels. A matching User, Read only or Administrator role keeps them visible. Check all roles in My access. The owner retains full navigation.

This is sidebar filtering; it does not revoke the underlying system-panel API rights.

## Endless loading / `Cannot read properties of undefined (reading 'url_path')`

Older versions could remove the default HA panel without a valid router fallback. Update to **v0.4.5 or newer**, restart HA once and reload the browser.

The root URL now selects an allowed dashboard or My access. On an affected older version, try `/oidc-my-access` as a direct entry point.

## Logged in after restart, but roles disappear

Update to **v0.4.6 or newer** and complete one OIDC login to create a verified membership snapshot. Later restarts restore it. Check [Sessions & persistent groups](sessions.md).

If no snapshot exists for a newly changed provider/client/claim context, a fresh OIDC sign-in is needed. Do not confuse a persistent HA session with a new OIDC login.

## `Unauthorized` on a WebSocket request

The message alone does not identify its cause. A denied Lovelace configuration request can be an expected RBAC decision. An invalid HA session on `/api/websocket` or `/auth/token` is an authentication issue.

Check My access, the requested dashboard and recent login logs. Include the operation name and sanitized logs when [reporting an issue](https://github.com/KoblerS/hass-oidc-rbac/issues).


## Cannot open the native profile or sign out

Dashboard-only filtering must retain the native HA profile route. Update to **v0.4.7 or newer**, restart once and reload the browser. Open the account button or `/profile`; Energy, History and Media remain hidden for Dashboard-only users.
