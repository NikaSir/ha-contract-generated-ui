"""The reviewed adoption scope must not silently lose a repository."""

import json
from pathlib import Path


def test_registry_contains_all_repositories_in_the_adoption_scope():
    registry = Path(__file__).resolve().parents[1] / "deployments/repository-contracts"
    profiles = [json.loads(path.read_text()) for path in registry.glob("*.json")]
    expected = {
        ".github", "ha-contract-generated-ui", "ha-hikvision-next", "ha-ho-sc-8w",
        "ha-keenetic-hero-4g", "ha-lider-voltage-control", "ha-nikas-access",
        "ha-nikas-climate", "ha-nikas-dyson", "ha-nikas-house", "ha-nikas-rooms", "ha-s8-omni",
        "ha-stark-solarpower", "ha-starline-telemetry", "ha-vless-gateway",
        "ha-water-accounting", "ha-water-treatment", "ha-zont", "vless-gateway",
    }
    identities = [profile["repository"] for profile in profiles]
    assert len(identities) == len(set(identities)), "Duplicate repository profile"
    assert set(identities) == {f"NikaSir/{name}" for name in expected}


def test_water_treatment_inventory_records_automated_releases_and_open_acceptance():
    registry = Path(__file__).resolve().parents[1] / "deployments" / "repository-contracts"
    profile = json.loads((registry / "ha-water-treatment.json").read_text(encoding="utf-8"))

    assert profile["source_revision"] == "9537a94ed78470c8262784b5ca98ae2afba89631"
    assert profile["domain"] == "water_treatment"
    artifact, = profile["artifacts"]
    assert artifact["ui_version"] == "0.2.0-beta011"
    bindings = {binding["role"]: binding["expected"] for binding in artifact["bindings"]}
    assert bindings["ui_version"] == bindings["cache_key"] == artifact["ui_version"]
    assert profile["publication"] == {
        "default_branch": "main",
        "github_releases": True,
        "automatic_tags": True,
    }
    assert ".github/workflows/publish.yml" in profile["observed_workflow_paths"]
    assert set(profile["existing_required_checks"]) == {"validate", "hacs", "hassfest"}
    acceptance = next(item for item in profile["evidence"] if item["requirement"] == "device_acceptance")
    assert acceptance["status"] == "pending"
    assert acceptance["paths"] == []


def test_pilot_dependency_observations_are_bound_to_registered_profiles():
    import hashlib
    import jsonschema

    root = Path(__file__).resolve().parents[1]
    registry = root / "deployments/repository-contracts"
    evidence_root = root / "deployments/repository-contract-evidence"
    schema = json.loads((root / "schemas/nikas_repository_contract.schema.json").read_text())
    report_schema = {"$ref": "#/$defs/ciReport", "$defs": schema["$defs"]}
    for name in ("ha-vless-gateway", "ha-hikvision-next"):
        profile = json.loads((registry / f"{name}.json").read_text())
        assert profile["schema_version"] == 2
        evidence = profile["ci_dependency_policy"]["evidence"]
        assert evidence["path"] == f"{name}.json"
        data = (evidence_root / evidence["path"]).read_bytes()
        assert hashlib.sha256(data).hexdigest() == evidence["sha256"]
        report = json.loads(data)
        jsonschema.Draft202012Validator(report_schema).validate(report)
        assert report["repository"] == profile["repository"]
        assert report["source_revision"] == profile["source_revision"]
        assert {cell["id"] for cell in report["cells"]} == {
            cell["id"] for cell in profile["ci_dependency_policy"]["cells"]
        }
        assert all(cell["source_revision"] == profile["source_revision"] for cell in report["cells"])
        assert all(job["source_revision"] == profile["source_revision"] for job in report["jobs"])
        # A reviewed positive dependency result cannot substitute for device acceptance.
        device = next(item for item in profile["evidence"] if item["requirement"] == "device_acceptance")
        assert device["status"] == "pending"


def test_fleet_workflow_uses_canonical_evidence_root_and_packaging():
    import yaml

    root = Path(__file__).resolve().parents[1]
    workflow = yaml.safe_load((root / ".github/workflows/nikas-fleet-inspection.yml").read_text())
    steps = workflow["jobs"]["nikas-fleet-strict-compliance"]["steps"]
    named = {step.get("name"): step for step in steps}
    assert "packaging==" in named["Install inspector dependencies"]["run"]
    inspect = named["Inspect strict compliance"]
    assert "--ci-evidence-root deployments/repository-contract-evidence" in inspect["run"]
    assert "continue-on-error" not in inspect
