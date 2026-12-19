import {
  buildAvailabilitySnapshot,
  buildNativeAvailabilitySnapshot,
  buildAvailabilityProblemGroups,
  buildNativeProblemDevices,
  buildAvailabilityLabelGroups,
  filterAvailabilityItems,
} from "../../custom_components/contract_generated_ui/frontend/device-availability-model.js";

export const UI_VERSION = "1.0.0-beta011";
const sleep = (milliseconds) => new Promise((resolve) => setTimeout(resolve, milliseconds));

const escapeHtml = (value) => String(value ?? "")
  .replaceAll("&", "&amp;")
  .replaceAll("<", "&lt;")
  .replaceAll(">", "&gt;")
  .replaceAll('"', "&quot;")
  .replaceAll("'", "&#039;");

export function dispatchMoreInfo(target, entityId) {
  if (!target?.dispatchEvent || typeof entityId !== "string" || !entityId) return false;
  target.dispatchEvent(new CustomEvent("hass-more-info", {
    bubbles: true,
    composed: true,
    detail: { entityId },
  }));
  return true;
}

export function navigatePanel(path, environment = window) {
  if (typeof path !== "string" || !path.startsWith("/") || path.startsWith("//")) return false;
  const target = new URL(path, environment.location.origin);
  if (target.origin !== environment.location.origin) return false;
  environment.history.pushState(null, "", `${target.pathname}${target.search}${target.hash}`);
  environment.dispatchEvent(new Event("location-changed"));
  return true;
}

export async function refreshAvailabilitySources(hass, snapshot, sleeper = sleep) {
  const refresh = async () => {
    const entityIds = Array.isArray(snapshot?.updateEntityIds)
      ? snapshot.updateEntityIds.filter(Boolean)
      : [];
    if (!entityIds.length) throw new Error("Источники Entity Availability не найдены");
    if (typeof hass?.callService !== "function") throw new Error("Обновление недоступно");
    const result = await hass.callService("homeassistant", "update_entity", { entity_id: entityIds });
    if (result === false) throw new Error("Запрос обновления отклонён");
  };
  // Even an immediate failure keeps the minimum busy interval. Neither timer
  // completion nor a resolved false result is a successful refresh request.
  const results = await Promise.allSettled([refresh(), sleeper(900)]);
  const failure = results.find((result) => result.status === "rejected");
  if (failure) throw failure.reason;
}

export async function fetchAvailabilityLabelRegistries(hass) {
  if (typeof hass?.callWS !== "function") throw new Error("Реестры Home Assistant недоступны");
  const [labels, entities, devices] = await Promise.all([
    hass.callWS({ type: "config/label_registry/list" }),
    hass.callWS({ type: "config/entity_registry/list_for_display" }),
    hass.callWS({ type: "config/device_registry/list" }),
  ]);
  return { labels, entities, devices };
}

const CONDITION = Object.freeze({
  online: ["Доступно", "ok", "mdi:check-circle-outline"],
  offline: ["Недоступно", "bad", "mdi:lan-disconnect"],
  stale: ["Данные устарели", "warn", "mdi:clock-alert-outline"],
  low_battery: ["Низкий заряд", "warn", "mdi:battery-alert-variant-outline"],
  poor_signal: ["Слабый сигнал", "warn", "mdi:signal-cellular-1"],
  unknown: ["Неизвестное состояние", "warn", "mdi:help-circle-outline"],
  suppressed: ["Исключено", "muted", "mdi:bell-off-outline"],
  no_data: ["Нет данных", "muted", "mdi:help-circle-outline"],
});

function statusMeta(status) {
  if (status === "healthy") return ["Всё доступно", "ok", "mdi:shield-check-outline"];
  if (status === "problem") return ["Есть проблемы", "bad", "mdi:shield-alert-outline"];
  if (status === "no_data") return ["Есть источники без данных", "warn", "mdi:database-alert-outline"];
  return ["Entity Availability не обнаружена", "muted", "mdi:shield-off-outline"];
}

function formatTimestamp(value) {
  if (!value) return "—";
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return "—";
  return new Intl.DateTimeFormat("ru-RU", {
    day: "2-digit", month: "2-digit", hour: "2-digit", minute: "2-digit",
  }).format(date);
}

// Reconcile only the work view. Never replace a mounted input/select during
// telemetry; native pickers and the browser's scroll anchor belong to these nodes.
function workNodeKey(node) {
  if (node.nodeType !== 1) return null;
  return node.id ? `id:${node.id}` : node.getAttribute("data-key");
}

function patchWorkNode(current, next, telemetry) {
  if (current.nodeType !== 1) {
    if (current.nodeValue !== next.nodeValue) current.nodeValue = next.nodeValue;
    return;
  }
  const focused = current.getRootNode().activeElement === current;
  // Changing even the options of a focused native select may dismiss its picker.
  // The delegated focusout handler applies the latest options after it closes.
  if (focused && current.localName === "select") return;
  for (const attribute of [...current.attributes]) {
    if (focused && current.localName === "input" && attribute.name === "value") continue;
    // A disclosure belongs to the reader, not the incoming telemetry.
    if (attribute.name === "open" && current.matches("details.problem-device")) continue;
    if (!next.hasAttribute(attribute.name)) current.removeAttribute(attribute.name);
  }
  for (const attribute of [...next.attributes]) {
    if (focused && current.localName === "input" && attribute.name === "value") continue;
    if (current.getAttribute(attribute.name) !== attribute.value) {
      current.setAttribute(attribute.name, attribute.value);
    }
  }
  if (current.localName === "input") {
    if (!focused && current.value !== next.value) current.value = next.value;
    return;
  }
  patchWorkChildren(current, next, telemetry);
  if (current.localName === "select" && current.value !== next.value) {
    current.value = next.value;
  }
}

function patchWorkChildren(parent, nextParent, telemetry) {
  const previous = [...parent.childNodes];
  const keyed = new Map(previous.filter(workNodeKey).map(node => [workNodeKey(node), node]));
  const used = new Set();
  const desired = [];
  for (const next of nextParent.childNodes) {
    const key = workNodeKey(next);
    let current = key ? keyed.get(key) : previous.find(node => (
      !used.has(node) && !workNodeKey(node)
      && node.nodeType === next.nodeType && node.nodeName === next.nodeName
    ));
    if (current && (used.has(current) || current.nodeName !== next.nodeName)) current = null;
    if (current) {
      used.add(current);
      patchWorkNode(current, next, telemetry);
      desired.push(current);
    } else {
      desired.push(next.cloneNode(true));
    }
  }
  // A health change must not move the group the user is reading. Re-sort on an
  // explicit filter/tab change; append newly discovered rows during telemetry.
  const stableOrder = telemetry && parent.matches?.(".groups,.device-list");
  const ordered = stableOrder
    ? [...previous.filter(node => used.has(node)), ...desired.filter(node => !used.has(node))]
    : desired;
  let cursor = parent.firstChild;
  for (const node of ordered) {
    if (node === cursor) cursor = cursor.nextSibling;
    else parent.insertBefore(node, cursor);
  }
  for (const node of previous) {
    if (!used.has(node)) node.remove();
  }
}

function panelStyles() {
  return `
    :host{container-type:inline-size;display:block;position:relative;width:100%;height:100%;overflow:hidden;color:var(--primary-text-color,#17191c);background:var(--primary-background-color,#f4f6f8);font-family:-apple-system,BlinkMacSystemFont,"Segoe UI",sans-serif}
    *{box-sizing:border-box}[hidden]{display:none!important}button,input,select{font:inherit}button{touch-action:manipulation;-webkit-tap-highlight-color:transparent}
    .shell{position:absolute;inset:0;display:grid;grid-template-rows:calc(60px + env(safe-area-inset-top,0px)) minmax(0,1fr) calc(68px + env(safe-area-inset-bottom,0px));overflow:hidden}
    header{padding:env(safe-area-inset-top,0px) calc(12px + env(safe-area-inset-right,0px)) 0 calc(12px + env(safe-area-inset-left,0px));display:grid;grid-template-columns:52px minmax(0,1fr) 52px;align-items:center;background:color-mix(in srgb,var(--primary-background-color,#f4f6f8) 97%,transparent);border-bottom:1px solid color-mix(in srgb,var(--divider-color,#dfe3e8) 70%,transparent);backdrop-filter:blur(18px) saturate(130%);-webkit-backdrop-filter:blur(18px) saturate(130%);z-index:3}
    .header-action{grid-row:1;width:44px;height:44px;padding:0;justify-self:center;border:1px solid color-mix(in srgb,var(--divider-color,#dfe3e8) 72%,transparent);border-radius:16px;background:var(--card-background-color,#fff);color:var(--primary-text-color,#17191c);box-shadow:0 7px 20px rgba(23,45,76,.08);display:grid;place-items:center;cursor:pointer}.header-action ha-icon{--mdc-icon-size:25px}.menu{grid-column:1}.header-action:active{transform:scale(.985)}
    .title{grid-area:1/2;min-width:0;width:min(360px,100%);height:52px;padding:5px 14px;justify-self:center;border:1px solid color-mix(in srgb,var(--primary-color,#03a9d9) 24%,var(--divider-color,#dfe3e8));border-radius:16px;background:color-mix(in srgb,var(--primary-color,#03a9d9) 5%,var(--card-background-color,#fff));color:inherit;display:flex;flex-direction:column;justify-content:center;text-align:center;cursor:pointer;box-shadow:0 5px 16px rgba(23,45,76,.06)}
    .title-heading{display:flex;align-items:center;justify-content:center;gap:6px;min-width:0}.title-compact{display:none}@container(max-width:519px){.title-full{display:none}.title-compact{display:inline}}.title strong{min-width:0;overflow:hidden;text-overflow:ellipsis;white-space:nowrap;font-size:23px;font-weight:800;line-height:1.05}.title small{max-width:100%;overflow:hidden;text-overflow:ellipsis;font-size:14px;font-weight:560;color:var(--secondary-text-color,#68737d);line-height:1.1;margin-top:3px;white-space:nowrap}
    .title:active{background:color-mix(in srgb,var(--primary-color,#03a9d9) 13%,var(--card-background-color,#fff));border-color:color-mix(in srgb,var(--primary-color,#03a9d9) 42%,var(--divider-color,#dfe3e8));box-shadow:0 2px 7px rgba(23,45,76,.05);transform:scale(.985)}.title:focus-visible,.header-action:focus-visible{outline:2px solid var(--primary-color,#03a9d9);outline-offset:2px}
    .refresh{grid-column:3;color:var(--primary-color,#03a9d9)}.refresh:disabled{opacity:.62;cursor:wait}.refresh.busy ha-icon{animation:spin .9s linear infinite}.refresh.success ha-icon{color:#43a047}.refresh.error ha-icon{color:#e53935}@keyframes spin{to{transform:rotate(360deg)}}
    .sr-only{position:absolute;width:1px;height:1px;padding:0;margin:-1px;overflow:hidden;clip:rect(0,0,0,0);white-space:nowrap;border:0}.refresh-error{position:absolute;inset-inline:12px;top:calc(68px + env(safe-area-inset-top,0px));max-width:580px;margin-inline:auto;padding:12px 16px;border:1px solid #e53935;border-radius:14px;background:var(--card-background-color,#fff);color:var(--primary-text-color,#17191c);box-shadow:0 7px 20px rgba(23,45,76,.12);z-index:5}
    @container(max-width:519px){.title small{font-size:10px;letter-spacing:-.1px}}
    @container(max-width:359px){header{grid-template-columns:48px minmax(0,1fr) 48px}.title{width:100%;padding-inline:8px}.title strong{font-size:21px}.title small{font-size:9px;letter-spacing:-.2px}}
    .viewport{min-width:0;min-height:0;overflow-y:auto;overflow-x:hidden;touch-action:pan-y;overscroll-behavior:none;-webkit-overflow-scrolling:touch}.viewport.zoomed{overflow:hidden;touch-action:none}
    .canvas{width:100%;min-height:100%;transform-origin:0 0}.content{width:100%;max-width:1280px;min-height:100%;margin:0 auto;padding:14px 12px 24px}
    nav{padding:6px calc(6px + env(safe-area-inset-right,0px)) calc(6px + env(safe-area-inset-bottom,0px)) calc(6px + env(safe-area-inset-left,0px));display:grid;grid-template-columns:repeat(5,minmax(0,1fr));gap:3px;background:var(--card-background-color,#fff);border-top:1px solid var(--divider-color,#dfe3e8);box-shadow:0 -5px 22px rgba(23,45,76,.08);z-index:3}
    .tab{min-width:0;height:54px;border:0;border-radius:16px;background:transparent;color:var(--secondary-text-color,#68737d);display:flex;flex-direction:column;align-items:center;justify-content:center;gap:2px;font-weight:700;cursor:pointer}.tab ha-icon{--mdc-icon-size:25px}.tab span{max-width:100%;font-size:12px;line-height:14px;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}.tab.active{color:var(--primary-color,#2186d7);background:color-mix(in srgb,var(--primary-color,#2186d7) 11%,transparent)}
    .hero,.card,.empty,.controls{background:var(--card-background-color,#fff);border:1px solid color-mix(in srgb,var(--divider-color,#dfe3e8) 82%,transparent);border-radius:22px;box-shadow:0 8px 24px rgba(23,45,76,.07)}
    .hero{padding:18px;display:grid;grid-template-columns:minmax(0,1fr) auto;gap:16px;align-items:center}.hero-status{display:flex;align-items:center;gap:14px;min-width:0}.hero-icon{width:52px;height:52px;border-radius:18px;display:grid;place-items:center;background:color-mix(in srgb,var(--status-color) 13%,transparent);color:var(--status-color)}.hero-icon ha-icon{--mdc-icon-size:30px}.hero h2{margin:0;font-size:23px}.hero p{margin:4px 0 0;color:var(--secondary-text-color,#68737d)}
    .ok{--status-color:#43a047}.bad{--status-color:#e05252}.warn{--status-color:#ef9f25}.muted{--status-color:#7b8792}
    .stats{display:grid;grid-template-columns:repeat(6,minmax(0,1fr));gap:10px;margin:12px 0}.stat{padding:14px 10px;border-radius:18px;background:var(--card-background-color,#fff);border:1px solid var(--divider-color,#dfe3e8);text-align:center}.stat b{display:block;font-size:25px}.stat span{font-size:12px;color:var(--secondary-text-color,#68737d)}
    .composition{padding:14px 16px;display:grid;gap:10px;margin-bottom:12px}.composition-row{display:grid;grid-template-columns:minmax(0,1fr) auto;gap:12px;align-items:center}.composition-label{font-size:14px}.composition-label b{font-size:18px}.composition-detail{font-size:12px;color:var(--secondary-text-color,#68737d);text-align:right}.composition-row+.composition-row{padding-top:10px;border-top:1px solid color-mix(in srgb,var(--divider-color,#dfe3e8) 70%,transparent)}
    .section-title{margin:18px 3px 9px;font-size:16px;font-weight:800}.groups{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:10px}.group{padding:15px}.group-head{display:flex;justify-content:space-between;gap:10px;align-items:center}.group h3{margin:0;font-size:17px}.pill{padding:5px 9px;border-radius:999px;background:color-mix(in srgb,var(--status-color) 13%,transparent);color:var(--status-color);font-size:12px;font-weight:800}.group-metrics{display:grid;grid-template-columns:repeat(3,1fr);gap:7px;margin-top:13px}.metric{padding:9px 5px;border-radius:13px;background:color-mix(in srgb,var(--primary-background-color,#f4f6f8) 88%,transparent);text-align:center}.metric b{display:block;font-size:17px}.metric small{color:var(--secondary-text-color,#68737d)}
    .group-reference{margin-top:10px;padding:9px 11px;border-radius:13px;background:color-mix(in srgb,var(--primary-background-color,#f4f6f8) 88%,transparent);font-size:12px;color:var(--secondary-text-color,#68737d)}.group-reference b{color:var(--primary-text-color,#17191c)}
    .empty{padding:28px;text-align:center}.empty ha-icon{--mdc-icon-size:46px;color:var(--secondary-text-color,#68737d)}.empty h2{margin:10px 0 6px}.empty p{margin:0 auto;max-width:560px;color:var(--secondary-text-color,#68737d)}.empty button{margin-top:17px;border:0;border-radius:14px;padding:11px 16px;background:#111418;color:#fff;font-weight:750;cursor:pointer}
    .controls{padding:10px;display:grid;grid-template-columns:minmax(220px,1fr) 220px 220px;gap:8px;position:sticky;top:0;z-index:2}.controls input,.controls select{height:44px;border:1px solid var(--divider-color,#dfe3e8);border-radius:14px;background:var(--card-background-color,#fff);color:inherit;padding:0 13px;min-width:0}
    .device-list{display:grid;gap:8px;margin-top:10px}.device{width:100%;padding:13px 14px;border:1px solid var(--divider-color,#dfe3e8);border-radius:17px;background:var(--card-background-color,#fff);color:inherit;display:grid;grid-template-columns:minmax(0,1fr) auto;gap:10px;text-align:left;cursor:pointer}.device-main{min-width:0;display:grid;gap:4px}.device-name{font-weight:800;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}.device-sub{display:block;color:var(--secondary-text-color,#68737d);font-size:12px;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}.device-side{text-align:right}.device-side .pill{display:inline-block}.health{display:block;margin-top:5px;font-size:12px;color:var(--secondary-text-color,#68737d)}
    .problem-section{margin-top:16px}.problem-heading{display:flex;align-items:center;justify-content:space-between;gap:12px;margin:0 3px 8px}.problem-heading h2{margin:0;font-size:16px}.problem-count{min-width:28px;padding:4px 8px;border-radius:999px;background:color-mix(in srgb,var(--status-color) 13%,transparent);color:var(--status-color);font-size:12px;font-weight:800;text-align:center}.problem-section .device-list{margin-top:0}.problem-reference{margin-top:20px;padding-top:3px;border-top:1px solid color-mix(in srgb,var(--divider-color,#dfe3e8) 82%,transparent)}.condition-tags{display:flex;flex-wrap:wrap;justify-content:flex-end;gap:5px;margin-top:6px}.condition-tag{padding:3px 7px;border-radius:999px;background:color-mix(in srgb,var(--status-color) 11%,transparent);color:var(--status-color);font-size:11px;font-weight:700}
    .problem-note{margin:0 3px 8px;font-size:12px;color:var(--secondary-text-color,#68737d)}
    .problem-standalone{margin-top:16px}
    .problem-device{min-width:0;background:var(--card-background-color,#fff);border:1px solid var(--divider-color,#dfe3e8);border-radius:16px}
    .problem-device summary{list-style:none;display:grid;grid-template-columns:minmax(0,1fr) auto;gap:7px 10px;align-items:center;padding:11px 14px;cursor:pointer;border-radius:16px}
    .problem-device summary::-webkit-details-marker{display:none}.problem-device summary:focus-visible{outline:2px solid var(--primary-color,#03a9d9);outline-offset:-3px}
    .problem-caption{display:grid;gap:3px;overflow-wrap:anywhere}.problem-caption small{font-size:12px;color:var(--secondary-text-color,#68737d)}
    .problem-chevron{--mdc-icon-size:20px;color:var(--secondary-text-color,#68737d)}.problem-device[open] .problem-chevron{transform:rotate(180deg)}
    .problem-badges{grid-column:1/-1;display:flex;flex-wrap:wrap;gap:5px}
    .problem-details{display:grid;gap:6px;margin:0 10px 10px;padding-top:8px;border-top:1px solid var(--divider-color,#dfe3e8)}
    .problem-details h3{margin:4px 3px 0;font-size:12px;color:var(--secondary-text-color,#68737d)}
    .problem-details .device{padding:9px 10px;border-radius:10px}
    .problem-details .device-side{max-width:180px}.problem-details .pill{white-space:normal}
    .problem-data-warning{padding:14px 16px;margin-bottom:16px;border-color:color-mix(in srgb,var(--status-color) 35%,var(--divider-color,#dfe3e8));background:color-mix(in srgb,var(--status-color) 7%,var(--card-background-color,#fff))}.problem-data-warning h2{margin:0;font-size:16px;color:var(--status-color)}.problem-data-warning p{margin:5px 0 0;color:var(--secondary-text-color,#68737d);font-size:13px}
    .diag{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:10px}.diag .card{padding:17px}.diag h3{margin:0 0 12px}.diag-row{display:flex;justify-content:space-between;gap:12px;padding:8px 0;border-bottom:1px solid color-mix(in srgb,var(--divider-color,#dfe3e8) 65%,transparent)}.diag-row:last-child{border:0}.diag-row span{color:var(--secondary-text-color,#68737d)}code{word-break:break-all;font-size:12px}
    @media(max-width:850px){.stats{grid-template-columns:repeat(3,1fr)}.groups{grid-template-columns:repeat(2,1fr)}.controls{grid-template-columns:1fr 1fr}.controls input{grid-column:1/-1}.diag{grid-template-columns:1fr}}
    @media(max-width:560px){.content{padding:10px 9px 18px}.hero{grid-template-columns:1fr}.stats{grid-template-columns:repeat(2,1fr);gap:7px}.composition-row{grid-template-columns:1fr;gap:3px}.composition-detail{text-align:left}.groups{grid-template-columns:1fr}.controls{grid-template-columns:1fr;position:static}.controls input{grid-column:auto}.device{grid-template-columns:minmax(0,1fr)}.device-side{text-align:left}.condition-tags{justify-content:flex-start}}
    @container(max-width:400px){.tab span{font-size:10px}.tab ha-icon{--mdc-icon-size:24px}}
    .native .title{background:color-mix(in srgb,#8a765e 10%,var(--card-background-color,#fff));border-color:color-mix(in srgb,#8a765e 22%,var(--divider-color,#d8d3cd))}
    .native .header-action{border-radius:8px}.native .title:active{background:color-mix(in srgb,#8a765e 17%,var(--card-background-color,#fff))}
    .native .tab.active{background:color-mix(in srgb,#f5c443 24%,var(--card-background-color,#fff));color:var(--primary-text-color,#17191c);box-shadow:inset 0 0 0 1px var(--primary-text-color,#17191c)}
    .native[data-mode=phone] nav .tab{height:52px;padding:3px 1px;border:1px solid var(--divider-color,#dfe3e8);border-radius:8px;background:var(--card-background-color,#fff);color:var(--primary-text-color,#17191c)}
    .native[data-mode=phone] nav .tab.active{border-color:var(--primary-text-color,#17191c);background:color-mix(in srgb,#f5c443 24%,var(--card-background-color,#fff));box-shadow:none}
    .native[data-mode=phone] nav .tab span{font-size:clamp(9px,2.7cqi,12px);line-height:1.2;letter-spacing:-.12px}
    .native[data-mode=phone] nav .tab ha-icon{--mdc-icon-size:clamp(19px,5.5cqi,25px)}
    .native[data-mode=phone] .native-stats{grid-template-columns:repeat(2,minmax(0,1fr));gap:7px}
    .native[data-mode=phone] .native-stats .stat{padding:9px 8px;border-radius:12px}
    .native[data-mode=phone] .native-stats .stat:last-child{grid-column:1/-1;display:flex;align-items:center;justify-content:center;gap:7px;padding:5px 8px;background:transparent}
    .native[data-mode=phone] .native-stats .stat:last-child b{font-size:16px}
    .native .refresh.idle{color:inherit}.native .device-name,.native .device-sub{white-space:normal;overflow-wrap:anywhere}
    .native.shell[data-mode=desktop]{grid-template-rows:calc(60px + env(safe-area-inset-top,0px)) 68px minmax(0,1fr)}
    .native[data-mode=desktop] nav{grid-row:2;padding:6px;max-width:1280px;width:100%;margin-inline:auto}
    .native[data-mode=desktop] .viewport{grid-row:3;grid-column:1}
    .native[data-mode=desktop] nav .tab{flex-direction:row;gap:8px}
    .native .native-overview{--thumb:76px;grid-template-columns:minmax(0,1fr) var(--thumb) auto;gap:8px;padding:10px;overflow:hidden}
    .native-overview h2{overflow-wrap:anywhere}.native-overview p{font-size:13px;margin:6px 0 0}
    .overview-art{width:var(--thumb);aspect-ratio:1;display:grid;place-items:center;
      padding:10px;border:1px solid var(--divider-color,#d8d3cd);border-radius:12px;
      color:var(--secondary-text-color,#566475);background:color-mix(in srgb,#8a765e 9%,var(--card-background-color,#fff))}
    .overview-art svg{width:100%;height:auto;max-height:100%}
    .overview-actions,.overview-modes{display:flex;align-items:center;gap:6px}
    .overview-actions button{height:44px;min-width:44px;border:1px solid var(--divider-color,#d8d3cd);border-radius:8px;
      color:inherit;background:var(--card-background-color,#fff);cursor:pointer;padding:0 10px;
      display:flex;align-items:center;justify-content:center;gap:5px;font-weight:750}
    .overview-actions button:focus-visible{outline:2px solid currentColor;outline-offset:2px}
    .overview-actions .overview-mode{width:44px;padding:0}
    .overview-actions .overview-mode[aria-pressed=true]{border-color:currentColor;background:color-mix(in srgb,#f5c443 24%,var(--card-background-color,#fff))}
    .overview-actions .overview-primary{background:#f5c443;color:#20262e;border-color:#f5c443;white-space:nowrap}
    .native[data-mode=phone] .native-overview{--thumb:94px;grid-template-columns:minmax(0,1fr) var(--thumb) 94px}
    .native[data-mode=phone] .overview-actions{width:94px;flex-direction:column;align-items:stretch}
    .native[data-mode=phone] .overview-primary{padding:0 3px;font-size:12px}
    .native[data-mode=phone] .overview-primary ha-icon{--mdc-icon-size:16px}
    @container(max-width:620px){
      .native .native-overview{--thumb:94px;grid-template-columns:minmax(0,1fr) var(--thumb) 94px;gap:6px}
      .native .overview-actions{width:94px;flex-direction:column;align-items:stretch}
      .native .overview-primary{padding:0 3px;font-size:12px}.native .overview-primary ha-icon{--mdc-icon-size:16px}
      .native .native-overview h2{font-size:20px;line-height:1.13}
      .native[data-mode=desktop] nav .tab{flex-direction:column;gap:2px}
    }
    @container(max-width:359px){
      .native .native-overview,.native[data-mode=phone] .native-overview{--thumb:68px}
      .native .native-overview h2{font-size:17px}
    }
    @media(prefers-reduced-motion:reduce){.refresh.busy ha-icon{animation:none}}
  `;
}

export class NikasDeviceAvailabilityPanel extends HTMLElement {
  constructor() {
    super();
    this.attachShadow({ mode: "open" });
    this._hass = null;
    this._panel = null;
    this._snapshot = this._readSnapshot(null);
    this._snapshotSignature = JSON.stringify(this._snapshot);
    this._activeTab = "summary";
    this._query = "";
    this._groupFilter = "all";
    this._conditionFilter = "all";
    this._labelRegistries = null;
    this._labelLoadState = "idle";
    this._labelLoadGeneration = 0;
    this._shellRendered = false;
    this._refreshState = "idle";
    this._refreshTimer = null;
    this._refreshGeneration = 0;
    this._refreshError = "";
    this._zoom = 1;
    this._pinch = null;
  }

  set hass(value) {
    const registryAccessBecameAvailable = typeof this._hass?.callWS !== "function"
      && typeof value?.callWS === "function";
    this._hass = value;
    const snapshot = this._readSnapshot(value);
    const signature = JSON.stringify(snapshot);
    if (signature !== this._snapshotSignature) {
      this._snapshot = snapshot;
      this._snapshotSignature = signature;
      if (this._shellRendered) this._patchTelemetry();
    }
    if (registryAccessBecameAvailable && this._activeTab === "labels") this._loadLabels();
  }
  get hass() { return this._hass; }
  _readSnapshot(hass) { return buildAvailabilitySnapshot(hass?.states || {}); }
  get _native() { return false; }
  _requestRefresh() { return refreshAvailabilitySources(this._hass, this._snapshot); }
  get _title() { return "Доступность устройств"; }
  get _shortTitle() { return "Доступность"; }
  set panel(value) {
    this._panel = value;
    if (this._shellRendered) this._patchVersionSubtitle();
  }
  get panel() { return this._panel; }

  _versionSubtitle() {
    return `UI ${UI_VERSION} · Интеграция ${this._panel?.config?.integration_version || "—"}`;
  }

  _patchVersionSubtitle() {
    const subtitle = this.shadowRoot.getElementById("title")?.querySelector("small");
    if (subtitle) subtitle.textContent = this._versionSubtitle();
  }

  connectedCallback() {
    if (!this._shellRendered) this._renderShell();
    this._patchRefreshButton();
    this._patchActiveView();
    if (this._activeTab === "labels") this._loadLabels();
  }

  disconnectedCallback() {
    ++this._labelLoadGeneration;
    ++this._refreshGeneration;
    if (this._refreshTimer !== null) clearTimeout(this._refreshTimer);
    this._refreshTimer = null;
    this._refreshState = "idle";
    this._refreshError = "";
    this._removeZoomListeners?.();
  }

  _renderShell() {
    this.shadowRoot.innerHTML = `
      <style>${panelStyles()}</style>
      <div class="shell ${this._native ? "native" : ""}">
        <header aria-label="Верхнее меню">
          <button id="menu" type="button" class="header-action menu" title="Меню Home Assistant" aria-label="Меню Home Assistant"><ha-icon icon="mdi:menu" aria-hidden="true"></ha-icon></button>
          <button id="title" type="button" class="title" title="${this._title} · обзор Home Assistant" aria-label="${this._title}. Вернуться в обзор Home Assistant">
            <span class="title-heading"><strong><span class="title-full">${this._title}</span><span class="title-compact" aria-hidden="true">${this._shortTitle}</span></strong></span><small>${escapeHtml(this._versionSubtitle())}</small>
          </button>
          <button id="refresh" type="button" class="header-action refresh idle" title="Обновить" aria-label="Обновить" aria-busy="false"><ha-icon icon="mdi:refresh" aria-hidden="true"></ha-icon></button>
        </header>
        <div id="refresh-status" class="sr-only" role="status" aria-live="polite" aria-atomic="true"></div>
        <div id="refresh-error" class="refresh-error" role="alert" hidden></div>
        <main id="viewport" class="viewport"><div id="canvas" class="canvas"><section id="content" class="content"></section></div></main>
        <nav aria-label="Разделы панели">
          <button class="tab active" data-tab="summary"><ha-icon icon="mdi:view-dashboard-outline"></ha-icon><span>Сводка</span></button>
          <button class="tab" data-tab="problems"><ha-icon icon="mdi:alert-circle-outline"></ha-icon><span>Проблемы</span></button>
          <button class="tab" data-tab="devices"><ha-icon icon="mdi:access-point-check"></ha-icon><span>Устройства</span></button>
          <button class="tab" data-tab="labels"><ha-icon icon="mdi:tag-multiple-outline"></ha-icon><span>Ярлыки</span></button>
          <button class="tab" data-tab="diagnostics"><ha-icon icon="mdi:stethoscope"></ha-icon><span>Диагностика</span></button>
        </nav>
      </div>`;
    this._shellRendered = true;
    this.shadowRoot.getElementById("menu")?.addEventListener("click", () => {
      this.dispatchEvent(new CustomEvent("hass-toggle-menu", { bubbles: true, composed: true }));
    });
    this.shadowRoot.getElementById("refresh")?.addEventListener("click", () => this._refresh());
    this.shadowRoot.getElementById("title")?.addEventListener("click", () => {
      const declared = this._panel?.config?.parent_route;
      const parent = typeof declared === "string" && declared.split(/[?#]/)[0] !== window.location.pathname
        ? declared : "/home/overview";
      if (!navigatePanel(parent)) navigatePanel("/home/overview");
    });
    this.shadowRoot.querySelectorAll(".tab").forEach((button) => {
      button.addEventListener("click", () => this._activateTab(button.dataset.tab));
    });
    this._installViewListeners();
    this._installZoom();
  }

  _installViewListeners() {
    const content = this.shadowRoot.getElementById("content");
    if (!content) return;
    // One delegated listener per event, not one new handler per HA update.
    content.addEventListener("input", event => {
      if (event.target.id !== "search") return;
      this._query = event.target.value;
      this._renderDevices(content);
    });
    content.addEventListener("change", event => {
      if (event.target.id === "group-filter") this._groupFilter = event.target.value;
      else if (event.target.id === "condition-filter") this._conditionFilter = event.target.value;
      else return;
      this._renderDevices(content);
    });
    content.addEventListener("focusout", event => {
      if (event.target.localName !== "select") return;
      queueMicrotask(() => {
        if (this.isConnected && this._activeTab === "devices") this._renderDevices(content, true);
      });
    });
    content.addEventListener("click", event => {
      const device = event.target.closest?.(".device[data-entity]");
      if (device) dispatchMoreInfo(this, device.dataset.entity);
      else if (event.target.closest?.("#diagnostic-problems")) {
        this._activateTab("problems");
        this.shadowRoot.querySelector('nav [data-tab="problems"]')?.focus({preventScroll:true});
      } else if (event.target.closest?.(".overview-mode")) {
        this._selectLayout(event.target.closest(".overview-mode").dataset.layout);
      }
      else if (event.target.closest?.("#open-integration")) navigatePanel("/config/integrations");
      else if (event.target.closest?.("#retry-labels")) this._loadLabels();
    });
  }

  _activateTab(tab) {
    if (!["summary", "problems", "devices", "labels", "diagnostics"].includes(tab) || tab === this._activeTab) return;
    this._activeTab = tab;
    this.shadowRoot.querySelectorAll(".tab").forEach((button) => {
      button.classList.toggle("active", button.dataset.tab === tab);
    });
    const viewport = this.shadowRoot.getElementById("viewport");
    if (viewport) viewport.scrollTop = 0;
    this._patchActiveView();
    if (tab === "labels") this._loadLabels();
  }

  async _loadLabels() {
    const generation = ++this._labelLoadGeneration;
    this._labelLoadState = "loading";
    if (this._activeTab === "labels") this._patchActiveView();
    try {
      const registries = await fetchAvailabilityLabelRegistries(this._hass);
      if (!this.isConnected || generation !== this._labelLoadGeneration) return;
      this._labelRegistries = registries;
      this._labelLoadState = "ready";
    } catch (_error) {
      if (!this.isConnected || generation !== this._labelLoadGeneration) return;
      this._labelRegistries = null;
      this._labelLoadState = "error";
    }
    if (this._activeTab === "labels") this._patchActiveView();
  }

  _patchTelemetry() {
    this._patchActiveView(true);
  }

  _patchViewMarkup(content, markup, telemetry = false) {
    const template = content.ownerDocument.createElement("template");
    template.innerHTML = markup;
    patchWorkChildren(content, template.content, telemetry);
  }

  _patchActiveView(telemetry = false) {
    const content = this.shadowRoot.getElementById("content");
    if (!content) return;
    if (this._native && this._activeTab !== "summary" && ["waiting","disconnected"].includes(this._snapshot.status)) {
      this._patchViewMarkup(content,this._nativeEmpty(),telemetry);
      return;
    }
    if (this._activeTab === "problems") this._renderProblems(content, telemetry);
    else if (this._activeTab === "devices") this._renderDevices(content, telemetry);
    else if (this._activeTab === "labels") this._renderLabels(content, telemetry);
    else if (this._activeTab === "diagnostics") this._renderDiagnostics(content, telemetry);
    else this._renderSummary(content, telemetry);
  }

  _renderSummary(content, telemetry = false) {
    const snapshot = this._snapshot;
    if (this._native) {
      const hero = this._overviewMarkup();
      if (["waiting","disconnected"].includes(snapshot.status)) {
        this._patchViewMarkup(content,hero+this._nativeEmpty(),telemetry);return;
      }
      const t = snapshot.totals;
      if (snapshot.status === "registry_pending") {
        this._patchViewMarkup(content,`${hero}${this._registryWarning()}<section class="stats">${this._stat("Состояний получено",t.total)}</section>`,telemetry);
        return;
      }
      this._patchViewMarkup(content,`
        ${hero}
        <section class="stats native-stats">${this._stat("Всего",t.total)}${this._stat("Доступно",t.online)}${this._stat("Недоступно",t.offline)}${this._stat("Неизвестно",t.unknown)}${this._stat("Справочно",snapshot.composition.non_essential)}</section>
        <h2 class="section-title">По помещениям</h2><section class="groups" data-key="groups">${snapshot.groups.map(group=>this._groupCard(group)).join("")}</section>`, telemetry);
      return;
    }
    if (snapshot.status === "no_integration") {
      this._patchViewMarkup(content, `<div class="empty"><ha-icon icon="mdi:shield-off-outline"></ha-icon><h2>Entity Availability не обнаружена</h2><p>Установите или запустите интеграцию и создайте группы контролируемых сущностей.</p><button id="open-integration">Открыть интеграции</button></div>`, telemetry);
      return;
    }
    const [label, tone, icon] = statusMeta(snapshot.status);
    const t = snapshot.totals;
    this._patchViewMarkup(content, `
      <section class="hero ${tone}"><div class="hero-status"><div class="hero-icon"><ha-icon icon="${icon}"></ha-icon></div><div><h2>${label}</h2><p>${snapshot.groups.length} групп · ${t.total} контролируемых сущностей</p></div></div></section>
      <section class="stats">
        ${this._stat("Всего",t.total)}${this._stat("Доступно",t.online)}${this._stat("Недоступно",t.offline)}${this._stat("Устарели",t.stale)}${this._stat("Батарея",t.low_battery)}${this._stat("Сигнал",t.poor_signal)}
      </section>
      ${this._compositionCard(snapshot.composition)}
      <h2 class="section-title">Группы контроля</h2>
      <section class="groups" data-key="groups">${snapshot.groups.map((group) => this._groupCard(group)).join("")}</section>`, telemetry);
  }

  _stat(label, value) { return `<div class="stat"><b>${value}</b><span>${label}</span></div>`; }

  _compositionCard(composition) {
    const mainSuppressed = composition.suppressed
      ? ` · ${composition.suppressed} исключено`
      : "";
    const referenceSuppressed = composition.non_essential_suppressed
      ? ` · ${composition.non_essential_suppressed} исключено`
      : "";
    return `<section class="card composition"><div class="composition-row"><span class="composition-label"><b>${composition.essential}</b> основных</span><span class="composition-detail">${this._snapshot.totals.online} доступно · ${this._snapshot.totals.offline} недоступно${mainSuppressed}</span></div><div class="composition-row"><span class="composition-label"><b>${composition.non_essential}</b> не влияют на статус</span><span class="composition-detail">${composition.non_essential_online} доступно · ${composition.non_essential_offline} отключено${referenceSuppressed}</span></div></section>`;
  }

  _groupCard(group) {
    const meta = group.condition === "healthy"
      ? ["Всё доступно", "ok"]
      : group.condition === "problem" ? ["Есть проблемы", "bad"]
        : group.condition === "reference_only" ? ["Справочно", "muted"] : ["Нет данных", "muted"];
    const reference = group.nonEssential
      ? `<div class="group-reference"><b>${group.nonEssential}</b> не влияют на статус · ${group.nonEssentialOnline} доступно · ${group.nonEssentialOffline} отключено${group.nonEssentialSuppressed ? ` · ${group.nonEssentialSuppressed} исключено` : ""}</div>`
      : "";
    return `<article class="card group ${meta[1]}" data-key="group:${escapeHtml(group.slug)}"><div class="group-head"><h3>${escapeHtml(group.name)}</h3><span class="pill">${meta[0]}</span></div><div class="group-metrics"><div class="metric"><b>${group.online}</b><small>доступно</small></div><div class="metric"><b>${group.offline}</b><small>недоступно</small></div><div class="metric"><b>${group.stale + group.lowBattery + group.poorSignal + (group.unknown || 0)}</b><small>внимание</small></div></div>${reference}</article>`;
  }

  _nativeEmpty() {
    return this._snapshot.status === "disconnected"
      ? '<div class="empty"><h2>Нет связи с Home Assistant</h2><p>Текущие состояния не проверены.</p></div>'
      : '<div class="empty"><h2>Нет данных Home Assistant</h2><p>Пока нет доступных для просмотра состояний.</p></div>';
  }

  _registryWarning() {
    return '<section class="card problem-data-warning warn"><h2>Ярлыки ещё не загружены</h2><p>Пока Home Assistant не передал реестры, сводка проблем не рассчитывается. Полученные состояния можно посмотреть во вкладке «Устройства».</p></section>';
  }

  _renderProblems(content, telemetry = false) {
    if (this._native && ["waiting","disconnected"].includes(this._snapshot.status)) {
      this._patchViewMarkup(content,this._nativeEmpty(),telemetry);return;
    }
    if (this._native && this._snapshot.status === "registry_pending") {
      this._patchViewMarkup(content,this._registryWarning(),telemetry);return;
    }
    if (this._snapshot.status === "no_integration") {
      this._patchViewMarkup(content, `<div class="empty"><ha-icon icon="mdi:shield-off-outline"></ha-icon><h2>Entity Availability не обнаружена</h2><p>Установите или запустите интеграцию и создайте группы контролируемых сущностей.</p><button id="open-integration">Открыть интеграции</button></div>`, telemetry);
      return;
    }
    if (this._native) {
      this._renderNativeProblems(content, telemetry);
      return;
    }
    const grouped = buildAvailabilityProblemGroups(this._snapshot);
    const unavailableCount = this._snapshot.diagnostics.unavailableSources.length;
    const dataWarning = unavailableCount
      ? `<section class="card problem-data-warning warn"><h2>Есть источники без данных</h2><p>${unavailableCount} ${unavailableCount === 1 ? "группа не передаёт" : "группы не передают"} актуальное состояние. Известные проблемы показаны ниже.</p></section>`
      : "";
    if (!grouped.essential.length && !grouped.nonEssential.length) {
      this._patchViewMarkup(content, dataWarning || `<div class="empty"><ha-icon icon="mdi:shield-check-outline"></ha-icon><h2>Проблемных устройств нет</h2><p>Все контролируемые устройства работают без замечаний.</p></div>`, telemetry);
      return;
    }
    const essential = grouped.essential.map(group => this._problemSection(group)).join("");
    const referenceItems = grouped.nonEssential.flatMap(group => group.items);
    const reference = referenceItems.length
      ? `<section class="problem-reference muted"><div class="problem-heading"><h2>Не влияют на общий статус</h2><span class="problem-count">${referenceItems.length}</span></div><div class="device-list" data-key="problem-reference-list">${referenceItems.map(item => this._deviceRow(item, true)).join("")}</div></section>`
      : "";
    this._patchViewMarkup(content, `${dataWarning}${essential}${reference}`, telemetry);
  }

  _renderNativeProblems(content, telemetry) {
    const {devices, standalone, reference} = buildNativeProblemDevices(this._snapshot);
    if (!devices.length && !standalone.length && !reference.length) {
      this._patchViewMarkup(content, '<div class="empty"><h2>Нет недоступных или неизвестных состояний в списке</h2><p>Это не подтверждает связь с каждым устройством.</p></div>', telemetry);
      return;
    }
    const section = (key, title, groups, style, note = "") => groups.length
      ? `<section class="${style}" data-key="native-problems:${key}"><div class="problem-heading"><h2>${title}</h2><span class="problem-count">${groups.length}</span></div>${note ? `<p class="problem-note">${note}</p>` : ""}<div class="device-list">${groups.map(group => this._problemDeviceCard(group)).join("")}</div></section>`
      : "";
    this._patchViewMarkup(content,
      section("devices", "Устройства с проблемными состояниями", devices, "problem-section bad",
        "По состояниям сущностей в Home Assistant, не по питанию или связи.") +
      section("standalone", "Сущности без устройства", standalone, "problem-standalone warn") +
      section("reference", "Не влияют на общий статус", reference, "problem-reference muted"), telemetry);
  }

  _problemDeviceCard(group) {
    const badges = [
      group.offline ? `<span class="pill bad">${group.offline} недоступно</span>` : "",
      group.unknown ? `<span class="pill warn">${group.unknown} неизвестно</span>` : "",
      !group.items.length ? `<span class="pill muted">Справочно: ${group.reference.length}</span>` : "",
    ].join("");
    return `<details class="problem-device" data-key="${escapeHtml(group.key)}"><summary>
      <span class="problem-caption"><strong>${escapeHtml(group.name)}</strong><small>${escapeHtml(group.place)}</small></span>
      <ha-icon class="problem-chevron" icon="mdi:chevron-down" aria-hidden="true"></ha-icon>
      <span class="problem-badges">${badges}</span>
      </summary><div class="problem-details">${group.items.map(item => this._deviceRow(item, true, true)).join("")}
      ${group.reference.length ? `<h3>Справочно</h3>${group.reference.map(item => this._deviceRow(item, true, true)).join("")}` : ""}
      </div></details>`;
  }

  _problemSection(group) {
    const [label, tone] = CONDITION[group.condition] || CONDITION.no_data;
    const heading = group.condition === "offline" ? "Недоступны / нет связи" : label;
    return `<section class="problem-section ${tone}" data-key="problem:${escapeHtml(group.condition)}"><div class="problem-heading"><h2>${heading}</h2><span class="problem-count">${group.items.length}</span></div><div class="device-list" data-key="problem-list:${escapeHtml(group.condition)}">${group.items.map(item => this._deviceRow(item, true)).join("")}</div></section>`;
  }

  _renderDevices(content, telemetry = false) {
    const groups = [...this._snapshot.groups].sort((left, right) => left.name.localeCompare(right.name, "ru"));
    // Keep a removed selected group visible until the user chooses a new filter.
    if (this._groupFilter !== "all" && !groups.some(group => group.slug === this._groupFilter)) {
      groups.push({ slug: this._groupFilter, name: `${this._groupFilter} (нет данных)` });
    }
    const items = filterAvailabilityItems(this._snapshot, this._query, this._groupFilter, this._conditionFilter);
    this._patchViewMarkup(content, `
      ${this._native && this._snapshot.status === "registry_pending" ? this._registryWarning() : ""}
      <section class="controls"><input id="search" type="search" value="${escapeHtml(this._query)}" placeholder="${this._native ? "Поиск по полученным состояниям" : "Поиск устройства или entity ID"}" aria-label="Поиск"><select id="group-filter" aria-label="Группа"><option value="all">Все группы</option>${groups.map((group) => `<option data-key="option:${escapeHtml(group.slug)}" value="${escapeHtml(group.slug)}" ${this._groupFilter === group.slug ? "selected" : ""}>${escapeHtml(group.name)}</option>`).join("")}</select><select id="condition-filter" aria-label="Состояние"><option value="all">Все состояния</option>${Object.entries(CONDITION).filter(([key]) => key !== "no_data").map(([key,value]) => `<option value="${key}" ${this._conditionFilter === key ? "selected" : ""}>${value[0]}</option>`).join("")}</select></section>
      <div class="device-list" data-key="device-list">${items.length ? items.map((item) => this._deviceRow(item)).join("") : `<div class="empty"><ha-icon icon="mdi:magnify-close"></ha-icon><h2>Ничего не найдено</h2><p>Измените строку поиска или фильтры.</p></div>`}</div>`, telemetry);

  }

  _renderLabels(content, telemetry = false) {
    if (this._snapshot.status === "no_integration") {
      this._patchViewMarkup(content, `<div class="empty"><h2>Entity Availability не обнаружена</h2><p>Нет контролируемых сущностей для распределения по ярлыкам.</p></div>`, telemetry);
      return;
    }
    if (this._labelLoadState === "error") {
      this._patchViewMarkup(content, `<div class="empty"><ha-icon icon="mdi:alert-circle-outline"></ha-icon><h2>Не удалось загрузить ярлыки</h2><p>Проверьте доступ к реестрам Home Assistant и повторите запрос.</p><button id="retry-labels" type="button">Повторить</button></div>`, telemetry);
      return;
    }
    if (this._labelLoadState !== "ready") {
      this._patchViewMarkup(content, `<div class="empty"><h2>Загружаем ярлыки…</h2></div>`, telemetry);
      return;
    }
    const groups = buildAvailabilityLabelGroups(this._snapshot, this._labelRegistries);
    const sections = groups.map(group => {
      const key = group.id === null ? "unlabeled" : `id:${group.id}`;
      return `<section class="problem-section muted" data-key="label:${escapeHtml(key)}"><div class="problem-heading"><h2>${escapeHtml(group.name)}</h2><span class="problem-count">${group.items.length}</span></div><div class="device-list" data-key="label-list:${escapeHtml(key)}">${group.items.map(item => this._deviceRow(item, true)).join("")}</div></section>`;
    }).join("");
    this._patchViewMarkup(content, sections || `<div class="empty"><h2>Контролируемых сущностей нет</h2></div>`, telemetry);
  }

  _deviceRow(item, showAllConditions = false, compact = false) {
    const [label,tone] = CONDITION[item.condition] || CONDITION.no_data;
    const details = [];
    if (item.battery !== null) details.push(`АКБ ${item.battery}%`);
    if (item.signal) details.push(`Сигнал ${item.signal.value}${item.signal.unit ? ` ${escapeHtml(item.signal.unit)}` : ""}`);
    if (item.offlineSince) details.push(`${this._native ? "Состояние HA с" : "с"} ${formatTimestamp(item.offlineSince)}`);
    else if (item.lastSeen) details.push(`${this._native ? "Запись HA" : "данные"} ${formatTimestamp(item.lastSeen)}`);
    if (item.platform) details.push(escapeHtml(item.platform));
    if (item.nonEssential) details.push("не влияет на статус");
    const secondary = showAllConditions
      ? (item.conditions || []).slice(1).map(condition => {
        const [secondaryLabel, secondaryTone] = CONDITION[condition] || CONDITION.no_data;
        return `<span class="condition-tag ${secondaryTone}">${secondaryLabel}</span>`;
      }).join("")
      : "";
    return `<button class="device" data-key="device:${escapeHtml(item.group)}:${escapeHtml(item.entityId)}" data-entity="${escapeHtml(item.entityId)}"><span class="device-main"><span class="device-name">${escapeHtml(item.name)}</span><span class="device-sub">${compact ? "" : `${escapeHtml(item.groupName)} · ${item.deviceName ? `${escapeHtml(item.deviceName)} · ` : ""}`}${escapeHtml(item.entityId)}</span></span><span class="device-side ${tone}"><span class="pill">${label}</span>${secondary ? `<span class="condition-tags">${secondary}</span>` : ""}<span class="health">${details.join(" · ") || " "}</span></span></button>`;
  }

  _renderDiagnostics(content, telemetry = false) {
    const snapshot = this._snapshot;
    if (this._native) {
      this._patchViewMarkup(content,`<section class="diag"><article class="card"><h3>Источники</h3>
        <div class="diag-row"><span>Состояния</span><b>Home Assistant</b></div>
        <div class="diag-row"><span>Реестры устройств и сущностей</span><b>${snapshot.diagnostics.registryReady ? "Получены" : "Нет данных"}</b></div>
        <div class="diag-row"><span>Сущностей видно</span><b>${snapshot.totals.total}</b></div>
        <div class="diag-row"><span>С пометкой watchdog_ignore</span><b>${snapshot.composition.non_essential}</b></div></article>
        <article class="card"><h3>Как читать статусы</h3><p>«Недоступно»: Home Assistant не получает состояние сущности. Проверь устройство и его интеграцию. Причину (питание, сеть или облако) по этому статусу установить нельзя.</p><p>«Неизвестно»: значение пока не определено. Время в строке относится к записи Home Assistant, а не к последнему сигналу устройства.</p></article></section>`,telemetry);
      return;
    }
    const sourceRows = snapshot.groups.map((group) => `<div class="diag-row"><span>${escapeHtml(group.name)}</span><code>${escapeHtml(group.sourceEntityId)}</code></div>`).join("");
    this._patchViewMarkup(content, `<section class="diag"><article class="card"><h3>Источник данных</h3><div class="diag-row"><span>Интеграция</span><b>${snapshot.status === "no_integration" ? "Не обнаружена" : "Entity Availability 0.5.3+"}</b></div><div class="diag-row"><span>Групп</span><b>${snapshot.groups.length}</b></div><div class="diag-row"><span>Без данных</span><b>${snapshot.diagnostics.unavailableSources.length}</b></div><div class="diag-row"><span>Последнее обновление панели</span><b>${new Intl.DateTimeFormat("ru-RU",{hour:"2-digit",minute:"2-digit",second:"2-digit"}).format(new Date())}</b></div></article><article class="card"><h3>Обнаруженные группы</h3>${sourceRows || `<p>Источники не найдены.</p>`}</article></section>`, telemetry);
  }

  _patchRefreshButton() {
    const button = this.shadowRoot.getElementById("refresh");
    if (!button) return;
    const state = this._refreshState;
    const labels = {
      idle: "Обновить", busy: "Обновление данных",
      success: "Запрос обновления выполнен", error: "Не удалось обновить данные",
    };
    const label = labels[state];
    const className = `header-action refresh ${state}`;
    if (button.className !== className) button.className = className;
    if (button.disabled !== (state === "busy")) button.disabled = state === "busy";
    for (const [name, value] of Object.entries({ "aria-label": label, "aria-busy": String(state === "busy"), title: label })) {
      if (button.getAttribute(name) !== value) button.setAttribute(name, value);
    }
    const glyph = state === "success" ? "mdi:check" : state === "error" ? "mdi:alert-circle-outline" : "mdi:refresh";
    const icon = button.querySelector("ha-icon");
    if (icon && icon.getAttribute("icon") !== glyph) icon.setAttribute("icon", glyph);
    const status = this.shadowRoot.getElementById("refresh-status");
    const announcement = state === "idle" || state === "error" ? "" : label;
    if (status && status.textContent !== announcement) status.textContent = announcement;
    const error = this.shadowRoot.getElementById("refresh-error");
    if (error) {
      if (error.textContent !== this._refreshError) error.textContent = this._refreshError;
      if (error.hidden !== !this._refreshError) error.hidden = !this._refreshError;
    }
  }

  async _refresh() {
    if (this._refreshState === "busy" || !this.isConnected) return;
    // A deliberate retry cancels the previous result deadline before starting.
    if (this._refreshTimer !== null) clearTimeout(this._refreshTimer);
    this._refreshTimer = null;
    const generation = ++this._refreshGeneration;
    this._refreshState = "busy";
    this._refreshError = "";
    this._patchRefreshButton();
    let result = "success";
    try {
      await this._requestRefresh();
    } catch (_error) {
      result = "error";
    }
    if (generation !== this._refreshGeneration || !this.isConnected) return;
    this._refreshState = result;
    if (result === "error") this._refreshError = "Не удалось обновить данные. Повторите попытку.";
    this._patchRefreshButton();
    // Successful API completion is not new telemetry. The normal hass setter
    // remains the only data source; the request never rebuilds the work view.
    this._refreshTimer = setTimeout(() => {
      if (generation !== this._refreshGeneration || !this.isConnected) return;
      this._refreshTimer = null;
      this._refreshState = "idle";
      this._patchRefreshButton();
    }, 1400);
  }

  _installZoom() {
    const viewport = this.shadowRoot.getElementById("viewport");
    const canvas = this.shadowRoot.getElementById("canvas");
    if (!viewport || !canvas || !this.addEventListener) return;
    const distance = (touches) => Math.hypot(
      touches[0].clientX - touches[1].clientX,
      touches[0].clientY - touches[1].clientY,
    );
    let lastTwoFingerTap = 0;
    const start = (event) => {
      if (event.touches?.length !== 2) return;
      const now = Date.now();
      if (now - lastTwoFingerTap < 340) {
        this._zoom = 1;
        canvas.style.transform = "";
        canvas.style.width = "";
        viewport.classList.remove("zoomed");
      }
      lastTwoFingerTap = now;
      this._pinch = { distance: distance(event.touches), zoom: this._zoom };
    };
    const move = (event) => {
      if (event.touches?.length !== 2 || !this._pinch) return;
      event.preventDefault();
      this._zoom = Math.min(1.8, Math.max(.8, this._pinch.zoom * distance(event.touches) / this._pinch.distance));
      canvas.style.transform = `scale(${this._zoom})`;
      canvas.style.width = `${100 / this._zoom}%`;
      viewport.classList.toggle("zoomed", Math.abs(this._zoom - 1) > .01);
    };
    const end = () => { this._pinch = null; };
    this.addEventListener("touchstart", start, { passive: true });
    this.addEventListener("touchmove", move, { passive: false });
    this.addEventListener("touchend", end, { passive: true });
    this._removeZoomListeners = () => {
      this.removeEventListener("touchstart", start);
      this.removeEventListener("touchmove", move);
      this.removeEventListener("touchend", end);
    };
  }
}

export class NikasDeviceDiagnosticsPanel extends NikasDeviceAvailabilityPanel {
  constructor() {
    super();
    this._layoutOverride = null;
    this._layoutObserver = typeof ResizeObserver === "function"
      ? new ResizeObserver(() => this._syncLayout()) : null;
  }
  connectedCallback() {
    super.connectedCallback();
    this._syncLayout();
    this._layoutObserver?.observe(this);
  }
  disconnectedCallback() {
    this._layoutObserver?.disconnect();
    super.disconnectedCallback();
  }
  _effectiveLayout() {
    return this._layoutOverride || (this.clientWidth >= 850 ? "desktop" : "phone");
  }
  _selectLayout(layout) {
    if (!["phone","desktop"].includes(layout)) return;
    this._layoutOverride = this._layoutOverride === layout ? null : layout;
    this._syncLayout();
  }
  _syncLayout() {
    const mode = this._effectiveLayout();
    const shell = this.shadowRoot.querySelector(".native");
    if (shell) shell.dataset.mode = mode;
    this.shadowRoot.querySelectorAll(".overview-mode").forEach(button => {
      button.setAttribute("aria-pressed", String(button.dataset.layout === mode));
    });
  }
  _overviewMarkup() {
    const mode = this._effectiveLayout();
    return `<section class="hero native-overview" data-key="overview-header">
      <div><h2>Состояние устройств</h2><p>Данные Home Assistant</p></div>
      <div class="overview-art" role="img" aria-label="Схема диагностики">
        <svg viewBox="0 0 64 64" aria-hidden="true" fill="none" stroke="currentColor" stroke-width="3" stroke-linecap="round" stroke-linejoin="round">
          <rect x="10" y="12" width="38" height="43" rx="6"/><path d="M22 12V8h14v4M17 33h7l4-8 5 15 4-7h6"/>
          <circle cx="47" cy="45" r="9" fill="#efeae3"/><path d="m53 52 6 6"/>
        </svg>
      </div>
      <div class="overview-actions">
        <button id="diagnostic-problems" class="overview-primary" type="button"><ha-icon icon="mdi:alert-circle-outline" aria-hidden="true"></ha-icon><span>Проблемы</span></button>
        <div class="overview-modes" role="group" aria-label="Вид панели">
          <button type="button" class="overview-mode" data-layout="phone" aria-label="Телефон" title="Телефон" aria-pressed="${mode==="phone"}"><ha-icon icon="mdi:cellphone" aria-hidden="true"></ha-icon></button>
          <button type="button" class="overview-mode" data-layout="desktop" aria-label="ПК" title="ПК" aria-pressed="${mode==="desktop"}"><ha-icon icon="mdi:monitor" aria-hidden="true"></ha-icon></button>
        </div>
      </div>
    </section>`;
  }
  get _native() { return true; }
  get _title() { return "Диагностика устройств"; }
  get _shortTitle() { return "Диагностика"; }
  _readSnapshot(hass) { return buildNativeAvailabilitySnapshot(hass); }
  async _requestRefresh() {
    const hass = this._hass;
    if (hass?.connected === false || typeof hass?.callWS !== "function") throw Error("Home Assistant недоступен");
    const states = await hass.callWS({type:"get_states"});
    if (!Array.isArray(states)) throw Error("Некорректный ответ Home Assistant");
    // The subscribed frontend state stays authoritative; a racing request cannot overwrite it.
    if (this._activeTab === "labels" && this.isConnected) await this._loadLabels();
  }
}

if (!customElements.get("nikas-device-availability-panel")) {
  customElements.define("nikas-device-availability-panel", NikasDeviceDiagnosticsPanel);
}
