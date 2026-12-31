"""Offline regression for CI-DEP-01–07; synthetic Git/CI evidence, never HA."""
from __future__ import annotations

import copy
import hashlib
import importlib.util
import json
from pathlib import Path
import subprocess
import tempfile
import unittest

SPEC = importlib.util.spec_from_file_location("nikas_ci_contract", Path(__file__).resolve().parents[1] / "scripts/nikas_repository_contract.py")
contract = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(contract)

URL = "https://github.com/NikaSir/ha-example/pull/42"
FIXTURE = "pytest-homeassistant-custom-component"
REQ = "requirements.test.txt"
MANIFEST = "custom_components/example/manifest.json"
WORKFLOW = ".github/workflows/ci.yml"
LOCK = "requirements.lock"
PINS = {"homeassistant": "2026.10.0", FIXTURE: "0.13.371", "habluetooth": "9.0.0", "home-assistant-frontend": "20260930.2"}
COMMAND = "python -m pip install --require-hashes -r requirements.lock"
WORKFLOW_TEXT = """
name: CI
jobs:
  tests:
    runs-on: ubuntu-24.04
    steps:
      - uses: actions/setup-python@v7
        with:
          python-version: "3.14"
      - name: Policy
        run: python check_policy.py
      - name: Negative
        run: python -m unittest tests.test_policy
      - name: Install
        run: python -m pip install --require-hashes -r requirements.lock
      - name: Resolver
        run: python -m pip check
      - name: Smoke
        run: python smoke.py
      - name: Functional
        run: python -m pytest
  hacs:
    steps:
      - uses: hacs/action@main
  hassfest:
    steps:
      - uses: home-assistant/actions/hassfest@master
  validate:
    if: ${{ always() }}
    needs: [tests, hacs, hassfest]
    steps:
      - name: Gate
        run: python check_gate.py
"""


class CIDependencyTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        base = Path(temporary.name)
        self.root = base / "repo"
        self.root.mkdir()
        self.evidence = base / "evidence"
        self.evidence.mkdir()
        self.git("init", "-q")
        self.git("config", "user.email", "test@example.invalid")
        self.git("config", "user.name", "Regression")
        self.git("remote", "add", "origin", "https://github.com/NikaSir/ha-example.git")
        self.write(MANIFEST, json.dumps({"domain": "example", "version": "1.0", "requirements": []}))
        self.write("hacs.json", '{"homeassistant":"2026.10.0"}')
        self.write(REQ, "\n".join(f"{n}=={v}" for n, v in PINS.items()) + "\n")
        self.write(LOCK, "\n".join(f"{n}=={v} --hash=sha256:{'a'*64}" for n, v in PINS.items()) + "\n")
        self.write(WORKFLOW, WORKFLOW_TEXT)
        self.profile = {
            "schema_version": 2, "repository": "NikaSir/ha-example", "kind": "ha_integration",
            "domain": "example", "manifest_path": MANIFEST, "artifacts": [],
            "standards": {"applicable": False, "reason": "No panel", "evidence_paths": []},
            "publication": {"default_branch": "main", "github_releases": False, "automatic_tags": False},
            "evidence": [], "findings": [], "existing_required_checks": ["validate", "hacs", "hassfest"],
            "ci_dependency_policy": {"applicability": "real_ha", "reason": "Real fixture tests",
                "runtime_requirements": [], "minimum_ha": "2026.10.0", "adoption_review": URL,
                "cells": [{"id": "current-min", "roles": ["current", "minimum"], "python": "3.14",
                    "ha": "2026.10.0", "fixture": {"name": FIXTURE, "version": PINS[FIXTURE]},
                    "runner": "ubuntu-24.04", "requirements_paths": [REQ], "lock_path": LOCK,
                    "direct_requirements": [f"{n}=={v}" for n, v in PINS.items()],
                    "platform_prerequisites": [], "manifest_minimum_requirements": [],
                    "compatibility": [{"dependency": "habluetooth", "validated_version": "9.0.0",
                        "incompatible_range": ">=10", "reason": "Removed recover_adapter", "evidence": URL,
                        "owner": "Maintainer", "review_date": "2026-12-30", "removal_condition": "Actual smoke and full CI"}],
                    "workflow_path": WORKFLOW, "job_id": "tests",
                    "checks": dict(policy="Policy", negative="Negative", pip_check="Resolver", smoke="Smoke", functional="Functional")}]
            }}
        self.commit()
        self.policy = self.profile["ci_dependency_policy"]
        self.cell = self.policy["cells"][0]
        self.report = self.make_report()

    def git(self, *args):
        return subprocess.check_output(["git", "-C", str(self.root), *args], text=True).strip()

    def write(self, path, text):
        target = self.root / path
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(text, encoding="utf-8")

    def commit(self):
        self.git("add", ".")
        self.git("commit", "-qm", "synthetic input")
        self.profile["source_revision"] = self.git("rev-parse", "HEAD")

    def make_report(self):
        sha = self.profile["source_revision"]
        metadata = {FIXTURE: ["homeassistant==2026.10.0"], "homeassistant": []}
        graph = hashlib.sha256(json.dumps({"resolved": PINS, "metadata_requires": metadata},
                                         sort_keys=True, separators=(",", ":")).encode()).hexdigest()
        return {
            "schema_version": 1, "repository": self.profile["repository"], "source_revision": sha,
            "subject_files": {name: contract.digest(self.root / name) for name in self.git("ls-files").splitlines()},
            "cells": [{"id": "current-min", "run_id": 1, "job_id": 2, "source_revision": sha, "conclusion": "success",
                "python": "3.14.10", "runner": "ubuntu-24.04", "platform": "linux-x64", "installer": "pip 26",
                "resolved": copy.deepcopy(PINS), "metadata_requires": metadata,
                "platform_prerequisites": [], "manifest_minimum_requirements": [],
                "checks": {name: "success" for name in self.cell["checks"].values()},
                "tests": {"passed": 10, "failed": 0, "skips": []},
                "clean_install": {"command": COMMAND, "step": "Install", "conclusion": "success", "graph_sha256": graph},
                "lock_install": {"command": COMMAND, "step": "Install", "conclusion": "success", "lock_sha256": contract.digest(self.root / LOCK)},
                "review": {key: URL for key in ("resolved_diff", "runner_and_actions", "security_alerts", "dependency_review")}}],
            "jobs": [{"context": name, "run_id": 1, "job_id": i+10, "source_revision": sha, "conclusion": "success"}
                     for i, name in enumerate(("validate", "hacs", "hassfest"))],
            "migration": dict(baseline_revision="b"*40, baseline_run_id=5, baseline_conclusion="success",
                upstream_review=URL, fixture_equivalence=URL, resolved_diff=URL, rollback=URL, required_contexts_readback=URL,
                review=URL, phase="candidate"),
            "adoption_review": URL,
            "security_review": dict(readback=URL, reviewer="Maintainer", review_date="2026-12-30",
                alerts_enabled=True, security_updates_enabled=True, routine_updates_preserved=True,
                relevant_alerts_reviewed=True, mitigations_reviewed=True),
            "gate_review": dict(review=URL, reviewer="Maintainer", required_contexts_readback=URL,
                required_contexts=["validate", "hacs", "hassfest"], negative_gate_cases=["failure","cancelled","skipped","neutral","missing"],
                real_apis_no_shims=True, all_scenarios_covered=True, all_mandatory_jobs_preserved=True)}

    def profile_load(self):
        path = self.evidence / "profile.json"
        path.write_text(json.dumps(self.profile), encoding="utf-8")
        return contract.load_profile(path)

    def seal(self):
        path = self.evidence / "report.json"
        path.write_text(json.dumps(self.report), encoding="utf-8")
        self.policy["evidence"] = {"path": "report.json", "sha256": contract.digest(path)}

    def results(self, sealed=True):
        if sealed:
            self.seal()
        return {r["requirement"]: r["status"] for r in contract.check_ci_dependencies(self.profile_load(), self.root, self.evidence)}

    def test_complete_synthetic_record_can_pass_without_running_consumer(self):
        self.assertEqual(self.results(), dict.fromkeys(contract.CI_DEP_IDS, "pass"))

    def test_legacy_profile_keeps_all_new_checks_unverified(self):
        self.profile["schema_version"] = 1
        del self.profile["ci_dependency_policy"]
        self.assertEqual(self.results(False), dict.fromkeys(contract.CI_DEP_IDS, "not_verified"))

    def test_old_profile_cannot_smuggle_new_fields(self):
        self.profile["schema_version"] = 1
        with self.assertRaises(contract.InvalidInput):
            self.profile_load()

    def test_v2_requires_declaration(self):
        del self.profile["ci_dependency_policy"]
        with self.assertRaises(contract.InvalidInput):
            self.profile_load()

    def test_duplicate_cells_refused(self):
        self.policy["cells"].append(copy.deepcopy(self.cell))
        with self.assertRaises(contract.InvalidInput):
            self.profile_load()

    def test_source_only_never_certifies_runtime(self):
        result = self.results(False)
        self.assertEqual(result["CI-DEP-01"], "pass")
        for rule in contract.CI_DEP_IDS[1:]:
            self.assertEqual(result[rule], "not_verified")

    def test_integration_cannot_waive_policy(self):
        self.policy.update(applicability="not_applicable", cells=[])
        self.assertEqual(self.results(False), dict.fromkeys(contract.CI_DEP_IDS, "fail"))

    def test_missing_minimum_gap(self):
        self.cell["roles"] = ["current"]
        self.assertEqual(self.results()["CI-DEP-02"], "not_verified")

    def test_fixture_floating_source_fails(self):
        self.write(REQ, (self.root / REQ).read_text().replace(FIXTURE+"==", FIXTURE+">="))
        self.commit()
        self.assertEqual(self.results(False)["CI-DEP-02"], "fail")

    def test_manifest_fixture_leak_fails(self):
        self.write(MANIFEST, json.dumps({"domain":"example", "version":"1.0", "requirements":[FIXTURE+"==0.13.371"]}))
        self.commit()
        self.assertEqual(self.results(False)["CI-DEP-01"], "fail")

    def test_boundary_incompatible_resolved_version_fails(self):
        self.report["cells"][0]["resolved"]["habluetooth"] = "10.0.0"
        self.assertEqual(self.results()["CI-DEP-03"], "fail")

    def test_both_fixture_frameworks_fail(self):
        self.report["cells"][0]["resolved"]["pytest-homeassistant"] = "2026.10.0"
        self.assertEqual(self.results()["CI-DEP-06"], "fail")

    def test_missing_lock_never_reproducibility_pass(self):
        self.cell.pop("lock_path")
        self.assertEqual(self.results()["CI-DEP-04"], "not_verified")

    def test_resolver_failure_fails(self):
        self.report["cells"][0]["checks"]["Resolver"] = "failure"
        self.assertEqual(self.results()["CI-DEP-04"], "fail")

    def test_skipped_mandatory_jobs_fail(self):
        self.report["jobs"][0]["conclusion"] = "skipped"
        self.assertEqual(self.results()["CI-DEP-05"], "fail")

    def test_skipped_functional_case_needs_coverage(self):
        self.report["cells"][0]["tests"]["skips"] = [{"test":"test_api","reason":"not supported","covering_cell":"current-min"}]
        self.assertEqual(self.results()["CI-DEP-05"], "not_verified")

    def test_stale_evidence_not_verified(self):
        self.report["source_revision"] = "c"*40
        self.assertEqual(self.results()["CI-DEP-02"], "not_verified")

    def test_wrong_report_digest_not_verified(self):
        self.seal()
        self.policy["evidence"]["sha256"] = "a"*64
        self.assertEqual(self.results(False)["CI-DEP-02"], "not_verified")

    def test_untracked_subject_never_accepted(self):
        self.write("fake-requirements.txt", "pytest")
        self.cell["requirements_paths"].append("fake-requirements.txt")
        self.assertEqual(self.results()["CI-DEP-02"], "not_verified")

    def test_modified_tracked_files_refuse_inspection(self):
        self.write(REQ, "pytest")
        self.assertEqual(self.results(), dict.fromkeys(contract.CI_DEP_IDS, "not_verified"))

    def test_security_disabled_fails(self):
        self.report["security_review"]["security_updates_enabled"] = False
        self.assertEqual(self.results()["CI-DEP-03"], "fail")

    def test_no_post_merge_run_unverified(self):
        self.report["migration"]["phase"] = "merged"
        self.assertEqual(self.results()["CI-DEP-06"], "not_verified")

    def test_matrix_marker_partition_like_hikvision(self):
        source = f'{FIXTURE}==0.13.181; python_version < "3.14"\n{FIXTURE}==0.13.375; python_version >= "3.14"\njosepy==1.15.0; python_version < "3.14"\nhabluetooth==9.0.0; python_version >= "3.14"'
        minimum = contract.ci_requirements(source, "3.12")
        current = contract.ci_requirements(source, "3.14")
        self.assertEqual(set(minimum), {FIXTURE, "josepy"})
        self.assertEqual(set(current), {FIXTURE, "habluetooth"})
        self.assertTrue(contract.ci_exact(minimum[FIXTURE], "0.13.181"))
        self.assertTrue(contract.ci_exact(current[FIXTURE], "0.13.375"))

    def test_unrecognized_marker_is_not_evaluated_on_host(self):
        self.assertIsNone(contract.ci_requirements('pkg==1; sys_platform == "linux"', "3.14"))

    def test_tampered_subject_hash_not_verified(self):
        self.report["subject_files"][REQ] = "d"*64
        self.assertEqual(self.results()["CI-DEP-02"], "not_verified")

    def test_required_gate_cannot_drop_matrix(self):
        self.write(WORKFLOW, WORKFLOW_TEXT.replace("needs: [tests, hacs, hassfest]", "needs: [hacs, hassfest]"))
        self.commit()
        self.assertEqual(self.results(False)["CI-DEP-05"], "fail")

    def test_required_gate_cannot_be_empty(self):
        self.write(WORKFLOW, WORKFLOW_TEXT.replace("steps:\n      - name: Gate\n        run: python check_gate.py", "steps: []"))
        self.commit()
        self.assertEqual(self.results(False)["CI-DEP-05"], "fail")

    def test_missing_pip_check_declaration_is_gap_not_schema_error(self):
        del self.cell["checks"]["pip_check"]
        self.assertEqual(self.results()["CI-DEP-04"], "not_verified")

    def test_simple_hikvision_matrix_cannot_silently_drop_minimum(self):
        self.write(WORKFLOW, WORKFLOW_TEXT.replace('    steps:\n      - uses: actions/setup-python@v7',
                   '    strategy:\n      matrix:\n        python-version: ["3.12", "3.14"]\n    steps:\n      - uses: actions/setup-python@v7', 1)
                   .replace('python-version: "3.14"', 'python-version: "${{ matrix.python-version }}"'))
        self.commit()
        self.assertEqual(self.results(False)["CI-DEP-02"], "fail")

    def test_hikvision_removed_dependabot_boundary_fails(self):
        self.cell["compatibility"][0]["dependabot"] = {"ecosystem":"pip", "directory":"/"}
        self.write(".github/dependabot.yml", "version: 2\nupdates:\n  - package-ecosystem: pip\n    directory: /\n    ignore: []\n")
        self.commit()
        self.assertEqual(self.results(False)["CI-DEP-03"], "fail")

    def test_ha_metadata_graph_constraint_conflict_fails(self):
        self.report["cells"][0]["metadata_requires"]["homeassistant"] = ["habluetooth>=10"]
        self.assertEqual(self.results()["CI-DEP-04"], "fail")

    def test_unknown_report_revision_never_reused_with_other_repo(self):
        self.report["repository"] = "NikaSir/other"
        self.assertEqual(self.results()["CI-DEP-02"], "not_verified")

    def test_missing_checkout_lists_each_new_requirement(self):
        result = contract.validate_repository(self.profile_load(), self.root / "missing", {})
        self.assertEqual({r["requirement"] for r in result["requirements"]}, {"repository_available", *contract.CI_DEP_IDS})
        self.assertEqual(result["status"], "not_verified")


if __name__ == "__main__":
    unittest.main()
