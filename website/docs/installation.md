---
title: Installation
---

# Install the integration

You need Home Assistant 2026.11 or newer, an OIDC identity provider and permission to install custom integrations. If you already use the original OIDC plugin, read [Migration & updates](migration.md) first.

## Install with HACS

1. Open **HACS** in Home Assistant.
2. Open **Custom repositories** from the HACS menu.
3. Enter `https://github.com/KoblerS/hass-oidc-rbac` and choose **Integration** as the category.
4. Add the repository and download **OpenID Connect & Dashboard RBAC**.
5. Restart Home Assistant to load the integration's code.

This is a **HACS custom repository**, not a claim that the project is included in the default HACS catalog.

## Install from a release ZIP

1. Download the installation ZIP from the [latest release](https://github.com/KoblerS/hass-oidc-rbac/releases/latest).
2. Extract it into your HA configuration directory.
3. Confirm that `/config/custom_components/auth_oidc/manifest.json` exists. Do not create a second nested `custom_components` folder.
4. Restart Home Assistant.

## Add the integration

Open **Settings → Devices & services → Add integration** and select **OpenID Connect & Dashboard RBAC**. Follow the [OIDC setup wizard](oidc-setup.md).

The technical domain is `auth_oidc`. This preserves compatibility with the original plugin's configuration entries and OIDC credentials. Run one distribution of that domain at a time.

:::tip Updates versus settings
Installing or updating Python/JavaScript code needs a restart. Changing **Client credentials**, **Authentication settings** or dashboard roles through the UI applies without another restart.
:::
