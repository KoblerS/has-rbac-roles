import {themes as prismThemes} from 'prism-react-renderer';

const config = {
  title: 'OpenID Connect & Dashboard RBAC',
  tagline: 'Documentation for the Home Assistant integration.',
  favicon: 'img/favicon.png',
  url: 'https://koblers.github.io',
  baseUrl: '/hass-oidc-rbac/',
  organizationName: 'KoblerS',
  projectName: 'hass-oidc-rbac',
  trailingSlash: true,
  onBrokenLinks: 'throw',
  markdown: {hooks: {onBrokenMarkdownLinks: 'throw'}},
  i18n: {defaultLocale: 'en', locales: ['en']},
  presets: [
    ['classic', {
      docs: {sidebarPath: './sidebars.js', editUrl: 'https://github.com/KoblerS/hass-oidc-rbac/edit/main/website/'},
      blog: false,
      theme: {customCss: './src/css/custom.css'},
    }],
  ],
  themeConfig: {
    image: 'img/social-card.png',
    colorMode: {defaultMode: 'light', respectPrefersColorScheme: true},
    navbar: {
      title: 'OIDC + RBAC',
      logo: {alt: 'OpenID Connect and Dashboard RBAC', src: 'img/logo-icon.png'},
      items: [
        {to: '/docs/installation', label: 'Get started', position: 'left'},
        {to: '/docs/keycloak', label: 'Keycloak', position: 'left'},
        {to: '/docs/troubleshooting', label: 'Troubleshooting', position: 'left'},
        {href: 'https://github.com/KoblerS/hass-oidc-rbac/releases/latest', label: 'Releases', position: 'right'},
        {href: 'https://github.com/KoblerS/hass-oidc-rbac', label: 'GitHub', position: 'right'},
      ],
    },
    footer: {
      style: 'dark',
      links: [
        {title: 'Use the integration', items: [{label: 'Installation', to: '/docs/installation'}, {label: 'Roles & permissions', to: '/docs/roles'}, {label: 'My access', to: '/docs/my-access'}]},
        {title: 'Keep it running', items: [{label: 'Migration & updates', to: '/docs/migration'}, {label: 'Troubleshooting', to: '/docs/troubleshooting'}, {label: 'Development & publishing', to: '/docs/development'}]},
        {title: 'Project', items: [{label: 'Source code', href: 'https://github.com/KoblerS/hass-oidc-rbac'}, {label: 'Report an issue', href: 'https://github.com/KoblerS/hass-oidc-rbac/issues'}, {label: 'Upstream & MIT license', to: '/docs/about'}]},
      ],
      copyright: `© ${new Date().getFullYear()} KoblerS. Built on hass-oidc-auth by Christiaan Goossens. MIT licensed.`,
    },
    prism: {theme: prismThemes.github, darkTheme: prismThemes.dracula, additionalLanguages: ['bash', 'json', 'yaml', 'python']},
    docs: {sidebar: {hideable: true}},
  },
};
export default config;
