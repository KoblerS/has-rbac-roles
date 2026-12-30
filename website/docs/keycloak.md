---
title: Keycloak
---

# Keycloak: client, groups and dashboards

This guide uses a Keycloak group named `guests` and a dashboard role named `Guest`. Group names are exact and case-sensitive; the role's display name can be different.

## Create the client

In the correct Keycloak realm, open **Clients → Create client**:

1. Choose **OpenID Connect** and set a client ID, for example `homeassistant`.
2. Enable the **Standard flow**.
3. For a confidential client, enable **Client authentication**. For a public client, leave it off.
4. Set the valid redirect URI to your actual HA callback URL:

```text
https://YOUR-HA-HOST/auth/oidc/callback
```

If Client authentication is enabled, open **Credentials** and copy that client's secret. Choose **Confidential** in our wizard. If it is disabled, choose **Public**.

The Client ID, realm discovery URL and secret must all belong to the same client and realm.

## Create the group and add members

Open **Groups**, create `guests`, and add the intended users under **Members**. A Keycloak group is different from a realm role or client role. Our group assignments read the OIDC **groups claim**; they do not automatically read `realm_access.roles` or `resource_access`.

## Add a Group Membership mapper

Group membership is not necessarily included in a token just because a user belongs to a group.

The recommended path is:

**Clients → your HA client → Client scopes → the client's dedicated scope → Mappers → Add mapper → By configuration → Group Membership**

Depending on the Keycloak version, the dedicated scope may be named `CLIENT-ID-dedicated` or described as the dedicated scope for this client.

| Mapper field | Value |
| --- | --- |
| Name | `groups` |
| Token Claim Name | `groups` |
| Full group path | **OFF** |
| Add to ID token | **ON** |
| Add to userinfo | **ON** |
| Add to access token | **ON**, if available |

The dedicated scope belongs to this client and does not need to be separately requested. Alternatively, place the mapper in a scope named `groups` and assign it to the client as a **Default scope**. An unrequested Optional scope will not supply the claim.

With Full group path off, the expected claim looks like this:

```json
{"groups": ["guests"]}
```

With Full group path on, the value may be `/guests`. It must then match exactly in the integration. Prefer turning it off for simple group names.

## Verify the received group

1. Finish the [HA wizard](oidc-setup.md), using generic OpenID Connect for Keycloak.
2. Sign out and sign in through OIDC as a group member.
3. Open **My access → Refresh**.
4. Confirm that **OIDC groups** contains `guests`.

If My access says the last login supplied no groups, check the mapper, its claim name, the client assignment and the ID-token/userinfo switches. See [Troubleshooting](troubleshooting.md).

## Assign the dashboard role

Open **Configure → Add role**, set the name to `Guest`, select the intended dashboard and enter `guests` in **OIDC groups**. Choose **Dashboard only** to retain existing HA rights while limiting the sidebar to assigned dashboards and My access.

Enable dashboard RBAC after checking the assignments. Verify the result with an ordinary, non-owner user. An Administrator scope grants full HA access and bypasses dashboard restrictions.

## Provision accounts through SCIM

For account creation, group synchronization and deactivation, follow the [Keycloak SCIM instructions](./scim.md#keycloak). They cover an outbound provisioner, service account access, subject mapping and a test synchronization. Keycloak’s own SCIM server endpoints are not an outbound provisioning client.
