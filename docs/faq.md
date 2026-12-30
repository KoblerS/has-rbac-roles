# Frequently asked questions

The [documentation website](https://koblers.github.io/hass-oidc-rbac/) contains the current setup and usage guides.

## How do I install it?

Use **Settings → Marketplace → Add from link** with `https://github.com/KoblerS/hass-oidc-rbac`, or extract the installation ZIP from a GitHub release. Restart HA once after installing or updating code. The generated login-page stylesheet is included.

## Why is the metadata file still called hacs.json?

Marketplace replaces HACS but still reads `hacs.json` for custom repositories. The filename is required compatibility metadata, not the current UI name.

## Do settings changes need a restart?

Client credentials, authentication settings and dashboard role changes apply live. A changed OIDC client cancels unfinished login attempts; start a new login. Established HA sessions stay connected.

## What does Dashboard only do?

It retains existing HA permissions while showing assigned dashboards and My access in the sidebar. The native profile and sign-out remain available. It hides HA system panels, without blocking their APIs. Read only, User and Administrator scopes additionally manage global HA permissions.

## Do groups persist across HA restarts?

Verified groups are saved after a successful OIDC login and restored at startup. Complete one login after the first upgrade to this feature to seed the cache. Membership changes in the identity provider are applied at the next OIDC login.

## Where can I troubleshoot a problem?

Check [My access](https://koblers.github.io/hass-oidc-rbac/docs/my-access/) and the [troubleshooting guide](https://koblers.github.io/hass-oidc-rbac/docs/troubleshooting/). Do not include tokens, secrets or private configuration in public issues.
