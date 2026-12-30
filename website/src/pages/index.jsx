import React from 'react';
import Layout from '@theme/Layout';
import Link from '@docusaurus/Link';
import useBaseUrl from '@docusaurus/useBaseUrl';

export default function Home() {
  return (
    <Layout title="Documentation" description="Installation and usage documentation for the OpenID Connect and Dashboard RBAC Home Assistant integration.">
      <main className="container docs-home-basic">
        <img className="project-logo" src={useBaseUrl('/img/logo.png')} alt="hass-oidc-rbac" width="280" height="275" />
        <h1>OpenID Connect & Dashboard RBAC</h1>
        <p>Documentation for the Home Assistant integration that combines OpenID Connect login with dashboard roles and permissions.</p>
        <p>Requires Home Assistant 2026.11 or newer. Install through Marketplace as a custom integration or use a release ZIP.</p>
        <p><Link className="button button--primary" to="/docs/installation">Installation guide</Link></p>
        <h2>Documentation</h2>
        <ul className="documentation-links">
          <li><Link to="/docs/oidc-setup">OIDC setup</Link><span>Client credentials, discovery and authentication options.</span></li>
          <li><Link to="/docs/keycloak">Keycloak</Link><span>Client configuration and group membership mapper.</span></li>
          <li><Link to="/docs/roles">Roles & permissions</Link><span>Dashboard assignments and global HA permission scopes.</span></li>
          <li><Link to="/docs/my-access">My access</Link><span>View the groups, roles and dashboards assigned to your account.</span></li>
          <li><Link to="/docs/sessions">Sessions & persistent groups</Link><span>How memberships and rights survive HA restarts.</span></li>
          <li><Link to="/docs/migration">Migration & updates</Link><span>Replace the original plugin or update this integration.</span></li>
          <li><Link to="/docs/troubleshooting">Troubleshooting</Link><span>Login errors, missing groups and dashboard visibility.</span></li>
          <li><Link to="/docs/development">Development & publishing</Link><span>Local builds and the GitHub Pages deployment workflow.</span></li>
        </ul>
        <h2>Project</h2>
        <p><a href="https://github.com/KoblerS/hass-oidc-rbac">Source code</a> · <a href="https://github.com/KoblerS/hass-oidc-rbac/releases/latest">Latest release</a> · <Link to="/docs/about">License & attribution</Link></p>
      </main>
    </Layout>
  );
}
