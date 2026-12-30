---
title: About & license
---

# An independent OIDC and RBAC integration

OpenID Connect & Dashboard RBAC is maintained by **KoblerS**. It incorporates the MIT-licensed [hass-oidc-auth](https://github.com/christiaangoossens/hass-oidc-auth) implementation by **Christiaan Goossens**, including authentication, provider setup and login pages.

The original copyright and permission notice is retained in [LICENSE.md](https://github.com/KoblerS/hass-oidc-rbac/blob/main/LICENSE.md). [NOTICE.md](https://github.com/KoblerS/hass-oidc-rbac/blob/main/NOTICE.md) records the imported source revision and attribution. This is an independent distribution; upstream maintainers are not responsible for our changes.

## Scope of the integration

Dashboard RBAC wraps internal HA WebSocket interfaces. It filters navigation and checks Lovelace configuration access. Optional global role scopes use HA's built-in permission groups.

The project is not a complete tenant-isolation system or a general per-entity permission editor. Review [Roles & permissions](roles.md) before choosing scopes for guests or other restricted accounts.

## Project links

- [Source repository](https://github.com/KoblerS/hass-oidc-rbac)
- [Latest release and installation ZIP](https://github.com/KoblerS/hass-oidc-rbac/releases/latest)
- [Issue tracker](https://github.com/KoblerS/hass-oidc-rbac/issues)
- [Security reporting policy](https://github.com/KoblerS/hass-oidc-rbac/blob/main/SECURITY.md)

Do not post credentials, tokens or private configuration in public issues.
