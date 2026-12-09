"""Production navigation inventory preserves the live acceptance boundary."""

import json
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
EXPECTED = {
    "ha-ho-sc-8w": (
        "b83dc801c6640891a0858c17ad70b49763ea71cf",
        "custom_components/nikas_ho_sc_8w/frontend/irrigation-panel.js",
        182,
    ),
    "ha-keenetic-hero-4g": (
        "c6531f7e9725d1c3fe9d155165ab582e7ec4456e",
        "custom_components/keenetic_hero_4g/frontend/keenetic-panel-bundle.js",
        96,
    ),
    "ha-lider-voltage-control": (
        "67a283584837cdc8bebaa6aa5e0fd09cc9846972",
        "custom_components/lider_voltage_control/frontend/lider-voltage-control-panel.js",
        46,
    ),
    "ha-nikas-access": (
        "99c5df93ee669b098feff650fb0755290bae8882",
        "custom_components/nikas_access/frontend/nikas-access-panel.js",
        14,
    ),
    "ha-nikas-climate": (
        "e8e4236c0c65494ea4eb10484af7761a0244b280",
        "custom_components/nikas_climate/frontend/nikas-climate-production.js",
        20,
    ),
    "ha-nikas-dyson": (
        "e8ad59042bdb8806cec2c1bdc21a24f191c73641",
        "custom_components/nikas_dyson/frontend/nikas-dyson-panel.js",
        3,
    ),
    "ha-nikas-house": (
        "5f70917e608bd28677eb226091844ad00853793e",
        "custom_components/nikas_house/frontend/dist/nikas-house-overview.js",
        12,
    ),
    "ha-nikas-rooms": (
        "a48263ab1c0f086d0d52d0dbaa149fa400b98f46",
        "custom_components/nikas_rooms/frontend/nikas-rooms-panel.js",
        8,
    ),
    "ha-s8-omni": (
        "61801a9ff5052b3063c645fa55dd083a4d507910",
        "custom_components/s8_omni/frontend/s8-omni-production.js",
        134,
    ),
    "ha-stark-solarpower": (
        "12146fce8663c7e744a1143f6d27662755e62dd9",
        "custom_components/stark_solarpower/frontend/stark-solarpower-panel-bundle.js",
        77,
    ),
    "ha-starline-telemetry": (
        "04e3d93470f336b354511a9e897c8590a8f1e597",
        "custom_components/starline_telemetry/frontend/starline-app.js",
        60,
    ),
    "ha-vless-gateway": (
        "2195a32a13b85316bf726bb4cf296663f0f24f19",
        "custom_components/vless_gateway/frontend/vless-gateway-panel.js",
        24,
    ),
    "ha-water-accounting": (
        "99af9314d8b952e8c513fe9af5597f88e52579cf",
        "custom_components/water_accounting/frontend/water-accounting-panel.js",
        7,
    ),
    "ha-zont": (
        "e6541e4190662928a5252baba43f7caa5ae3c967",
        "custom_components/zont_local/frontend/zont-ui.js",
        34,
    ),
}


@pytest.mark.parametrize("repository", EXPECTED)
def test_production_profiles_preserve_acceptance_boundary(repository: str) -> None:
    revision, path, adoption_pr = EXPECTED[repository]
    profile_path = ROOT / "deployments" / "repository-contracts" / f"{repository}.json"
    profile = json.loads(profile_path.read_text(encoding="utf-8"))
    assert profile["source_revision"] == revision
    artifact = next(item for item in profile["artifacts"] if item["id"] == "panel")
    assert artifact["path"] == path
    assert artifact["registration_evidence_paths"]
    bindings = {binding["role"]: binding for binding in artifact["bindings"]}
    assert {"entrypoint", "ui_version", "cache_key"} <= bindings.keys()
    entrypoint = bindings["entrypoint"]
    if entrypoint.get("path_mode") == "basename":
        assert Path(entrypoint["expected"]).name == Path(path).name
    else:
        assert entrypoint["expected"] == path
    assert bindings["ui_version"]["expected"] == artifact["ui_version"]

    finding = next(item for item in profile["findings"] if item["id"] == "NAV-1")
    assert finding["status"] == "fixed_pending_verification"
    assert f"PR #{adoption_pr}" in finding["note"]
    assert "/home/overview" in finding["note"]
    evidence = {record["requirement"]: record for record in profile["evidence"]}
    assert all(record["status"] == "pending" for record in evidence.values())
    assert evidence["device_acceptance"]["paths"] == []
