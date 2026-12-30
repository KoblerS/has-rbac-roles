---
title: Sessions & persistent groups
---

# Sign-in and groups after a restart

Home Assistant keeps your sign-in and the groups received at your last successful OIDC login. After a normal restart, you can continue using your assigned dashboards without signing in again.

## Changes in the identity provider

For OIDC-managed accounts, sign out and sign in again to receive changes to your groups. Refreshing the page alone does not update them.

For SCIM-managed accounts, groups and deactivations apply when your provisioning service synchronizes them. Another sign-in is not required. See [SCIM provisioning](scim.md).

## Changes in the integration

Changes to client credentials, authentication settings, dashboard roles and SCIM settings through **Configure** apply without a restart.

If you change authentication settings while a sign-in is in progress, start that sign-in again. Existing Home Assistant sessions remain connected.

Changing the identity provider, client ID or group mapping may require another OIDC sign-in before your groups are available.

## Updating the integration

After installing an update, restart Home Assistant once and reload your browser.

When upgrading from a version that did not retain groups, sign in through OIDC once. Your groups will then remain available after subsequent restarts.

## Log out

Use **Log out** on [My access](my-access.md), or sign out through your Home Assistant profile. This ends your Home Assistant session. Your identity provider may keep its own SSO session, so signing in again can happen without another password prompt.
