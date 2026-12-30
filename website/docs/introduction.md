---
title: Start here
slug: /introduction
---

# OpenID Connect & Dashboard RBAC

Use your identity provider to sign in to Home Assistant, then decide which dashboards each person can open. The integration combines an OIDC setup wizard, dashboard roles and a self-service **My access** page.

## Three settings with different jobs

| Setting | What it does |
| --- | --- |
| OIDC client | Connects Home Assistant to your identity provider and authenticates a login. |
| Dashboard role | Assigns dashboards to HA users or exact OIDC group names. |
| Role permission scope | Keeps existing HA permissions, or applies global Read only, User or Administrator rights. |

A successful login does not automatically assign a dashboard role. Start by checking the received groups in **My access**, then create your role and enable dashboard RBAC.

## Your first setup

1. [Install the integration](installation.md) through Marketplace or a release ZIP.
2. [Configure your OIDC client](oidc-setup.md). If you use Keycloak, follow the [Keycloak guide](keycloak.md).
3. [Create a dashboard role](roles.md) and assign a user or group.
4. Open [My access](my-access.md) to verify the result with a non-owner account.

:::info Supported environment
Requires Home Assistant **2026.11 or newer**. This is an independent community integration and uses internal HA interfaces for dashboard access control. Keep your installation current and verify access after updates.
:::

The code is MIT licensed and incorporates [hass-oidc-auth](https://github.com/christiaangoossens/hass-oidc-auth) by Christiaan Goossens. See [About this project](about.md) for attribution.
