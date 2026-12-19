import fs from "node:fs";

class FakeHeaderElement {
  constructor() { this.listeners = new Map(); this.attributes = new Map(); this.small = null; }
  addEventListener(type, handler) { this.listeners.set(type, handler); }
  click() { this.listeners.get("click")?.(); }
  getAttribute(name) { return this.attributes.get(name) ?? null; }
  setAttribute(name, value) { this.attributes.set(name, value); }
  querySelector(selector) { return selector === "small" ? this.small : null; }
}

class FakeShadowRoot {
  constructor() {
    this.writes = 0;
    this._html = "";
  }
  set innerHTML(value) {
    this.writes += 1;
    this._html = value;
    this.headerElements = new Map();
    for (const id of ["title", "menu", "refresh", "refresh-status", "refresh-error"]) {
      if (value.includes(`id="${id}"`)) this.headerElements.set(id, new FakeHeaderElement());
    }
    const version = value.match(/<small>([^<]+)<\/small>/)?.[1];
    if (version) this.headerElements.get("title").small = { textContent: version };
  }
  get innerHTML() { return this._html; }
  getElementById(id) { return this.headerElements?.get(id) ?? null; }
  querySelector() { return null; }
  querySelectorAll() { return []; }
}

globalThis.HTMLElement = class {
  constructor() { this.events = []; }
  attachShadow() { this.shadowRoot = new FakeShadowRoot(); return this.shadowRoot; }
  dispatchEvent(event) { this.events.push(event); return true; }
  addEventListener() {}
  removeEventListener() {}
};
globalThis.CustomEvent = class {
  constructor(type, options = {}) {
    this.type = type; this.detail = options.detail;
    Object.defineProperty(this, "bubbles", { value: Boolean(options.bubbles) });
    Object.defineProperty(this, "composed", { value: Boolean(options.composed) });
  }
};
globalThis.customElements = {
  registry: new Map(),
  get(name) { return this.registry.get(name); },
  define(name, value) { this.registry.set(name, value); },
};
globalThis.window = {
  location: { origin: "https://ha.local", pathname: "/dashboard-device-availability" },
  history: { paths: [], pushState(_state, _title, path) { this.paths.push(path); } },
  events: [],
  dispatchEvent(event) { this.events.push(event.type); },
  localStorage: { getItem() { return null; }, setItem() {} },
};
globalThis.Event = class { constructor(type) { this.type = type; } };

const module = await import(
  "../custom_components/contract_generated_ui/frontend/device-availability-panel.js"
);
const request = JSON.parse(fs.readFileSync(0, "utf8"));

if (request.operation === "native_view") {
  const panel = new (customElements.get("nikas-device-availability-panel"))();
  panel.hass = request.hass;
  panel.connectedCallback();
  const content = { innerHTML: "" };
  panel._patchViewMarkup = (target, markup) => { target.innerHTML = markup; };
  panel._renderSummary(content);
  const summary = content.innerHTML;
  panel._renderProblems(content);
  process.stdout.write(JSON.stringify({
    summary, problems: content.innerHTML, snapshot: panel._snapshot, header: panel.shadowRoot.innerHTML,
  }));
} else if (request.operation === "native_refresh") {
  const panel = new (customElements.get("nikas-device-availability-panel"))();
  panel.isConnected = true;
  const calls = [];
  panel.hass = {connected: true, states: {"sensor.fixture": {state:"on"}},
    callWS: async ({type}) => { calls.push(type); return []; },
    callService: async () => { calls.push("unexpected-service"); throw Error("not read-only"); }};
  await panel._refresh();
  const status = panel._refreshState;
  clearTimeout(panel._refreshTimer);
  process.stdout.write(JSON.stringify({calls,status}));
} else if (request.operation === "header_actions") {
  const panel = new module.NikasDeviceAvailabilityPanel();
  panel.panel = { config: { parent_route: request.parent } };
  panel.connectedCallback();
  panel.shadowRoot.getElementById("menu")?.click();
  panel.shadowRoot.getElementById("title")?.click();
  process.stdout.write(JSON.stringify({
    menu: panel.events.map(event => ({ type: event.type, bubbles: event.bubbles, composed: event.composed })),
    paths: window.history.paths, events: window.events,
  }));
} else if (request.operation === "refresh_failure") {
  const sleeps = [];
  let release, settled = false, rejected = false;
  const task = module.refreshAvailabilitySources(
    { callService: async () => { if (request.mode === "failure") throw Error("Rejected"); return false; } },
    { updateEntityIds: request.mode === "no_entities" ? [] : ["sensor.one"] },
    milliseconds => { sleeps.push(milliseconds); return new Promise(resolve => { release = resolve; }); },
  ).then(() => { settled = true; }, () => { settled = true; rejected = true; });
  await new Promise(resolve => setImmediate(resolve));
  const settledBeforeMinimum = settled;
  release?.();
  await task;
  process.stdout.write(JSON.stringify({ sleeps, rejected, settledBeforeMinimum }));
} else if (request.operation === "shell") {
  const panel = new module.NikasDeviceAvailabilityPanel();
  panel.connectedCallback();
  panel.panel = { config: { parent_route: "/home/overview" } };
  panel.hass = { states: request.states || {} };
  panel.hass = { states: request.states || {} };
  process.stdout.write(JSON.stringify({ writes: panel.shadowRoot.writes }));
} else if (request.operation === "version") {
  process.stdout.write(JSON.stringify({ version: module.UI_VERSION }));
} else if (request.operation === "version_subtitle") {
  const panel = new module.NikasDeviceAvailabilityPanel();
  panel.panel = { config: { integration_version: request.integrationVersion } };
  panel.connectedCallback();
  const match = panel.shadowRoot.innerHTML.match(/<small>([^<]+)<\/small>/);
  process.stdout.write(JSON.stringify({ subtitle: match?.[1] ?? null }));
} else if (request.operation === "late_version_subtitle") {
  const panel = new module.NikasDeviceAvailabilityPanel();
  panel.connectedCallback();
  panel.panel = { config: { integration_version: request.integrationVersion } };
  process.stdout.write(JSON.stringify({
    subtitle: panel.shadowRoot.getElementById("title").querySelector("small").textContent,
    writes: panel.shadowRoot.writes,
  }));
} else if (request.operation === "summary") {
  const panel = new module.NikasDeviceAvailabilityPanel();
  panel.hass = { states: request.states || {} };
  const content = { innerHTML: "", querySelector() { return null; } };
  panel._patchViewMarkup = (target, markup) => { target.innerHTML = markup; };
  panel._renderSummary(content);
  const text = content.innerHTML.replace(/<[^>]*>/g, " ").replace(/\s+/g, " ").trim();
  process.stdout.write(JSON.stringify({ html: content.innerHTML, text }));
} else if (request.operation === "problems") {
  const panel = new module.NikasDeviceAvailabilityPanel();
  panel.hass = { states: request.states || {} };
  const content = { innerHTML: "", querySelector() { return null; } };
  panel._patchViewMarkup = (target, markup) => { target.innerHTML = markup; };
  panel._renderProblems(content);
  const text = content.innerHTML.replace(/<[^>]*>/g, " ").replace(/\s+/g, " ").trim();
  process.stdout.write(JSON.stringify({ html: content.innerHTML, text }));
} else if (request.operation === "labels_view") {
  const panel = new module.NikasDeviceAvailabilityPanel();
  panel.hass = { states: request.states || {} };
  panel._labelRegistries = request.registries;
  panel._labelLoadState = request.loadState || "ready";
  const content = { innerHTML: "" };
  panel._patchViewMarkup = (target, markup) => { target.innerHTML = markup; };
  panel._renderLabels(content);
  process.stdout.write(JSON.stringify({ html: content.innerHTML }));
} else if (request.operation === "labels_fetch") {
  const calls = [];
  const registries = await module.fetchAvailabilityLabelRegistries({
    callWS: async ({ type }) => { calls.push(type); return request.results[type]; },
  });
  process.stdout.write(JSON.stringify({ calls, registries }));
} else if (request.operation === "tabs") {
  const panel = new module.NikasDeviceAvailabilityPanel();
  panel.connectedCallback();
  const tabs = [...panel.shadowRoot.innerHTML.matchAll(/data-tab="([^"]+)"[^>]*>[\s\S]*?<span>([^<]+)<\/span>/g)]
    .map(match => ({ id: match[1], label: match[2] }));
  process.stdout.write(JSON.stringify({ tabs }));
} else if (request.operation === "activate_problems") {
  const panel = new module.NikasDeviceAvailabilityPanel();
  panel.connectedCallback();
  panel._activateTab("problems");
  panel.hass = { states: request.states || {} };
  process.stdout.write(JSON.stringify({
    activeTab: panel._activeTab,
    writes: panel.shadowRoot.writes,
  }));
} else if (request.operation === "more_info") {
  const target = new globalThis.HTMLElement();
  module.dispatchMoreInfo(target, "light.kitchen");
  process.stdout.write(JSON.stringify(target.events[0]));
} else if (request.operation === "navigate") {
  module.navigatePanel("/home/overview", window);
  process.stdout.write(JSON.stringify({ paths: window.history.paths, events: window.events }));
} else if (request.operation === "refresh") {
  const calls = [];
  const sleeps = [];
  await module.refreshAvailabilitySources(
    { callService: async (...args) => calls.push(args) },
    { updateEntityIds: ["sensor.one", "sensor.two"] },
    async (milliseconds) => sleeps.push(milliseconds),
  );
  process.stdout.write(JSON.stringify({ calls, sleeps }));
}
