---
title: Roles & permissions
---

# Assign dashboards and permissions

Open **Settings → Devices & services → OpenID Connect & Dashboard RBAC → Configure**.

## Create a role

Choose **Add role** and fill in:

- **Role name:** a unique display name, such as `Guest` or `Guest`.
- **Allowed dashboards:** select actual dashboards from the list. An empty selection grants no dashboard access.
- **Assigned users:** select HA accounts for direct assignments.
- **OIDC groups:** enter exact groups received from the identity provider. Any matching group grants the role.
- **Home Assistant permissions:** choose one of the scopes below.

Direct and group assignments are combined. Users can have several roles; dashboard permissions are the union of their roles. **All dashboards (including future dashboards)** also permits dashboards created later.

## Choose the scope

| Scope | Dashboard/sidebar behavior | HA permissions |
| --- | --- | --- |
| Dashboard only | Shows assigned dashboards and My access; hides Energy, Activity, History, Media and other system panels. | Retains existing HA permissions. |
| Read only | Keeps HA system panels allowed by HA and limits dashboard access by the role assignments. | Replaces the user's HA groups with the built-in read-only group. States can be viewed; control is denied by HA. |
| User | Keeps HA system panels allowed by HA and limits dashboard access by the role assignments. | Replaces HA groups with standard User permissions, including device control. |
| Administrator | Full HA navigation and dashboard access. | Replaces HA groups with Administrator permissions; dashboard restrictions are bypassed. |

When several scoped roles match, the highest privilege wins: **Administrator → User → Read only**. Dashboard only does not change global HA permissions. A matching User or Read only role keeps system panels visible even if another role is Dashboard only.

The owner and system-generated users are excluded from global group replacement. HA administrators retain full dashboard API access, even when a Dashboard-only assignment hides their system-panel sidebar entries.

:::info Visibility and access
Dashboard only changes sidebar visibility and checks Lovelace dashboard configuration requests. It does not restrict entity states, history or system-panel APIs. User rights can therefore allow device control through APIs outside the displayed dashboards. Choose Read only when global control restrictions are required; this is not entity-by-entity isolation.
:::

The native Home Assistant profile remains reachable through the account button at `/profile`, including sign-out and account settings. Dashboard-only filtering retains this route and HA’s internal error page.

## Enable enforcement

Choose **Enable or disable dashboard RBAC** and enable it after configuring the roles. It is disabled by default for new installs and original-plugin upgrades, unless standalone RBAC settings were imported.

With enforcement enabled, ordinary users without matching roles get no Lovelace dashboard access. **My access** remains available. If the stored default dashboard is unavailable, the root URL falls back to an allowed dashboard or My access.

## Edit, rename and delete

- **Edit role and user assignments** changes dashboards, groups, users and scope.
- Renaming a role retains the assignments selected in the editor.
- **Delete role** removes its assignments while preserving other roles.
- Role changes apply without a restart. Reload an open browser if its sidebar remains stale.

Before applying global scopes, the integration saves the previous HA groups. Removing all applicable scoped roles or disabling RBAC restores them. This can restore earlier Administrator permissions; consider the user's baseline HA rights when ending scope management.

## Example

| Role | OIDC group | Allowed dashboards | Scope |
| --- | --- | --- | --- |
| Guest | `guests` | Guest | Dashboard only |
| Observer | `observers` | Overview | Read only |
| House admin | `ha-admins` | All | Administrator |

For the first row, Keycloak needs to send `guests` in the groups claim. Merely naming a dashboard role `Guest` does not make that group arrive in the token.
