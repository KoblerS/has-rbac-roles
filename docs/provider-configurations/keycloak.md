# Keycloak

Follow the [current Keycloak guide](https://koblers.github.io/hass-oidc-rbac/docs/keycloak/) for client configuration, client secrets, the Group Membership mapper and dashboard role assignment.

Install this public repository through **Settings → Marketplace → Add from link**. Use `https://github.com/KoblerS/hass-oidc-rbac`, then install and restart Home Assistant.

The HA callback URL is `https://YOUR-HA-HOST/auth/oidc/callback`. Select Confidential when Client authentication is enabled in Keycloak, and enter the client secret. For public clients, select Public.

To receive groups, add a Group Membership mapper to the client's dedicated scope. Set the Token Claim Name to `groups`, turn Full group path off, and enable Add to ID token and Add to userinfo. Sign in through OIDC and verify the groups in My access before assigning roles.
