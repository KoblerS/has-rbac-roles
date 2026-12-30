---
title: Installation
---

# Install the integration

You need Home Assistant 2026.11 or newer, an OIDC identity provider and permission to install custom integrations. If you already use the original OIDC plugin, read [Migration & updates](migration.md) first.

## Install with Marketplace

1. Open **Settings → Marketplace** in Home Assistant.
2. Select **Add from link** in the upper-right corner.
3. Enter `https://github.com/KoblerS/hass-oidc-rbac` under **GitHub link**.
4. Connect your GitHub account if prompted, then select **Add**.
5. Marketplace detects the integration type. If it asks for a type, select **Integration** and add it again.
6. Open the repository's page and choose **Install**.
7. Restart Home Assistant when the repair asks you to apply the installed integration.

This is a public **Marketplace custom repository**, not a claim that the project is listed in the catalog. Marketplace still requires the repository metadata file named `hacs.json`.

See [Custom repositories in the official Marketplace guide](https://www.home-assistant.io/integrations/marketplace/#custom-repositories). Marketplace replaces HACS and migrates existing installed content automatically; see [Coming from HACS](https://www.home-assistant.io/integrations/marketplace/#coming-from-hacs).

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
