---
title: Migration & updates
---

# Replace the original plugin or update this one

The integration keeps the technical domain `auth_oidc`, its provider identity and the callback path `/auth/oidc/callback`. This allows existing OIDC credentials and configuration entries to be reused.

## From hass-oidc-auth

This fork uses the same integration domain. To retain your existing HA configuration entry, use a manual file replacement:

1. Keep the existing OIDC entry and a working local administrator login.
2. Download this release's installation ZIP.
3. Replace the original `custom_components/auth_oidc` directory with this version.
4. Restart Home Assistant.
5. Open the retained integration's **Configure** menu and check its settings.

Do not install both distributions or apply updates for the original repository afterward. Marketplace does not uninstall a configured integration while preserving its setup: **Delete and uninstall** removes the integration setup. Do not use that operation for a configuration-preserving migration.

For a fresh Marketplace-managed installation, remove the old integration setup and uninstall its distribution, then [add this repository through Marketplace](installation.md#install-with-marketplace) and configure it again. This requires re-entering the OIDC configuration.

Dashboard RBAC is disabled by default on an original-plugin upgrade unless standalone RBAC settings are imported.

## From standalone Dashboard RBAC

1. Disable the standalone **Dashboard RBAC** configuration entry but keep it temporarily for import.
2. Remove its `dashboard_rbac:` YAML block if present. A YAML-only installation must first save its assignments separately.
3. Replace/install the combined OIDC integration and restart HA.
4. Verify that the standalone entry's roles, users and group assignments were imported.
5. Remove the standalone entry and `/config/custom_components/dashboard_rbac` after verification.

The import happens once when the combined entry has no RBAC settings. Imported settings enable RBAC. Both sets of guards cannot be active simultaneously.

## Update an installed version

Install the available update through **Settings → Updates** (Marketplace creates an update entity) or replace the integration directory from the release ZIP. Restart HA once, then reload open browsers to refresh assets and the panel list.

Settings changes afterward apply live. You do not need to restart HA after editing credentials or roles.

For the first upgrade to persistent groups, sign in through OIDC once. [Later restarts restore memberships](sessions.md).

## YAML-only installations

The original OIDC YAML configuration remains supported. The combined graphical role editor requires an OIDC UI configuration entry; move a YAML-only login setup to the UI before using that editor. Preserve any advanced claim/network settings deliberately during the migration.

[Advanced upstream YAML reference](https://github.com/KoblerS/hass-oidc-rbac/blob/main/docs/configuration.md) is retained in the source repository. This fork additionally accepts lists of group names in HA role mappings.
