"""Verify the shipped bundle and its release metadata."""
import ast
import json
from pathlib import Path
import subprocess

from scripts.build_device_availability_bundle import BUNDLE, build_bundle
from scripts.nikas_repository_contract import import_graph

ROOT = Path(__file__).parents[1]
PACKAGE = ROOT / "custom_components" / "contract_generated_ui"


def constants():
    tree = ast.parse((PACKAGE / "const.py").read_text())
    return {
        node.targets[0].id: node.value.value
        for node in tree.body
        if isinstance(node, ast.Assign)
        and isinstance(node.targets[0], ast.Name)
        and isinstance(node.value, ast.Constant)
    }


def test_committed_panel_is_the_deterministic_standalone_bundle():
    bundle = BUNDLE.read_bytes()
    assert bundle == build_bundle()
    # Script parsing rejects static import/export syntax, including `export {}`.
    syntax = subprocess.run(
        ["node", "--input-type=commonjs", "--check"], input=bundle, capture_output=True,
    )
    assert syntax.returncode == 0, syntax.stderr.decode()
    entrypoint = BUNDLE.relative_to(ROOT).as_posix()
    graph = import_graph(ROOT, entrypoint)
    assert set(graph["files"]) == {entrypoint}
    assert graph["edges"] == []
    assert graph["missing"] == []
    assert graph["unresolved"] == []


def test_panel_version_and_loading_key():
    manifest = json.loads((PACKAGE / "manifest.json").read_text(encoding="utf-8"))
    assert 'UI_VERSION = "1.0.0-beta009"' in BUNDLE.read_text(encoding="utf-8")
    assert constants()["DEVICE_AVAILABILITY_PANEL_BUILD"] == "b009"
    assert constants()["INTEGRATION_VERSION"] == manifest["version"] == "0.42.5"


def test_validation_attribute_keeps_its_public_name():
    assert constants()["ATTR_VALIDATION_LEVEL"] == "validation_level"
    assert constants()["VALIDATION_LEVEL"] == "contract_core_v1"
