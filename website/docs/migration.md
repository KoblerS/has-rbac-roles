---
title: Migration & updates
---

# Replace the original plugin or update this one

The integration keeps the technical domain `auth_oidc`, its provider identity and the callback path `/auth/oidc/callback`. This allows existing OIDC credentials and configuration entries to be reused.

## From hass-oidc-auth

1. Keep the existing HA OIDC configuration entry and a working local administrator login.
2. Remove the original distribution from HACS management so its updates do not overwrite this fork.
3. Install this repository's `custom_components/auth_oidc` folder in its place.
4. Restart Home Assistant.
5. Open the retained integration's **Configure** menu, create dashboard roles and enable RBAC after checking assignments.

Do not run both distributions of `auth_oidc`. For an original-plugin upgrade, dashboard RBAC is disabled by default unless standalone settings were imported.

## From standalone Dashboard RBAC

1. Disable the standalone **Dashboard RBAC** configuration entry but keep it temporarily for import.
2. Remove its `dashboard_rbac:` YAML block if present. A YAML-only installation must first save its assignments separately.
3. Replace/install the combined OIDC integration and restart HA.
4. Verify that the standalone entry's roles, users and group assignments were imported.
5. Remove the standalone entry and `/config/custom_components/dashboard_rbac` after verification.

The import happens once when the combined entry has no RBAC settings. Imported settings enable RBAC. Both sets of guards cannot be active simultaneously.

## Update an installed version

Download the new release in HACS or replace the integration directory from the release ZIP. Restart HA once, then reload open browsers to refresh assets and the panel list.

Settings changes afterward apply live. You do not need to restart HA after editing credentials or roles.

For the first upgrade to persistent groups, sign in through OIDC once. [Later restarts restore memberships](sessions.md).

## YAML-only installations

The original OIDC YAML configuration remains supported. The combined graphical role editor requires an OIDC UI configuration entry; move a YAML-only login setup to the UI before using that editor. Preserve any advanced claim/network settings deliberately during the migration.

[Advanced upstream YAML reference](https://github.com/KoblerS/hass-oidc-rbac/blob/main/docs/configuration.md) is retained in the source repository. This fork additionally accepts lists of group names in HA role mappings.
