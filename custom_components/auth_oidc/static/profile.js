const scopeLabels = {
  dashboard_only: "Dashboard only", read_only: "Read only", user: "User", admin: "Administrator",
};
const groupLabels = {
  "system-admin": "Administrator", "system-users": "User", "system-read-only": "Read only",
};

class AuthOIDCProfile extends HTMLElement {
  constructor() {
    super();
    this.attachShadow({ mode: "open" });
    this._request = 0;
    this._onVisible = () => { if (!document.hidden) this.refresh(); };
    this.shadowRoot.innerHTML = `
      <style>
        :host { display:block; color:var(--primary-text-color); background:var(--primary-background-color); min-height:100%; font-family:var(--paper-font-body1_-_font-family, sans-serif); }
        header { color:var(--app-header-text-color, var(--primary-text-color)); display:flex; align-items:center; gap:12px; padding:12px 16px; border-bottom:1px solid var(--divider-color); background:var(--app-header-background-color, var(--card-background-color)); }
        h1 { margin:0; font-size:20px; font-weight:500; } header button { margin-left:auto; }
        main { max-width:800px; margin:auto; padding:24px 16px; display:grid; gap:16px; }
        section { background:var(--card-background-color); border:1px solid var(--divider-color); border-radius:var(--ha-card-border-radius, 12px); padding:20px; }
        h2 { margin:0 0 12px; font-size:18px; font-weight:500; } p { line-height:1.5; margin:8px 0; }
        .muted { color:var(--secondary-text-color); } .tags { display:flex; flex-wrap:wrap; gap:8px; }
        .tag { padding:5px 10px; border-radius:16px; background:var(--secondary-background-color); }
        ul { padding-left:20px; margin:8px 0; } li { margin:10px 0; line-height:1.5; }
        button { color:var(--primary-color); background:transparent; border:1px solid var(--divider-color); border-radius:8px; padding:9px 14px; cursor:pointer; font:inherit; }
        button:disabled { opacity:.6; cursor:wait; } a { color:var(--primary-color); }
        #status { padding:0 4px; } #error { color:var(--error-color); } .details { margin-left:8px; color:var(--secondary-text-color); }
      </style>
      <header><ha-menu-button></ha-menu-button><h1>My access</h1><button id="refresh">Refresh</button></header>
      <main><p id="status" role="status" aria-live="polite">Loading your access…</p><p id="error" role="alert" hidden></p>
        <section><h2>Home Assistant account</h2><p id="name"></p><div id="permissions" class="tags"></div><p id="rbac" class="muted"></p></section>
        <section><h2>Groups</h2><div id="groups" class="tags"></div><p id="group-status" class="muted"></p></section>
        <section><h2>Assigned roles</h2><ul id="roles"></ul><p id="roles-empty" class="muted" hidden>No matching roles.</p></section>
        <section><h2>Allowed dashboards</h2><ul id="dashboards"></ul><p id="dashboards-empty" class="muted" hidden>No dashboards are currently allowed.</p></section>
      </main>`;
    this.shadowRoot.getElementById("refresh").addEventListener("click", () => this.refresh());
  }

  set hass(value) {
    const changed = this._hass?.user?.id !== value.user?.id || this._hass?.connection !== value.connection;
    this._hass = value;
    const menu = this.shadowRoot.querySelector("ha-menu-button");
    menu.hass = value;
    if (changed) {
      this._clear();
      this.refresh();
    }
  }

  set narrow(value) { this.shadowRoot.querySelector("ha-menu-button").narrow = value; }
  connectedCallback() { document.addEventListener("visibilitychange", this._onVisible); }
  disconnectedCallback() { document.removeEventListener("visibilitychange", this._onVisible); this._request++; }

  _clear() {
    for (const id of ["name", "permissions", "groups", "roles", "dashboards", "rbac", "group-status"]) {
      this.shadowRoot.getElementById(id).replaceChildren();
    }
    this.shadowRoot.getElementById("status").textContent = "Loading your access…";
  }

  async refresh() {
    if (!this._hass?.user?.id) return;
    const request = ++this._request;
    const button = this.shadowRoot.getElementById("refresh");
    button.disabled = true;
    this.shadowRoot.getElementById("error").hidden = true;
    try {
      const profile = await this._hass.callWS({ type: "auth_oidc/profile" });
      if (request !== this._request) return;
      this.renderProfile(profile);
      this.shadowRoot.getElementById("status").textContent = "Your current access. Refresh after role or login changes.";
    } catch (error) {
      if (request !== this._request) return;
      this._clear();
      this.shadowRoot.getElementById("status").textContent = "Access information unavailable.";
      const message = this.shadowRoot.getElementById("error");
      message.textContent = error.message || "Could not load your access. Check your Home Assistant connection.";
      message.hidden = false;
    } finally {
      if (request === this._request) button.disabled = false;
    }
  }

  tags(id, values) {
    const target = this.shadowRoot.getElementById(id);
    target.replaceChildren();
    for (const value of values) {
      const tag = document.createElement("span");
      tag.className = "tag";
      tag.textContent = value;
      target.append(tag);
    }
  }

  renderProfile(profile) {
    const root = this.shadowRoot;
    root.getElementById("name").textContent = profile.user.name || "Unnamed user";
    const permissions = profile.user.is_owner ? ["Owner"] : profile.ha_groups.map(group => groupLabels[group] || group);
    this.tags("permissions", permissions);
    root.getElementById("rbac").textContent = profile.rbac_enabled ? "Dashboard RBAC is enabled." : "Dashboard RBAC is disabled; existing HA permissions apply.";
    this.tags("groups", profile.oidc_groups);
    root.getElementById("group-status").textContent = profile.oidc_status === "login_required"
      ? "No verified OIDC groups are stored for this account. Sign out and sign in through OIDC to receive them."
      : profile.oidc_status === "not_linked"
        ? "This HA account has no linked OIDC credentials. Direct role assignments can still apply."
        : profile.oidc_groups_source === "scim" ? "Groups managed by SCIM. Provisioning changes apply immediately." : profile.oidc_groups.length ? (profile.oidc_groups_source === "persisted" ? "Groups restored from your last verified OIDC sign-in. They remain available after Home Assistant restarts. Membership changes require another OIDC login." : "Groups received at your last successful OIDC sign-in. Membership changes require another OIDC login.") : "Your last OIDC sign-in supplied no groups. Check the identity provider’s group mapper.";
    if (profile.oidc_verified_at) {
      root.getElementById("group-status").textContent += ` Verified: ${new Date(profile.oidc_verified_at).toLocaleString()}.`;
    }
    const roles = root.getElementById("roles");
    roles.replaceChildren();
    for (const role of profile.roles) {
      const item = document.createElement("li");
      const label = document.createElement("strong");
      label.textContent = role.name;
      const detail = document.createElement("span");
      detail.className = "details";
      const source = [role.direct ? "Direct assignment" : null, ...role.matching_groups.map(group => `Group: ${group}`)].filter(Boolean).join(" · ");
      detail.textContent = `${scopeLabels[role.scope] || role.scope} · ${source}`;
      item.append(label, detail);
      roles.append(item);
    }
    root.getElementById("roles-empty").hidden = profile.roles.length > 0;
    const dashboards = root.getElementById("dashboards");
    dashboards.replaceChildren();
    for (const dashboard of profile.dashboards) {
      const item = document.createElement("li");
      const blocked = dashboard.admin_only && !profile.user.is_admin;
      const label = document.createElement(blocked ? "span" : "a");
      label.textContent = dashboard.title;
      if (!blocked) label.href = `/${encodeURIComponent(dashboard.path)}`;
      item.append(label);
      if (blocked || !dashboard.show_in_sidebar) {
        const note = document.createElement("span");
        note.className = "details";
        note.textContent = blocked ? "Hidden by Home Assistant’s administrator-only setting" : "Hidden from the sidebar by dashboard settings";
        item.append(note);
      }
      dashboards.append(item);
    }
    root.getElementById("dashboards-empty").hidden = profile.dashboards.length > 0;
  }
}

if (!customElements.get("auth-oidc-profile")) customElements.define("auth-oidc-profile", AuthOIDCProfile);
