# Native device diagnostics plan

Keep the integration-owned /dashboard-device-availability route and five-section navigation, but register the native NikaS diagnostic panel by default. Existing “Связь устройств” Lovelace dashboard and all exclusions stay unchanged. Use visible Home Assistant state plus already delivered room/device metadata and existing label registry endpoints. Classify state, not hardware health: distinguish unavailable, unknown, empty and disconnected; no inferred stale threshold, weak signal or outages. List reported battery/signal values only when the entity reports them. Show ignored TV/software as informational diagnostic rows without changing labels. No writes or polling control services.

- Add tests against the registered browser entry point, without an Entity Availability fixture; verify registration/title/cache key and read-only refresh. Confirm red.
- Add native state adapter and integrate the shared panel shell; keep the old model and source-specific tests for compatibility but do not select it in the runtime entry point.
- Regenerate bundle, run local checks including synthetic UI acceptance. Prepare isolated draft only; no Home Assistant restart, rollout, or change to Who Fell Off.

Cold-load acceptance: when HA delivers states before the entity or device registry, show the raw search and the count of received states, but do not classify exclusions in the overview or problem totals. Once both registries arrive, separate ignored states without hiding the device in diagnostics. Search covers only permission-filtered states, not registry entries with no state.
