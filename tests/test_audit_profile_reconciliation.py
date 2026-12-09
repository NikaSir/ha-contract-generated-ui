from __future__ import annotations

import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PROFILES = ROOT / "deployments" / "repository-contracts"


def load(name: str) -> dict:
    return json.loads((PROFILES / name).read_text(encoding="utf-8"))


def finding(profile: dict, finding_id: str) -> dict:
    return next(item for item in profile["findings"] if item["id"] == finding_id)


def test_hikvision_profile_tracks_fixed_main_findings() -> None:
    profile = load("ha-hikvision-next.json")
    assert profile["source_revision"] == "14843d96f51d8e2bedccb3cda32c21b1a1613e63"
    assert finding(profile, "A02")["status"] == "fixed_pending_verification"
    assert finding(profile, "A13")["status"] == "fixed_pending_verification"
    assert finding(profile, "A14")["status"] == "fixed_pending_verification"
    assert "tests/test_coordinator.py" in profile["evidence"][3]["paths"]


def test_keenetic_profile_tracks_fixed_main_finding() -> None:
    profile = load("ha-keenetic-hero-4g.json")
    assert profile["source_revision"] == "c6531f7e9725d1c3fe9d155165ab582e7ec4456e"
    assert finding(profile, "A15")["status"] == "fixed_pending_verification"
    data_quality = next(item for item in profile["evidence"] if item["requirement"] == "data_quality")
    assert "tests/test_wan_contract.py" in data_quality["paths"]


def test_house_profile_records_full_hacs_validation_without_device_acceptance() -> None:
    profile = load("ha-nikas-house.json")
    assert profile["source_revision"] == "5f70917e608bd28677eb226091844ad00853793e"
    assert "A30" in {item["id"] for item in profile["findings"]}
    assert finding(profile, "A30")["requirement"] == "repository_checks"
    assert finding(profile, "A30")["status"] == "fixed_pending_verification"
    artifacts = {artifact["id"]: artifact for artifact in profile["artifacts"]}
    assert artifacts["panel"]["ui_version"] == "1.0.3-beta008"
    assert Path(artifacts["navigation"]["path"]).name == "nikas-ui.js"
    assert Path(artifacts["hero"]["path"]).name == "nikas-house-hero.js"
    evidence = {item["requirement"]: item for item in profile["evidence"]}
    assert "tests/test_hacs_validation_contract.py" in evidence["repository_checks"]["paths"]
    assert evidence["repository_checks"]["status"] == "pending"
    assert evidence["device_acceptance"]["status"] == "pending"
    assert evidence["device_acceptance"]["paths"] == []


def test_keenetic_profile_records_required_delivery_without_device_acceptance() -> None:
    profile = load("ha-keenetic-hero-4g.json")
    assert "A28" in {item["id"] for item in profile["findings"]}
    assert finding(profile, "A28")["requirement"] == "repository_checks"
    assert finding(profile, "A28")["status"] == "fixed_pending_verification"
    evidence = {item["requirement"]: item for item in profile["evidence"]}
    for path in (".github/workflows/repository-checks.yml",
                 "scripts/build_frontend_bundle.py", "scripts/check_nikas_ui_standard.py",
                 "tests/test_required_frontend_delivery.py"):
        assert path in evidence["repository_checks"]["paths"]
    assert evidence["repository_checks"]["status"] == "pending"
    assert evidence["device_acceptance"]["status"] == "pending"
    assert evidence["device_acceptance"]["paths"] == []


def test_water_profile_records_full_hacs_validation_without_device_acceptance() -> None:
    profile = load("ha-water-accounting.json")
    assert profile["source_revision"] == "99af9314d8b952e8c513fe9af5597f88e52579cf"
    assert "A27" in {item["id"] for item in profile["findings"]}
    assert finding(profile, "A27")["requirement"] == "repository_checks"
    assert finding(profile, "A27")["status"] == "fixed_pending_verification"
    assert profile["artifacts"][0]["ui_version"] == "0.3.0-beta005"
    evidence = {item["requirement"]: item for item in profile["evidence"]}
    assert "tests/test_hacs_validation_contract.py" in evidence["repository_checks"]["paths"]
    assert evidence["repository_checks"]["status"] == "pending"
    assert evidence["device_acceptance"]["status"] == "pending"
    assert evidence["device_acceptance"]["paths"] == []


def test_hikvision_profile_records_required_regressions_without_device_acceptance() -> None:
    profile = load("ha-hikvision-next.json")
    assert "A26" in {item["id"] for item in profile["findings"]}
    assert finding(profile, "A26")["requirement"] == "repository_checks"
    assert finding(profile, "A26")["status"] == "fixed_pending_verification"
    assert profile["observed_workflow_paths"] == [
        ".github/workflows/hacs.yml", ".github/workflows/testing.yml",
    ]
    evidence = {item["requirement"]: item for item in profile["evidence"]}
    assert "tests/test_required_ci_gate.py" in evidence["repository_checks"]["paths"]
    assert ".github/workflows/hassfest.yml" not in evidence["repository_checks"]["paths"]
    assert evidence["repository_checks"]["status"] == "pending"
    assert evidence["device_acceptance"]["status"] == "pending"
    assert evidence["device_acceptance"]["paths"] == []


def test_climate_profile_tracks_fixed_main_findings() -> None:
    profile = load("ha-nikas-climate.json")
    assert profile["source_revision"] == "e8e4236c0c65494ea4eb10484af7761a0244b280"
    artifact = profile["artifacts"][0]
    assert artifact["path"] == "custom_components/nikas_climate/frontend/nikas-climate-production.js"
    assert artifact["ui_version"] == "1.4.33"
    assert finding(profile, "A07")["status"] == "fixed_pending_verification"
    assert finding(profile, "A11")["status"] == "fixed_pending_verification"
    assert finding(profile, "A12")["status"] == "fixed_pending_verification"
    assert finding(profile, "A20-CI")["status"] == "fixed_pending_verification"
    assert ".github/workflows/repository-checks.yml" in profile["observed_workflow_paths"]
    repository_checks = next(item for item in profile["evidence"] if item["requirement"] == "repository_checks")
    assert "tests/dom_stability.test.cjs" in repository_checks["paths"]


def test_lider_profile_tracks_a03_fix() -> None:
    profile = load("ha-lider-voltage-control.json")
    assert profile["source_revision"] == "67a283584837cdc8bebaa6aa5e0fd09cc9846972"
    artifact = profile["artifacts"][0]
    assert artifact["ui_version"] == "0.8.14"
    assert finding(profile, "A03")["status"] == "fixed_pending_verification"
    data_quality = next(item for item in profile["evidence"] if item["requirement"] == "data_quality")
    assert "custom_components/lider_voltage_control/frontend/lider-voltage-control-panel-core.js" in data_quality["paths"]


def test_starline_profile_tracks_a04_fix() -> None:
    profile = load("ha-starline-telemetry.json")
    assert profile["source_revision"] == "04e3d93470f336b354511a9e897c8590a8f1e597"
    artifact = profile["artifacts"][0]
    assert artifact["ui_version"] == "0.7.0-beta010"
    assert finding(profile, "A04")["status"] == "fixed_pending_verification"
    data_quality = next(item for item in profile["evidence"] if item["requirement"] == "data_quality")
    assert "tests/test_binary_quality.py" in data_quality["paths"]


def test_lider_profile_records_full_hacs_validation_without_device_acceptance() -> None:
    profile = load("ha-lider-voltage-control.json")
    assert "A29" in {item["id"] for item in profile["findings"]}
    assert finding(profile, "A29")["requirement"] == "repository_checks"
    assert finding(profile, "A29")["status"] == "fixed_pending_verification"
    assert profile["artifacts"][0]["ui_version"] == "0.8.14"
    evidence = {item["requirement"]: item for item in profile["evidence"]}
    assert "scripts/check-hacs-validation.py" in evidence["repository_checks"]["paths"]
    assert evidence["repository_checks"]["status"] == "pending"
    assert evidence["device_acceptance"]["status"] == "pending"
    assert evidence["device_acceptance"]["paths"] == []


def test_s8_profile_tracks_autonomous_production_main() -> None:
    profile = load("ha-s8-omni.json")
    assert profile["source_revision"] == "61801a9ff5052b3063c645fa55dd083a4d507910"
    artifact = profile["artifacts"][0]
    assert artifact["path"] == "custom_components/s8_omni/frontend/s8-omni-production.js"
    assert artifact["ui_version"] == "v1.0.14"
    assert finding(profile, "A05")["status"] == "fixed_pending_verification"
    assert finding(profile, "REG-S8-IMPORTS")["status"] == "fixed_pending_verification"
    assert any("v1.0.14-v1.0.9-beta007" in note for note in artifact["binding_limitations"])
    repository_checks = next(item for item in profile["evidence"] if item["requirement"] == "repository_checks")
    assert "tests/test_autonomous_production_bundle.py" in repository_checks["paths"]


def test_starline_profile_records_full_hacs_validation_without_field_acceptance() -> None:
    profile = load("ha-starline-telemetry.json")
    assert "A25" in {item["id"] for item in profile["findings"]}
    assert finding(profile, "A25")["requirement"] == "repository_checks"
    assert finding(profile, "A25")["status"] == "fixed_pending_verification"
    evidence = {item["requirement"]: item for item in profile["evidence"]}
    assert "tests/test_hacs_validation_contract.py" in evidence["repository_checks"]["paths"]
    assert evidence["repository_checks"]["status"] == "pending"
    assert evidence["device_acceptance"]["status"] == "pending"
    assert evidence["device_acceptance"]["paths"] == []


def test_starline_profile_references_current_workflow_evidence() -> None:
    profile = load("ha-starline-telemetry.json")
    assert profile["observed_workflow_paths"] == [".github/workflows/repository-checks.yml"]
    checks = next(item for item in profile["evidence"] if item["requirement"] == "repository_checks")
    assert {path for path in checks["paths"] if path.startswith(".github/workflows/")} == {
        ".github/workflows/repository-checks.yml"
    }


def test_s8_governance_reconciliation_keeps_acceptance_pending() -> None:
    profile = load("ha-s8-omni.json")
    assert "A24" in {item["id"] for item in profile["findings"]}
    governance = finding(profile, "A24")
    assert governance["requirement"] == "repository_checks"
    assert governance["status"] == "fixed_pending_verification"
    assert profile["observed_workflow_paths"] == [
        ".github/workflows/release-tag-contract.yml", ".github/workflows/repository-checks.yml",
    ]
    evidence = {item["requirement"]: item for item in profile["evidence"]}
    assert "tests/test_required_hacs_gate.py" in evidence["repository_checks"]["paths"]
    assert ".github/workflows/repository-checks.yml" in evidence["repository_checks"]["paths"]
    for requirement in ("repository_checks", "device_acceptance", "data_quality",
                        "command_safety", "lifecycle"):
        assert evidence[requirement]["status"] == "pending"
    assert evidence["device_acceptance"]["paths"] == []


def test_access_profile_tracks_merged_a08_and_a19() -> None:
    profile = load("ha-nikas-access.json")
    assert profile["source_revision"] == "99c5df93ee669b098feff650fb0755290bae8882"
    artifact = profile["artifacts"][0]
    assert artifact["ui_version"] == "1.0.0-beta003"
    assert profile["standards"]["observed_version"] == "2.2"
    assert finding(profile, "A08")["status"] == "fixed_pending_verification"
    assert finding(profile, "A19")["status"] == "fixed_pending_verification"
    lifecycle = next(item for item in profile["evidence"] if item["requirement"] == "lifecycle")
    assert "tests/test_lifecycle_reconnect.py" in lifecycle["paths"]
    repository_checks = next(item for item in profile["evidence"] if item["requirement"] == "repository_checks")
    assert "tests/test_refresh_contract.py" in repository_checks["paths"]


def test_access_profile_records_required_python_syntax_without_device_acceptance() -> None:
    profile = load("ha-nikas-access.json")
    assert "A32" in {item["id"] for item in profile["findings"]}
    assert finding(profile, "A32")["requirement"] == "repository_checks"
    assert finding(profile, "A32")["status"] == "fixed_pending_verification"
    evidence = {item["requirement"]: item for item in profile["evidence"]}
    for path in (".github/workflows/validate.yml", "scripts/check_repository.py",
                 "tests/test_python_syntax_validation.py"):
        assert path in evidence["repository_checks"]["paths"]
    assert evidence["repository_checks"]["status"] == "pending"
    assert evidence["device_acceptance"]["status"] == "pending"
    assert evidence["device_acceptance"]["paths"] == []


def test_rooms_profile_tracks_merged_a08_a09_a10_and_a19() -> None:
    profile = load("ha-nikas-rooms.json")
    assert profile["source_revision"] == "a48263ab1c0f086d0d52d0dbaa149fa400b98f46"
    artifact = profile["artifacts"][0]
    assert artifact["ui_version"] == "11.0.18"
    assert profile["standards"]["observed_version"] == "2.2"
    assert finding(profile, "A08")["status"] == "fixed_pending_verification"
    assert finding(profile, "A09")["status"] == "fixed_pending_verification"
    assert finding(profile, "A10")["status"] == "fixed_pending_verification"
    assert finding(profile, "A19")["status"] == "fixed_pending_verification"
    data_quality = next(item for item in profile["evidence"] if item["requirement"] == "data_quality")
    lifecycle = next(item for item in profile["evidence"] if item["requirement"] == "lifecycle")
    assert "tests/registry_loader_harness.js" in data_quality["paths"]
    assert "tests/test_frontend_contract.py" in lifecycle["paths"]


def test_rooms_registration_version_fix_preserves_pending_acceptance() -> None:
    profile = load("ha-nikas-rooms.json")
    assert "A33" in {item["id"] for item in profile["findings"]}
    assert finding(profile, "A33")["status"] == "fixed_pending_verification"
    artifact = profile["artifacts"][0]
    assert artifact["ui_version"] == "11.0.18"
    bindings = {item["role"]: item for item in artifact["bindings"]}
    assert bindings["cache_key"]["expected"] == artifact["ui_version"]
    evidence = {item["requirement"]: item for item in profile["evidence"]}
    assert "tests/test_registration_version.py" in evidence["repository_checks"]["paths"]
    assert all(item["status"] == "pending" for item in profile["evidence"])
    assert evidence["device_acceptance"]["paths"] == []


def test_rooms_profile_records_required_python_syntax_without_device_acceptance() -> None:
    profile = load("ha-nikas-rooms.json")
    assert "A31" in {item["id"] for item in profile["findings"]}
    assert finding(profile, "A31")["requirement"] == "repository_checks"
    assert finding(profile, "A31")["status"] == "fixed_pending_verification"
    evidence = {item["requirement"]: item for item in profile["evidence"]}
    for path in (".github/workflows/validate.yml", "scripts/check_repository.py",
                 "tests/test_python_syntax_validation.py"):
        assert path in evidence["repository_checks"]["paths"]
    assert evidence["repository_checks"]["status"] == "pending"
    assert evidence["device_acceptance"]["status"] == "pending"
    assert evidence["device_acceptance"]["paths"] == []


def test_zont_profile_tracks_merged_a16_but_keeps_field_acceptance_pending() -> None:
    profile = load("ha-zont.json")
    assert profile["source_revision"] == "e6541e4190662928a5252baba43f7caa5ae3c967"
    artifact = profile["artifacts"][0]
    assert artifact["ui_version"] == "0.12.0-beta002"
    assert finding(profile, "A16")["status"] == "fixed_pending_verification"
    data_quality = next(item for item in profile["evidence"] if item["requirement"] == "data_quality")
    assert data_quality["status"] == "pending"
    assert "tests/test_zont_dhw_truth.cjs" in data_quality["paths"]


def test_stark_profile_tracks_required_frontend_delivery_gate() -> None:
    profile = load("ha-stark-solarpower.json")
    assert profile["source_revision"] == "12146fce8663c7e744a1143f6d27662755e62dd9"
    assert finding(profile, "A17")["status"] == "fixed_pending_verification"
    assert finding(profile, "A19")["status"] == "fixed_pending_verification"
    assert finding(profile, "A23")["status"] == "fixed_pending_verification"
    repository_checks = next(item for item in profile["evidence"] if item["requirement"] == "repository_checks")
    assert "scripts/check_frontend_delivery.py" in repository_checks["paths"]
    assert "tests/test_required_frontend_delivery_gate.py" in repository_checks["paths"]


def test_stark_ui_binding_selects_current_header_in_a_bundle_with_historical_constants() -> None:
    profile = load("ha-stark-solarpower.json")
    binding = next(item for item in profile["artifacts"][0]["bindings"] if item["role"] == "ui_version")
    source = '''const UI_VERSION = "0.9.7";
const SAFE_RETURN_ROUTE = "/home/overview";
// BEGIN custom_components/stark_solarpower/frontend/stark-solarpower-panel-v098.js
(() => {
const Panel = customElements.get("stark-solarpower-panel");
const UI_VERSION = "0.9.8";

if (Panel && !Panel.prototype.__starkUiV098) {
  // Historical header implementation.
}
})();
(() => {
const Panel = customElements.get("stark-solarpower-panel");
const UI_VERSION = "0.9.11-beta007";

if (Panel) {
  Panel.prototype._headerVersionLabelV090 = function () {
'''
    values = [match.group("value") for match in re.finditer(binding["pattern"], source)]
    assert values == ["0.9.11-beta007"]


def test_canonical_profile_tracks_completed_a21_main() -> None:
    profile = load("ha-contract-generated-ui.json")
    assert profile["source_revision"] == "eff188f6a0f9b00d4a4f1256455b62026c8c9540"
    assert profile["observed_workflow_paths"] == [
        ".github/workflows/nikas-fleet-inspection.yml",
        ".github/workflows/repository-checks.yml",
    ]
    artifact, = profile["artifacts"]
    assert Path(artifact["path"]).name == "device-availability-panel.js"
    assert artifact["ui_version"] == "1.0.0-beta008"
    bindings = {binding["role"]: binding["expected"] for binding in artifact["bindings"]}
    assert bindings["ui_version"] == artifact["ui_version"]
    assert bindings["cache_key"] == "b008"
    assert bindings["integration_version"] == "0.42.4"
    assert finding(profile, "A21")["status"] == "fixed_pending_verification"
    repository_checks = next(item for item in profile["evidence"] if item["requirement"] == "repository_checks")
    assert "tests/test_ci_gate.py" in repository_checks["paths"]
    assert "tests/test_device_availability_source.py" in repository_checks["paths"]
    assert "tests/test_device_availability_header_browser.py" in repository_checks["paths"]
    assert "nikas-required-gate" in repository_checks["note"]
    assert "validate" not in finding(profile, "A21")["note"]


def test_organization_mirror_profile_tracks_current_main_without_inventing_findings() -> None:
    profile = load("nikasir-github.json")
    assert profile["source_revision"] == "67dcf53c97ab76fd8eb97f037bef119d41741888"
    assert profile["findings"] == []
    assert profile["standards"]["observed_version"] == "2.2"


def test_ha_vless_profile_tracks_document_governance_fix() -> None:
    profile = load("ha-vless-gateway.json")
    assert profile["source_revision"] == "2195a32a13b85316bf726bb4cf296663f0f24f19"
    assert {item["id"] for item in profile["findings"]} == {"A44", "NAV-1"}
    assert profile["artifacts"][0]["ui_version"] == "1.0.0-beta003"


def test_vless_service_profile_tracks_current_revision_without_inventing_findings() -> None:
    profile = load("vless-gateway.json")
    assert profile["source_revision"] == "cffc67fe792f3bde8f024ec683cf4a9f956e81f9"
    assert profile["findings"] == []
    assert profile["standards"]["applicable"] is False


def test_dyson_profile_records_merged_specialized_panel_without_live_acceptance():
    profile = load("ha-nikas-dyson.json")
    assert profile["repository"] == "NikaSir/ha-nikas-dyson"
    assert profile["source_revision"] == "e8ad59042bdb8806cec2c1bdc21a24f191c73641"
    assert profile["existing_required_checks"] == ["validate"]
    artifact = profile["artifacts"][0]
    assert artifact["path"] == "custom_components/nikas_dyson/frontend/nikas-dyson-panel.js"
    assert artifact["ui_version"] == "1.0.4"
    assert {b["role"] for b in artifact["bindings"]} >= {"entrypoint", "ui_version", "cache_key", "integration_version"}
    assert {item["id"] for item in profile["findings"]} == {"A34", "A35", "A36", "A37", "A38", "A39", "NAV-1"}
    assert all(item["status"] == "fixed_pending_verification" for item in profile["findings"])
    evidence = {item["requirement"]: item for item in profile["evidence"]}
    assert all(item["status"] == "pending" for item in evidence.values())
    assert evidence["device_acceptance"]["paths"] == []
    assert "tests/frontend.cjs" in evidence["data_quality"]["paths"]
    assert "tests/test_options.py" in evidence["data_quality"]["paths"]
    assert "tests/test_ci_gate.py" in evidence["repository_checks"]["paths"]
    assert "topics" in evidence["repository_checks"]["note"]
