---
title: Development & publishing
---

# Build and publish the project documentation

The integration source is in `custom_components/auth_oidc`. This Docusaurus site lives in `website`, with its own pinned dependencies and lockfile.

## Run the documentation locally

Use Node.js 22 or newer:

```bash
npm --prefix website ci
npm --prefix website run start
```

Build the production site:

```bash
npm --prefix website run build
npm --prefix website run serve
```

The build fails on broken internal links and Markdown links. Generated output is in `website/build` and is not committed.

## GitHub Pages pipeline

The **Documentation** workflow supports:

| Trigger | Behavior |
| --- | --- |
| Published GitHub release | Checks out that release tag, builds its documentation and deploys to Pages. |
| `workflow_dispatch` | Builds the selected `ref` (default: `main`) and deploys it. |
| Pull request changing site/workflow files | Builds and validates the documentation without deploying. |

The deployment uses GitHub's Pages artifact and OIDC deployment actions. It does not require a personal access token or a `gh-pages` branch. Repository Pages settings use **GitHub Actions** as the build source.

## Start a manual deployment

Open **Actions → Documentation → Run workflow**, select `main` as the workflow branch and enter a source ref such as `main` or a release tag containing the website.

With GitHub CLI:

```bash
gh workflow run documentation.yml --repo KoblerS/hass-oidc-rbac --ref main -f ref=main
```

The initial site is deployed manually from main. Releases predating the website do not contain its source; future release tags include it and publish automatically. Republish a release only when that tag contains the website.

Production URL:

```text
https://koblers.github.io/hass-oidc-rbac/
```

## Integration checks

```bash
uv sync
bash scripts/fix
bash scripts/check
bash scripts/test
npm ci
npm test
npm run css
```

Installing changed integration code in HA requires a restart. Refer to [About this project](about.md) for upstream provenance and licensing.
