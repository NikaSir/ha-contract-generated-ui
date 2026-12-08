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

    assert profile["source_revision"] == "770d088e5363cc1a0084ba0155f6bf1b20113e54"
    assert profile["domain"] == "water_treatment"
    artifact, = profile["artifacts"]
    assert artifact["ui_version"] == "0.2.0-beta010"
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
