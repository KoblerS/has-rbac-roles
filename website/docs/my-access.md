---
title: My access
---

# See your account's groups and access

Open **My access** in the HA sidebar or navigate directly to:

```text
/oidc-my-access
```

This is a dedicated self-service page. It does not modify HA's built-in account profile.

## What the page shows

| Section | Meaning |
| --- | --- |
| Home Assistant account | Your account name, HA permission groups and whether dashboard RBAC is enabled. |
| OIDC groups | Exact groups from your last verified OIDC login, with live/persisted source information and verification time. |
| Assigned roles | Matching roles, scopes and direct/group assignment sources. |
| Allowed dashboards | Dashboards permitted for your account, including notes about HA sidebar or administrator-only settings. |

Click **Refresh** after changing role assignments or signing in again. The page also refreshes when the account/connection changes or the browser becomes visible again.

## Understand group status

### No linked OIDC credentials

The HA account is not linked to an OIDC identity. Direct HA-user role assignments can still apply. Sign in through OIDC to create or link an OIDC account according to your configured linking policy.

### No verified groups stored

The account has OIDC credentials but no verified membership snapshot for the current provider/client/claim context. Complete an OIDC login. This can happen on the first upgrade to persistent group storage or after changing the client/provider context.

### Login supplied no groups

Authentication succeeded, but the configured groups claim contained no group names. Check the identity provider's mapper. In Keycloak, create a [Group Membership mapper](keycloak.md#add-a-group-membership-mapper) and sign in again.

### Groups restored from the last verified sign-in

The integration restored its durable membership snapshot. Groups and roles remain available after HA restarts. Membership changes in the identity provider require another successful OIDC login.

## Missing dashboards

If groups are present but no role matches, compare their spelling, case and leading `/` with the role's **OIDC groups** field. Then verify the dashboard selection and the account used for a direct assignment.

If a dashboard is allowed but hidden by **administrator-only** or **sidebar** settings, My access shows that conflict. A User or Read only role does not override HA's administrator-only sidebar setting.

The page returns only the signed-in user's information. It does not expose tokens, secrets or other users' profiles.

For SCIM-managed accounts, the Groups section shows provisioned memberships and identifies SCIM as their source. These groups apply immediately when provisioning updates arrive, including when all memberships are removed. See [SCIM provisioning](./scim.md).
