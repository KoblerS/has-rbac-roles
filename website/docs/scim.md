---
title: SCIM provisioning
---

The integration can receive users, groups and account deactivations through a SCIM 2.0 API. OIDC still handles sign-in. SCIM supplies account lifecycle and group memberships without waiting for another login.

## Enable provisioning

1. Set up OIDC and a permanent Home Assistant owner account first.
2. Open the integration's **Configure → SCIM provisioning** menu.
3. Enable the API and choose the default HA permissions for new accounts: **Read only** or **User**. Dashboard RBAC roles can subsequently change these permissions.
4. Copy the provisioning token from the next screen. It is shown once; only its SHA-256 hash is stored. Generate a new token through the same menu if it is lost.
5. Configure your provisioning client with `https://ha.example.org/auth/oidc/scim/v2` and the token as a bearer credential. Use HTTPS.

Settings apply immediately. Rotating the token rejects subsequent requests with the old token. Disabling the API stops provisioning requests while keeping managed accounts, memberships and deactivations.

## Identity mapping

A SCIM user's **externalId must be the raw OIDC `sub`** issued for that user to this integration's OIDC client. Do not use an email address, username or a subject issued to another client.

The integration links an existing account only through an exact OIDC credential. A matching local username does not cause account adoption. New accounts are linked before their first OIDC login, so automatic username linking can remain disabled. Owner and system-generated accounts cannot be provisioned or adopted. Changing externalId on an existing SCIM resource is rejected.

If your provider uses pairwise subjects, make sure your provisioning client supplies the subject for the Home Assistant OIDC client. Changing the issuer or subject mapping requires an explicit account migration.

## Groups and dashboard roles

Provision users before adding them to groups. Group members reference the `id` returned by the Users endpoint, not externalId. Only SCIM-managed users can be group members.

Use each group's exact `displayName` in a dashboard role's group assignment. Multiple groups can match one role, and users receive the combined dashboard permissions from matching roles.

SCIM memberships are authoritative for managed accounts, including an empty group list. Old OIDC claims cannot restore removed memberships. Groups and account state persist across HA restarts. **My access** displays SCIM as the membership source. Group changes reconcile global HA role scopes and announce navigation updates; reload the browser if its sidebar remains stale.

## Deactivate and delete

Setting `active` to `false` deactivates the HA account and revokes its refresh and access tokens. Subsequent OIDC sign-ins are rejected until the account is reactivated through SCIM.

Deleting a user deactivates the account, removes its SCIM memberships and retains a private identity tombstone. The account is excluded from SCIM lists but cannot be recreated by an old OIDC login. Provisioning the same externalId again reactivates the existing identity. Deleting a group removes that group's access assignments through normal role reconciliation.

## Supported API

The implementation supports a core subset of SCIM 2.0, not every optional feature or provider-specific extension:

| Endpoint | Operations |
| --- | --- |
| `/Users`, `/Groups` | GET, POST |
| `/Users/{id}`, `/Groups/{id}` | GET, PUT, PATCH, DELETE |
| `/Users/.search`, `/Groups/.search` | POST |
| `/ServiceProviderConfig` | GET |
| `/ResourceTypes`, `/ResourceTypes/{id}` | GET |
| `/Schemas`, `/Schemas/{id}` | GET |

User attributes: userName, externalId, displayName, name, emails and active. Emails and names are stored as provisioning metadata; the HA account name uses displayName or userName. Groups support displayName, externalId and members. Password updates and writes to user.groups are rejected; manage membership through Groups.

PATCH supports add, replace and remove for supported attributes, pathless attribute objects, user `name` subattributes and removal through `members[value eq "id"]`. Required identity attributes cannot be removed.

Equality filters support userName, externalId, id, displayName and active, for example `userName eq "staff"`. Pagination uses startIndex (one-based) and count; responses contain at most 200 resources. Compound filters, sorting, Bulk, ETags and password provisioning are not supported.

```json
{
  "schemas": ["urn:ietf:params:scim:schemas:core:2.0:User"],
  "userName": "staff",
  "externalId": "oidc-subject-from-your-provider",
  "displayName": "Staff member",
  "active": true
}
```

POST this object to `/Users` with `Authorization: Bearer <provisioning-token>` and `Content-Type: application/scim+json`. Keep the returned id for group member references. Errors use SCIM error responses, including 401 for a disabled API or invalid token and 409 for conflicting identities.

## Keycloak

Keycloak's documented SCIM endpoints allow provisioning **into Keycloak**. They do not by themselves send users and groups to Home Assistant. To provision this integration from Keycloak, use an outbound SCIM extension or a separate provisioning service that reads Keycloak users and sends supported SCIM requests to HA.

Verify that it can map externalId to the Home Assistant OIDC subject and handle this API's supported subset before enabling automatic deactivation. OIDC group claims remain an alternative for accounts that are not SCIM-managed.

### Prepare Keycloak

1. Keep your existing Home Assistant OIDC client. SCIM does not replace its client secret, redirect URI or group mapper.
2. Choose an outbound SCIM extension compatible with your Keycloak version, or use a separate provisioning service. It must support this integration's Users and Groups endpoints, custom externalId mapping and user deactivation. Follow its installation instructions; there is no built-in Keycloak switch that enables outgoing provisioning to this target.
3. If the provisioner reads Keycloak's Admin REST API, create a **separate confidential client** in the same realm. Enable **Service accounts roles** and client authentication, then give its service account the minimum `realm-management` roles required to read users and groups, typically `query-users`, `view-users` and `query-groups`. Check the requirements of your provisioner and Keycloak's fine-grained administrative permissions. It does not need realm administrator rights or permission to change users merely to read them.
4. Configure the provisioner's Keycloak connection with the realm URL, its own client ID and secret. Keep these separate from the HA OIDC credentials and the HA SCIM bearer token.
5. Select the users or groups to synchronize. Start with a small test group such as `ha-staff` and a non-owner account.

A provisioner using service account credentials requests a Keycloak access token from:

```text
https://sso.example.org/realms/example/protocol/openid-connect/token
```

Use `grant_type=client_credentials` with the provisioner's client ID and secret. Keycloak Admin REST resources live under `/admin/realms/example`, for example `/users`, `/groups` and `/groups/{group-id}/members`. This Keycloak token authorizes reads from Keycloak; the distinct HA provisioning token authorizes writes to SCIM.

### Configure attribute mapping

| Keycloak value | Home Assistant SCIM attribute |
| --- | --- |
| Subject issued to the HA OIDC client | User externalId (required, immutable) |
| Username | User userName |
| Display name, or first and last name | User displayName |
| First name / last name | User name.givenName / name.familyName |
| Email | User emails[0].value |
| Enabled state | User active |
| Group name | Group displayName |
| Keycloak group ID | Group externalId (optional) |
| SCIM ID returned when a user is created | Group members[].value |

With the usual Keycloak subject configuration, a user's Keycloak ID corresponds to the OIDC `sub`. **Verify this for the HA client** before mapping User externalId to the Keycloak ID: pairwise subject mappers can change it. Read the subject through your provider's test/evaluation tools or a trusted local token inspection; do not put tokens into public issues or online decoders.

The provisioner must retain the returned SCIM user IDs. It can locate existing resources through `externalId eq "subject"`; sending a Keycloak ID as a group member value will fail because member references use the HA SCIM resource ID.

For nested Keycloak groups, choose a consistent naming convention in the provisioner. If it sends `/ha/staff` as displayName, configure that exact value in the HA role. SCIM groups use their provisioned displayName; the OIDC group mapper is not used to rename them.

### Connect and test

1. Enable **Configure → SCIM provisioning** in HA, copy the one-time token and enter the base URL `https://ha.example.org/auth/oidc/scim/v2` in your provisioner.
2. Select bearer authentication and enter the HA provisioning token. If the provisioner probes `/ServiceProviderConfig`, it should receive HTTP 200 with the supported capabilities.
3. Synchronize the test user first, then the test group with its returned SCIM member ID.
4. In HA, add a dashboard role assigned to group `ha-staff`, select a test dashboard and enable RBAC. Choose **Read only** or **User** if that role should also manage global HA rights.
5. Sign in through Keycloak. **My access** should show the group with source SCIM and the matching role.
6. Remove the user from the Keycloak test group and run synchronization again. The dashboard grant should disappear without another OIDC login.
7. Disable the test user in Keycloak and synchronize `active: false`. Its HA sessions should be revoked and a new OIDC sign-in rejected. Re-enable and synchronize to test recovery.

Keycloak changes reach HA when the outbound provisioner sends them. For scheduled synchronization, the polling interval determines the delay. Verify how your provisioner handles group removal, deleted users, retries and partial failures before synchronizing all accounts. Configure user removal to send `active: false` or DELETE, rather than merely dropping the user from its local synchronization list.

If discovery succeeds but synchronization fails, check the provisioner's HTTP response: 400 usually indicates an unsupported attribute, filter or PATCH path; 409 indicates a duplicate name or externalId; 403 indicates an attempt to manage an owner/system account. If sign-in creates a second account, stop provisioning and check externalId against the HA client's actual OIDC subject.
