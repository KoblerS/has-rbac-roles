# OpenID Connect & Dashboard RBAC

<img src="docs/logo.png" alt="hass-oidc-rbac logo" width="320">

[![Latest release](https://img.shields.io/github/v/release/KoblerS/hass-oidc-rbac)](https://github.com/KoblerS/hass-oidc-rbac/releases/latest)
[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](LICENSE.md)
[![Marketplace: Custom repository](https://img.shields.io/badge/Marketplace-Custom_repository-orange.svg)](https://koblers.github.io/hass-oidc-rbac/docs/installation/)

One Home Assistant integration for OpenID Connect/SSO login and dashboard access control. Built on [hass-oidc-auth](https://github.com/christiaangoossens/hass-oidc-auth) by Christiaan Goossens, with its provider setup wizard, discovery/JWKS checks and login pages, extended with dashboard roles and multiple OIDC groups per Home Assistant role.

[Documentation website](https://koblers.github.io/hass-oidc-rbac/) · [Installation guide](https://koblers.github.io/hass-oidc-rbac/docs/installation/) · [Keycloak setup](https://koblers.github.io/hass-oidc-rbac/docs/keycloak/)

## Features

- Optional SCIM 2.0 target for users, authoritative groups and account deactivation. [SCIM setup](https://koblers.github.io/hass-oidc-rbac/docs/scim/).
- Guided provider setup for Authentik, Authelia, Pocket ID and generic OIDC.
- Existing token verification, PKCE, user linking and device sign-in from upstream.
- Multiple administrator, user and read-only groups; any exact match is sufficient.
- One **Configure** menu for authentication settings, dashboard roles and RBAC activation.
- Add, rename, edit and delete roles; select dashboards, users and OIDC groups.
- Combine direct user assignments and group assignments across multiple roles.
- Apply dashboard permission changes without restarting HA.
- Filter Lovelace navigation and reject unauthorized dashboard configuration API requests.

## Install

Requires Home Assistant **2026.11 or newer**. Copy `custom_components/auth_oidc` into your HA `/config/custom_components` directory, restart HA, then open **Settings → Devices & services → Add integration → OpenID Connect & Dashboard RBAC**.

The client setup explicitly asks for **Public** or **Confidential**. Public uses PKCE without a secret; Confidential requires a client secret. You can later edit these settings under **Configure → Client credentials**. A blank edit preserves an existing confidential secret; selecting Public removes it. Saved secrets are never prefilled in the form. Credential changes apply immediately to new logins. Unfinished login attempts are canceled and must be started again; established HA sessions remain connected.

Register your OIDC client with callback URL `<your HA URL>/auth/oidc/callback`. Follow the wizard to validate discovery, enter client credentials, configure groups and choose user linking behavior. Keep a working local administrator login while testing the setup.

The code includes the generated login-page stylesheet. In **Settings → Marketplace → Add from link**, enter `https://github.com/KoblerS/hass-oidc-rbac`, connect GitHub when prompted, and install the integration. Marketplace requires a public repository and still reads the compatibility metadata in `hacs.json`. See the [official Marketplace documentation](https://www.home-assistant.io/integrations/marketplace/#custom-repositories).

## Configure dashboards without YAML

Open **Configure** on the integration:

1. **Add role**: enter a name, select dashboards and assign users or exact OIDC group names.
2. Add further roles as needed; users receive the union of their roles' permissions.
3. **Enable or disable dashboard RBAC**: enable enforcement after configuring assignments.
4. Use **Edit role and user assignments** or **Delete role** to change access later.

RBAC is disabled by default for new installations and original-plugin upgrades. When enabled, users with no matching roles cannot access Lovelace dashboards. Administrators and the owner always retain full dashboard access. Deleting a role removes its user and group assignments without changing other roles. The wildcard **All dashboards (including future dashboards)** also includes dashboards added later.

Backend permission changes take effect on subsequent requests. Panel updates are announced to clients; reload the browser if navigation remains stale. Already downloaded configuration is not erased. If the saved default dashboard is restricted, opening HA falls back to an allowed dashboard or My access. You can still select an allowed dashboard as your preferred default.

## View your current groups and access

Open **My access** in the HA sidebar (or `/oidc-my-access`). This self-service page shows your own OIDC or SCIM groups, matching RBAC roles and assignment sources, current HA permissions and allowed dashboards. Click **Refresh** after editing roles or signing in again, or **Log out** to end your Home Assistant session.

Groups reflect the last verified OIDC sign-in and survive HA restarts. For SCIM-managed accounts, provisioned groups are authoritative, survive restarts and update without another login. The page distinguishes a missing fresh login, an account without OIDC credentials, and a successful login that supplied no groups. It also indicates when an allowed dashboard is hidden by HA's administrator-only or sidebar setting.

The page is available to non-admin users even when no dashboards are assigned. Its authenticated WebSocket command returns only the current user's data and never tokens, client secrets or other users' profiles. It is a dedicated sidebar page, not a modification of Home Assistant's built-in profile screen.

## Global permissions per dashboard role

The role editor offers **Dashboard only**, **Read only**, **User** and **Administrator**. Existing roles default to Dashboard only and retain existing HA permissions. Dashboard only shows assigned dashboards and My access in the sidebar, hiding HA system panels such as Energy, Activity, History and Media. The native HA profile stays accessible through the account button, including sign-out and account settings. A matching User or Read only role retains HA system panels; an Administrator role and the owner retain all panels allowed by HA. A dashboard-only assignment also hides system panels for an existing HA administrator while retaining their underlying privileges. Sidebar hiding does not block system-panel APIs. Selecting another scope replaces assigned users' instance-wide HA groups while RBAC is enabled; it is not limited to the role's dashboards.

The highest matching scope wins: Administrator → User → Read only. The owner and system-generated users are excluded. Administrator grants full HA access and bypasses dashboard restrictions. Read only uses HA's built-in read-only group to deny control operations. Group-based scopes are applied at OIDC login; direct assignments and role edits are applied immediately.

Original HA groups are saved before changes. Removing all applicable scoped roles or disabling RBAC restores them. If no verified membership exists yet, existing group-managed users remain read-only until an OIDC login supplies it. Normal restarts restore the saved membership. Original HA administrator assignments can therefore return when scoped role management ends. Keep these baseline permissions consistent with the access you intend.

## OIDC groups and Home Assistant roles

**Authentication settings** controls HA's administrator, user and read-only roles. Each field accepts multiple exact, case-sensitive group names. Empty user groups allow all users admitted by your identity provider; configure admission restrictions there if needed. Administrator takes precedence over read-only, then user. Authentication changes apply immediately to new logins. As in upstream, HA account roles are assigned when the account is first created; editing a mapping does not automatically change existing HA administrators.

Dashboard roles are independent of these HA roles. For example, user access groups may be `family` and `visitors`, while dashboard role `Guest` is assigned to OIDC group `visitors` and only permits `dashboard-guest`.

Groups are taken directly from validated OIDC login details, using the provider's configured group claim. No optional adapter or second plugin is needed. Verified group names and their verification time are stored in `/config/.storage/auth_oidc.group_memberships`, bound to the provider, client and OIDC subject. They are restored before scoped roles are applied at startup. Raw JWTs and OIDC access/refresh tokens are not saved. After installing this feature, sign in through OIDC once to seed the cache; later restarts do not require another login. Group changes refresh at the next OIDC login; refreshing HA access tokens does not query your identity provider. Manual dashboard assignments continue independently.

## Upgrade from the original OIDC plugin and standalone Dashboard RBAC

This distribution intentionally retains domain **`auth_oidc`**, provider identity and callback URLs to preserve existing credentials and configuration entries. It **replaces** the original OIDC integration. Do not install or enable both distributions. To retain the existing configuration entry, manually replace `custom_components/auth_oidc` with this release and restart HA. Do not apply updates for the original repository afterward. Marketplace cannot uninstall a configured integration without removing its setup; its Delete and uninstall operation is not a configuration-preserving migration.

If standalone **Dashboard RBAC** is installed, disable its configuration entry first and keep the entry temporarily so its settings can be imported. Remove its `dashboard_rbac:` YAML block if present; a YAML-only installation must first save its assignments separately. After replacing the OIDC integration and restarting, this integration imports a retained standalone entry's roles, users and group mappings once, with RBAC enabled. Verify the imported assignments, then remove the standalone entry and `/config/custom_components/dashboard_rbac`. Running both guards simultaneously is rejected.

Existing original-plugin YAML login configurations remain supported. The combined dashboard editor requires an OIDC UI configuration entry; advanced YAML-only installations must move their login setup to the UI before using dashboard role management. See [upstream configuration documentation](docs/configuration.md) for advanced OIDC settings. Our YAML HA role mappings additionally accept lists of group names.

## Limits

Dashboard restrictions alone do not restrict entity states, history or service calls. The Read only global scope additionally enforces HA’s built-in control restrictions; other HA panels retain existing HA permissions, while Dashboard only hides their sidebar entries. The guards use internal Home Assistant WebSocket APIs. Unsupported handler interfaces fail integration setup; HA itself continues without those guards. Check setup logs and access after upgrades. Test allowed dashboards, forbidden direct URLs and direct `lovelace/config` requests before production use.

This fork has automated tests against Home Assistant 2026.11. It still requires validation on your own running HA instance with your identity provider.

## Documentation website

The Docusaurus documentation lives in `website/`. GitHub Pages publishes it on **release published** and **workflow_dispatch**. A manual run accepts a source ref (default: `main`); published releases build their exact tag. Documentation pull requests are built without deployment.

```sh
npm --prefix website ci
npm run docs:start
npm run docs:build
```

See the [publishing guide](https://koblers.github.io/hass-oidc-rbac/docs/development/) for workflow details.

## Development and attribution

```sh
uv sync
bash scripts/fix
bash scripts/check
bash scripts/test
npm ci
npm test
npm run css
```

The original MIT copyright and permission notice is retained in [LICENSE.md](LICENSE.md). [NOTICE.md](NOTICE.md) records the imported source revision. This is an independent fork maintained by KoblerS.

## Issues and suggestions

Use the [issue forms](https://github.com/KoblerS/hass-oidc-rbac/issues/new/choose) to report bugs, request features or ask for setup help. Include the integration and Home Assistant versions and relevant sanitized settings. Follow [SECURITY.md](SECURITY.md) for vulnerability reports.
