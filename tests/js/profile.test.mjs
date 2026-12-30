import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import test from "node:test";
import vm from "node:vm";

class Element {
  constructor(tag = "div") { this.tag = tag; this.children = []; this.hidden = false; this.textContent = ""; }
  append(...nodes) { this.children.push(...nodes); }
  replaceChildren(...nodes) { this.children = nodes; this.textContent = ""; }
  addEventListener() {}
}
function createPanel() {
  const elements = new Map();
  class Base extends Element {
    attachShadow() {
      this.shadowRoot = {
        set innerHTML(value) { for (const match of value.matchAll(/id="([^"]+)"/g)) elements.set(match[1], new Element()); },
        getElementById(id) { return elements.get(id); },
        querySelector() { return elements.get("menu") || elements.set("menu", new Element()).get("menu"); },
      };
    }
  }
  const registry = new Map();
  const context = vm.createContext({
    HTMLElement: Base, customElements: { get: name => registry.get(name), define: (name, type) => registry.set(name, type) },
    document: { createElement: tag => new Element(tag), addEventListener() {}, removeEventListener() {}, hidden: false },
  });
  vm.runInContext(readFileSync("custom_components/auth_oidc/static/profile.js", "utf8"), context);
  return { panel: new (registry.get("auth-oidc-profile"))(), elements };
}
const data = () => ({
  user: { id: "self", name: "Guest", is_admin: false, is_owner: false }, ha_groups: ["system-users"],
  oidc_groups: ["wirte"], oidc_status: "known", rbac_enabled: true,
  roles: [{ name: "Wirte", scope: "user", direct: false, matching_groups: ["wirte"] }],
  dashboards: [{ title: "Wirte", path: "wirte", admin_only: false, show_in_sidebar: true }],
});

test("shows groups, scopes and dashboard links using text nodes", () => {
  const { panel, elements } = createPanel();
  const profile = data(); profile.oidc_groups = ["<img src=x onerror=alert(1)>"];
  panel.renderProfile(profile);
  assert.equal(elements.get("groups").children[0].textContent, profile.oidc_groups[0]);
  assert.match(elements.get("roles").children[0].children[1].textContent, /User.*Group: wirte/);
  assert.equal(elements.get("dashboards").children[0].children[0].href, "/wirte");
});
test("explains missing login and successful login without groups", () => {
  const { panel, elements } = createPanel();
  panel.renderProfile({ ...data(), oidc_groups: [], oidc_status: "login_required" });
  assert.match(elements.get("group-status").textContent, /Sign out and sign in/);
  panel.renderProfile({ ...data(), oidc_groups: [], oidc_status: "known" });
  assert.match(elements.get("group-status").textContent, /group mapper/);
});
test("marks an admin-only dashboard without offering a link", () => {
  const { panel, elements } = createPanel(); const profile = data(); profile.dashboards[0].admin_only = true;
  panel.renderProfile(profile);
  const row = elements.get("dashboards").children[0];
  assert.equal(row.children[0].tag, "span");
  assert.match(row.children[1].textContent, /administrator-only/);
});
test("refresh requests only the authenticated profile", async () => {
  const { panel, elements } = createPanel(); const requests = [];
  panel._hass = { user: { id: "self" }, callWS: async request => { requests.push(request); return data(); } };
  await panel.refresh();
  assert.equal(JSON.stringify(requests), '[{"type":"auth_oidc/profile"}]');
  assert.equal(elements.get("name").textContent, "Guest");
});
test("discards stale responses after account or connection changes", async () => {
  const { panel, elements } = createPanel(); let finish;
  panel._hass = { user: { id: "self" }, callWS: () => new Promise(resolve => { finish = resolve; }) };
  const pending = panel.refresh(); panel._request++; panel._clear(); finish(data()); await pending;
  assert.equal(elements.get("name").textContent, "");
});

test("shows restored memberships and their verification time", () => {
  const { panel, elements } = createPanel();
  panel.renderProfile({ ...data(), oidc_groups_source: "persisted", oidc_verified_at: "2026-12-29T20:00:00Z" });
  assert.match(elements.get("group-status").textContent, /restored.*verified OIDC/);
  assert.match(elements.get("group-status").textContent, /Verified:/);
  assert.equal(elements.get("groups").children[0].textContent, "wirte");
});
