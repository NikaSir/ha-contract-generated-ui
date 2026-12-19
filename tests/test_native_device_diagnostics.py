import json
from pathlib import Path
import subprocess

ROOT = Path(__file__).parents[1]
HARNESS = ROOT / "tests/device_availability_panel_harness.mjs"


def run(mode, **payload):
    return json.loads(subprocess.run(
        ["node", str(HARNESS)], input=json.dumps({"operation": mode, **payload}),
        text=True, capture_output=True, check=True, cwd=ROOT,
    ).stdout)


def test_native_registered_panel_does_not_need_group_summary():
    view = run("native_view", hass={
        "connected": True,
        "states": {
            "binary_sensor.door": {"state": "unavailable", "last_changed": "2026-12-18T21:05:00Z",
                                   "attributes": {"friendly_name": "Дверь <улица>"}},
            "sensor.temperature": {"state": "unknown", "attributes": {}},
            "sensor.battery": {"state": "0", "attributes": {"device_class": "battery", "unit_of_measurement": "%"}},
            "sensor.disabled": {"state": "on"},
            "sensor.entity_availability_old_group_summary": {"state": "2"},
            "media_player.tv": {"state": "unavailable"},
        },
        "entities": {
            "binary_sensor.door": {"device_id": "d", "platform": "mqtt"},
            "sensor.disabled": {"disabled_by": "user"},
            "media_player.tv": {"device_id": "tv"},
        },
        "devices": {"d": {"area_id": "yard", "name": "Датчик"}, "tv": {"labels": ["watchdog_ignore"]}},
        "areas": {"yard": {"name": "Двор"}},
    })
    snap = view["snapshot"]
    assert snap["status"] == "problem"
    assert (snap["totals"]["total"], snap["totals"]["offline"], snap["totals"]["unknown"]) == (4, 1, 1)
    items = {item["entityId"]: item for item in snap["items"]}
    assert items["binary_sensor.door"]["groupName"] == "Двор"
    assert items["binary_sensor.door"]["platform"] == "mqtt"
    assert items["media_player.tv"]["nonEssential"] is True
    assert items["sensor.battery"]["battery"] == 0
    assert "Дверь &lt;улица&gt;" in view["problems"]
    assert "Entity Availability не обнаружена" not in view["summary"]
    assert "Диагностика устройств" in view["header"]


def test_native_empty_and_disconnected_are_not_healthy():
    for connected, expected in [(True, "Нет данных Home Assistant"), (False, "Нет связи с Home Assistant")]:
        result = run("native_view", hass={"connected": connected, "states": {}})
        assert expected in result["summary"]
        assert "Всё доступно" not in result["summary"]


def test_native_refresh_is_read_only():
    result = run("native_refresh")
    assert result == {"calls": ["get_states"], "status": "success"}
