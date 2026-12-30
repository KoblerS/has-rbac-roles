# Reporting security issues

This independent fork includes authentication and dashboard authorization code. Please report vulnerabilities privately through [GitHub Security Advisories](https://github.com/KoblerS/hass-oidc-rbac/security/advisories/new) when private reporting is available. Do not include credentials, access tokens or private configuration in public issues.

Include the affected release, Home Assistant version, identity provider, reproducible steps and impact. Reports concerning Home Assistant itself should follow https://www.home-assistant.io/security/.

If a finding also affects the upstream OIDC implementation, identify the relevant upstream source revision recorded in NOTICE.md so it can be coordinated with the upstream maintainers. This fork is maintained independently; upstream maintainers are not responsible for our changes.

SCIM uses a separate provisioning bearer token, stored only as a SHA-256 hash. Its holder can manage non-owner OIDC-linked accounts, their groups and deactivations. Use HTTPS and restrict distribution of the token. SCIM group names can grant any HA scope configured in matching dashboard roles, including administrator access. Managed identities and deletion tombstones are persisted separately from OIDC membership snapshots.
