import json
from pathlib import Path
import pytest

ROOT = Path(__file__).resolve().parents[1]
EXPECTED = {
    "ha-nikas-rooms": {
        "sha": "a48263ab1c0f086d0d52d0dbaa149fa400b98f46",
        "id": "A40",
        "pr": 7,
    },
    "ha-keenetic-hero-4g": {
        "sha": "c6531f7e9725d1c3fe9d155165ab582e7ec4456e",
        "id": "A41",
        "pr": 95,
    },
    "ha-s8-omni": {
        "sha": "61801a9ff5052b3063c645fa55dd083a4d507910",
        "id": "A42",
        "pr": 133,
    },
    "ha-starline-telemetry": {
        "sha": "04e3d93470f336b354511a9e897c8590a8f1e597",
        "id": "A43",
        "pr": 59,
    },
    "ha-vless-gateway": {
        "sha": "2195a32a13b85316bf726bb4cf296663f0f24f19",
        "id": "A44",
        "pr": 23,
    },
    "ha-zont": {
        "sha": "e6541e4190662928a5252baba43f7caa5ae3c967",
        "id": "A45",
        "pr": 33,
    },
    "ha-lider-voltage-control": {
        "sha": "67a283584837cdc8bebaa6aa5e0fd09cc9846972",
        "id": "A46",
        "pr": 45,
    },
}

@pytest.mark.parametrize('repo', EXPECTED)
def test_standard_governance_reconciliation_preserves_acceptance_boundary(repo):
    expected = EXPECTED[repo]
    profile = json.loads((ROOT / 'deployments/repository-contracts' / (repo + '.json')).read_text())
    assert profile['source_revision'] == expected['sha']
    finding = next((f for f in profile['findings'] if f['id'] == expected['id']), None)
    assert finding is not None
    assert finding['requirement'] == 'repository_checks'
    assert finding['status'] == 'fixed_pending_verification'
    assert 'PR #' + str(expected['pr']) in finding['note']
    evidence = {e['requirement']: e for e in profile['evidence']}
    assert {'scripts/check_standard_documents.py', 'tests/test_standard_document_sync.py'} <= set(evidence['repository_checks']['paths'])
    assert all(e['status'] == 'pending' for e in evidence.values())
    assert evidence['device_acceptance']['paths'] == []
    if repo == 'ha-s8-omni':
        artifact = profile['artifacts'][0]
        assert artifact['ui_version'] == 'v1.0.14'
        assert all(b['expected'] == artifact['ui_version'] for b in artifact['bindings'] if b['role'] in ('ui_version', 'cache_key'))
