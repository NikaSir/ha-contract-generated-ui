const GROUP_SUMMARY = /^sensor\.entity_availability_(.+)_group_summary$/;

const asObject = (value) => value && typeof value === "object" && !Array.isArray(value)
  ? value
  : {};
const asList = (value) => Array.isArray(value) ? value.filter((item) => typeof item === "string") : [];
const asNumber = (value) => {
  const number = Number(value);
  return Number.isFinite(number) ? number : 0;
};

function groupDisplayName(slug, attributes) {
  const explicit = attributes.group_name;
  if (typeof explicit === "string" && explicit.trim()) return explicit.trim();
  const friendly = typeof attributes.friendly_name === "string"
    ? attributes.friendly_name
    : "";
  const cleaned = friendly
    .replace(/^Entity Availability\s*-\s*/i, "")
    .replace(/\s*(Group summary|Сводка группы)\s*$/i, "")
    .trim();
  if (cleaned) return cleaned;
  return slug.replaceAll("_", " ").replace(/^./, (letter) => letter.toUpperCase());
}

export function discoverAvailabilityGroups(states = {}) {
  return Object.entries(asObject(states))
    .map(([entityId, state]) => {
      const match = entityId.match(GROUP_SUMMARY);
      if (!match) return null;
      const attributes = asObject(state?.attributes);
      return {
        entityId,
        slug: match[1],
        name: groupDisplayName(match[1], attributes),
        state: String(state?.state ?? "unavailable"),
        attributes,
      };
    })
    .filter(Boolean)
    .sort((left, right) => left.name.localeCompare(right.name, "ru"));
}

const PROBLEM_CONDITIONS = Object.freeze([
  "offline",
  "stale",
  "low_battery",
  "poor_signal",
  "unknown",
]);

function conditionsFor(entityId, attributes, states, memberEntityIds) {
  const offline = new Set(asList(attributes.offline_entities));
  const offlineNonEssential = new Set(asList(attributes.offline_entities_non_essential));
  const stale = new Set([
    ...asList(attributes.stale_entities),
    ...asList(attributes.stale_entities_non_essential),
  ]);
  const lowBattery = new Set([
    ...asList(attributes.low_battery_entities),
    ...asList(attributes.low_battery_entities_non_essential),
  ]);
  const poorSignal = new Set([
    ...asList(attributes.poor_signal_entities),
    ...asList(attributes.poor_signal_entities_non_essential),
  ]);
  const suppressed = asObject(attributes.suppressed_until);
  const conditions = [];
  if (offline.has(entityId) || offlineNonEssential.has(entityId)) conditions.push("offline");
  if (stale.has(entityId)) conditions.push("stale");
  if (lowBattery.has(entityId)) conditions.push("low_battery");
  if (poorSignal.has(entityId)) conditions.push("poor_signal");
  if (!conditions.length && Object.hasOwn(suppressed, entityId)) conditions.push("suppressed");
  if (!conditions.length && memberEntityIds.some(memberId => states?.[memberId]?.state === "unknown")) {
    conditions.push("unknown");
  }
  return conditions.length ? conditions : ["online"];
}

const CONDITION_WEIGHT = Object.freeze({
  offline: 0,
  stale: 1,
  low_battery: 2,
  poor_signal: 3,
  unknown: 4,
  suppressed: 5,
  online: 6,
});

function buildGroup(source, states) {
  const attributes = source.attributes;
  const unavailable = ["unavailable", "unknown"].includes(source.state);
  if (unavailable) {
    return {
      slug: source.slug,
      name: source.name,
      sourceEntityId: source.entityId,
      condition: "no_data",
      total: 0,
      essential: 0,
      nonEssential: 0,
      nonEssentialOnline: 0,
      nonEssentialOffline: 0,
      nonEssentialSuppressed: 0,
      online: 0,
      offline: 0,
      stale: 0,
      lowBattery: 0,
      poorSignal: 0,
      suppressed: 0,
      items: [],
    };
  }

  const entities = asList(attributes.entities_collapsed).length
    ? asList(attributes.entities_collapsed)
    : asList(attributes.entities);
  const names = asObject(attributes.display_names);
  const battery = asObject(attributes.battery_levels);
  const signal = asObject(attributes.signal_levels);
  const signalUnits = asObject(attributes.signal_units);
  const offlineSince = asObject(attributes.offline_since);
  const lastSeen = asObject(attributes.last_seen);
  const nonEssential = new Set(asList(attributes.non_essential_entities));
  const rowMembers = asObject(attributes.row_members);
  const items = entities.map((entityId) => {
    const memberEntityIds = asList(rowMembers[entityId]).length
      ? asList(rowMembers[entityId])
      : [entityId];
    const conditions = conditionsFor(entityId, attributes, states, memberEntityIds);
    return {
      entityId,
      memberEntityIds,
      name: typeof names[entityId] === "string" ? names[entityId] : entityId,
      group: source.slug,
      groupName: source.name,
      condition: conditions[0],
      conditions,
      nonEssential: nonEssential.has(entityId),
      battery: Number.isFinite(Number(battery[entityId])) ? Number(battery[entityId]) : null,
      signal: Number.isFinite(Number(signal[entityId]))
        ? { value: Number(signal[entityId]), unit: String(signalUnits[entityId] || "") }
        : null,
      offlineSince: typeof offlineSince[entityId] === "string" ? offlineSince[entityId] : null,
      lastSeen: typeof lastSeen[entityId] === "string" ? lastSeen[entityId] : null,
    };
  });
  const problemCount = asNumber(attributes.offline)
    + asNumber(attributes.stale)
    + asNumber(attributes.low_battery)
    + asNumber(attributes.poor_signal);
  return {
    slug: source.slug,
    name: source.name,
    sourceEntityId: source.entityId,
    condition: problemCount > 0 ? "problem" : "healthy",
    total: asNumber(attributes.total_entities ?? source.state),
    essential: asNumber(attributes.essential ?? (
      asNumber(attributes.total_entities ?? source.state) - asNumber(attributes.non_essential)
    )),
    nonEssential: asNumber(attributes.non_essential),
    nonEssentialOnline: asNumber(attributes.non_essential_online),
    nonEssentialOffline: asNumber(attributes.non_essential_offline),
    nonEssentialSuppressed: asNumber(attributes.non_essential_suppressed),
    online: asNumber(attributes.online),
    offline: asNumber(attributes.offline),
    stale: asNumber(attributes.stale),
    lowBattery: asNumber(attributes.low_battery),
    poorSignal: asNumber(attributes.poor_signal),
    suppressed: asNumber(attributes.suppressed),
    items,
  };
}

export function buildAvailabilitySnapshot(states = {}) {
  const sources = discoverAvailabilityGroups(states);
  const emptyTotals = {
    total: 0,
    online: 0,
    offline: 0,
    stale: 0,
    low_battery: 0,
    poor_signal: 0,
  };
  const emptyComposition = {
    essential: 0,
    non_essential: 0,
    suppressed: 0,
    non_essential_online: 0,
    non_essential_offline: 0,
    non_essential_suppressed: 0,
  };
  if (!sources.length) {
    return {
      status: "no_integration",
      totals: emptyTotals,
      composition: emptyComposition,
      groups: [],
      items: [],
      diagnostics: { unavailableSources: [], missingOptionalData: [] },
      updateEntityIds: [],
    };
  }

  const groups = sources.map(source => buildGroup(source, states)).sort((left, right) => {
    const leftWeight = left.condition === "no_data" ? 0 : left.condition === "problem" ? 1 : 2;
    const rightWeight = right.condition === "no_data" ? 0 : right.condition === "problem" ? 1 : 2;
    return leftWeight - rightWeight || left.name.localeCompare(right.name, "ru");
  });
  const totals = groups.reduce((result, group) => ({
    total: result.total + group.total,
    online: result.online + group.online,
    offline: result.offline + group.offline,
    stale: result.stale + group.stale,
    low_battery: result.low_battery + group.lowBattery,
    poor_signal: result.poor_signal + group.poorSignal,
  }), { ...emptyTotals });
  const composition = groups.reduce((result, group) => ({
    essential: result.essential + group.essential,
    non_essential: result.non_essential + group.nonEssential,
    suppressed: result.suppressed + group.suppressed,
    non_essential_online: result.non_essential_online + group.nonEssentialOnline,
    non_essential_offline: result.non_essential_offline + group.nonEssentialOffline,
    non_essential_suppressed: result.non_essential_suppressed + group.nonEssentialSuppressed,
  }), { ...emptyComposition });
  const items = groups.flatMap((group) => group.items).sort((left, right) => (
    (CONDITION_WEIGHT[left.condition] ?? 99) - (CONDITION_WEIGHT[right.condition] ?? 99)
    || left.name.localeCompare(right.name, "ru")
  ));
  const unavailableSources = groups
    .filter((group) => group.condition === "no_data")
    .map((group) => group.sourceEntityId);
  const problem = totals.offline + totals.stale + totals.low_battery + totals.poor_signal > 0;
  return {
    status: unavailableSources.length ? "no_data" : problem ? "problem" : "healthy",
    totals,
    composition,
    groups,
    items,
    diagnostics: { unavailableSources, missingOptionalData: [] },
    updateEntityIds: sources.map((source) => source.entityId).sort(),
  };
}

export function buildAvailabilityProblemGroups(snapshot) {
  const grouped = { essential: [], nonEssential: [] };
  for (const bucket of ["essential", "nonEssential"]) {
    const nonEssential = bucket === "nonEssential";
    for (const condition of PROBLEM_CONDITIONS) {
      const items = (snapshot?.items || []).filter(item => (
        item.nonEssential === nonEssential && item.condition === condition
      ));
      if (items.length) grouped[bucket].push({ condition, items });
    }
  }
  return grouped;
}

/** Group native problem rows by registry identity, never by display name. */
export function buildNativeProblemDevices(snapshot) {
  const groups = new Map();
  for (const item of snapshot?.items || []) {
    if (!["offline", "unknown"].includes(item.condition)) continue;
    const key = item.deviceId ? `problem-device:${item.deviceId}` : `problem-entity:${item.entityId}`;
    if (!groups.has(key)) groups.set(key, {
      key, deviceId: item.deviceId, name: item.deviceName || item.name,
      deviceArea: item.deviceArea, items: [], reference: [], offline: 0, unknown: 0,
    });
    const group = groups.get(key);
    if (item.nonEssential) group.reference.push(item);
    else {
      group.items.push(item);
      group[item.condition] += 1;
    }
  }
  const result = { devices: [], standalone: [], reference: [] };
  for (const group of groups.values()) {
    const rooms = [...new Set([...group.items, ...group.reference].map(item => item.groupName))];
    group.place = group.deviceArea || rooms.sort((a, b) => a.localeCompare(b, "ru")).join(", ");
    result[group.items.length ? (group.deviceId ? "devices" : "standalone") : "reference"].push(group);
  }
  for (const bucket of Object.values(result)) bucket.sort((a, b) =>
    Number(b.offline > 0) - Number(a.offline > 0)
    || a.name.localeCompare(b.name, "ru") || a.key.localeCompare(b.key));
  return result;
}

export function buildAvailabilityLabelGroups(snapshot, registries = {}) {
  const labels = Array.isArray(registries?.labels) ? registries.labels : [];
  const rawEntities = registries?.entities?.entities ?? registries?.entities;
  const entities = Array.isArray(rawEntities) ? rawEntities : [];
  const devices = Array.isArray(registries?.devices) ? registries.devices : [];
  const labelNames = new Map(labels.map(label => [label.label_id, label.name]));
  const entityIndex = new Map(entities.map(entity => [entity.ei ?? entity.entity_id, entity]));
  const deviceIndex = new Map(devices.map(device => [device.id, device]));
  const groups = new Map();
  const seen = new Set();
  for (const item of snapshot?.items || []) {
    if (seen.has(item.entityId)) continue;
    seen.add(item.entityId);
    const labelIds = new Set();
    for (const entityId of item.memberEntityIds || [item.entityId]) {
      const entity = entityIndex.get(entityId);
      for (const labelId of asList(entity?.lb ?? entity?.labels)) labelIds.add(labelId);
      const device = deviceIndex.get(entity?.di ?? entity?.device_id);
      for (const labelId of asList(device?.labels)) labelIds.add(labelId);
    }
    for (const labelId of labelIds.size ? labelIds : [null]) {
      if (!groups.has(labelId)) groups.set(labelId, {
        id: labelId,
        name: labelId === null ? "Без ярлыка" : String(labelNames.get(labelId) || labelId),
        items: [],
      });
      groups.get(labelId).items.push(item);
    }
  }
  return [...groups.values()]
    .map(group => ({ ...group, items: group.items.sort((a, b) =>
      a.name.localeCompare(b.name, "ru") || a.entityId.localeCompare(b.entityId)) }))
    .sort((a, b) => a.id === null ? 1 : b.id === null ? -1
      : a.name.localeCompare(b.name, "ru") || a.id.localeCompare(b.id));
}

export function filterAvailabilityItems(
  snapshot,
  query = "",
  group = "all",
  condition = "all",
) {
  const needle = String(query).trim().toLocaleLowerCase("ru");
  return (snapshot?.items || []).filter((item) => {
    if (group !== "all" && item.group !== group) return false;
    if (condition !== "all" && item.condition !== condition) return false;
    if (!needle) return true;
    return `${item.name} ${item.entityId} ${item.groupName} ${item.deviceName || ""} ${item.platform || ""}`
      .toLocaleLowerCase("ru")
      .includes(needle);
  });
}

/** Diagnostics use the HA frontend's permission-filtered states, not group summaries. */
export function buildNativeAvailabilitySnapshot(hass) {
  const states = asObject(hass?.states);
  const entities = asObject(hass?.entities);
  const devices = asObject(hass?.devices);
  const areas = asObject(hass?.areas);
  const connected = hass?.connected !== false;
  const registryReady = Boolean(hass?.entities && hass?.devices);
  const items = [];
  const groupMap = new Map();
  const totals = { total: 0, online: 0, offline: 0, unknown: 0 };
  const composition = {
    essential: 0, non_essential: 0, suppressed: 0,
    non_essential_online: 0, non_essential_offline: 0, non_essential_suppressed: 0,
  };
  if (connected) for (const [entityId, live] of Object.entries(states)) {
    const entity = entities[entityId];
    const device = devices[entity?.device_id];
    if (GROUP_SUMMARY.test(entityId) || entity?.disabled_by || entity?.hidden_by
        || entity?.hidden || device?.disabled_by || typeof live?.state !== "string") continue;
    const attributes = asObject(live.attributes);
    const nonEssential = [entity?.labels, device?.labels].some(labels =>
      asList(labels).includes("watchdog_ignore"));
    const condition = live.state === "unavailable" ? "offline"
      : live.state === "unknown" || !live.state ? "unknown" : "online";
    const areaId = entity?.area_id ?? device?.area_id ?? "__no_area__";
    const groupName = areas[areaId]?.name || "Без помещения";
    const group = groupMap.get(areaId) ?? {
      slug: areaId, name: groupName, online: 0, offline: 0, unknown: 0,
      nonEssential: 0, nonEssentialOnline: 0, nonEssentialOffline: 0,
      nonEssentialSuppressed: 0, stale: 0, lowBattery: 0, poorSignal: 0,
    };
    groupMap.set(areaId, group);
    if (!nonEssential) {
      totals[condition] += 1;
      group[condition] += 1;
      composition.essential += 1;
    } else {
      composition.non_essential += 1;
      group.nonEssential += 1;
      if (condition === "online") {group.nonEssentialOnline += 1;composition.non_essential_online += 1;}
      if (condition === "offline") {group.nonEssentialOffline += 1;composition.non_essential_offline += 1;}
    }
    const numeric = condition === "online" && live.state.trim() && Number.isFinite(Number(live.state))
      ? Number(live.state) : null;
    items.push({
      entityId, memberEntityIds: [entityId],
      name: attributes.friendly_name || entity?.name || entityId,
      deviceId: typeof entity?.device_id === "string" ? entity.device_id : null,
      deviceArea: areas[device?.area_id]?.name || "",
      deviceName: device?.name_by_user || device?.name || "",
      platform: typeof entity?.platform === "string" ? entity.platform : "",
      group: areaId, groupName, condition, conditions: [condition], nonEssential,
      battery: attributes.device_class === "battery" && attributes.unit_of_measurement === "%"
        && numeric !== null && numeric >= 0 && numeric <= 100 ? numeric : null,
      signal: attributes.device_class === "signal_strength" && numeric !== null
        && typeof attributes.unit_of_measurement === "string"
        ? {value: numeric, unit: attributes.unit_of_measurement} : null,
      offlineSince: condition === "offline" ? live.last_changed : null,
      lastSeen: live.last_updated,
    });
  }
  totals.total = items.length;
  const groups = [...groupMap.values()].map(group => ({
    ...group, condition: group.offline || group.unknown ? "problem" : group.online ? "healthy" : "reference_only",
  })).sort((a, b) => Number(b.condition === "problem") - Number(a.condition === "problem")
    || a.name.localeCompare(b.name, "ru"));
  items.sort((a, b) => CONDITION_WEIGHT[a.condition] - CONDITION_WEIGHT[b.condition]
    || String(a.name).localeCompare(String(b.name), "ru"));
  return {
    status: !connected ? "disconnected" : !items.length ? "waiting"
      : !registryReady ? "registry_pending"
      : !composition.essential ? "reference_only"
      : totals.offline || totals.unknown ? "problem" : "healthy",
    totals, composition, groups, items,
    diagnostics: {unavailableSources: [], registryReady},
  };
}
