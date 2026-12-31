#!/usr/bin/env python3
"""Read-only factual inventory and strict NikaS repository compliance checks.

Profile commands and application modules are never executed. A source marker is
not behavioral evidence. Unknown observations remain not_verified, never pass.
"""
from __future__ import annotations

import argparse
from datetime import datetime, timezone
import hashlib
import io
import json
import multiprocessing
from pathlib import Path, PurePosixPath
import re
import shlex
import subprocess
import sys
import tokenize
from typing import Any
from urllib.parse import urlsplit

import jsonschema
import yaml
from packaging.requirements import Requirement, InvalidRequirement
from packaging.specifiers import SpecifierSet, InvalidSpecifier
from packaging.utils import canonicalize_name
from packaging.version import Version, InvalidVersion

TOOL_ROOT = Path(__file__).resolve().parents[1]
SCHEMA_PATH = TOOL_ROOT / "schemas/nikas_repository_contract.schema.json"
TOOL_VERSION = "1.1.0"
MAX_BYTES = 16 * 1024 * 1024
MAX_GRAPH_FILES = 512
REQUIREMENTS = {
    "data_quality": {"missing_unknown_unavailable", "valid_zero_false", "stale_partial"},
    "command_safety": {"unavailable_no_write", "unknown_no_confirmation", "duplicate_submission"},
    "lifecycle": {"disconnect_reconnect", "late_response", "state_updates"},
    "repository_checks": {"existing_gates", "production_inputs"},
    "device_acceptance": {"ha_cold_load", "iphone_portrait"},
}


class InvalidInput(ValueError):
    """A malformed profile, untrusted path, or unreadable required input."""


def local_path(root: Path, relative: str) -> Path:
    if (not isinstance(relative, str) or not relative or "\\" in relative
            or any(c in relative for c in "\x00\r\n")
            or PurePosixPath(relative).is_absolute()
            or ".." in PurePosixPath(relative).parts):
        raise InvalidInput(f"Unsafe repository path: {relative!r}")
    resolved = (root / relative).resolve()
    if not resolved.is_relative_to(root.resolve()):
        raise InvalidInput(f"Path escapes repository: {relative!r}")
    return resolved


def read_text(root: Path, relative: str) -> str:
    path = local_path(root, relative)
    if path.stat().st_size > MAX_BYTES:
        raise InvalidInput(f"Input too large: {relative}")
    return path.read_text(encoding="utf-8")


def digest(path: Path) -> str:
    if path.stat().st_size > MAX_BYTES:
        raise InvalidInput(f"Input too large: {path.name}")
    return hashlib.sha256(path.read_bytes()).hexdigest()


def load_standard_baseline() -> dict[str, Any]:
    """Read the reviewed authority checkout, never the inspected consumer.

    The inspector, declaration and normative documents travel together at a
    pinned Git revision. A new document/hash pair is a reviewed baseline update;
    stale or malformed pairs must not certify a consumer or toolkit/schema run.
    """
    declaration_path = ".nikas-ui-standard.json"
    try:
        declaration = json.loads(read_text(TOOL_ROOT, declaration_path))
        if not isinstance(declaration, dict) or declaration.get("role") != "registry":
            raise InvalidInput("Canonical declaration must have role registry")
        if ("standard_version" in declaration
                and declaration["standard_version"] != declaration.get("version")):
            raise InvalidInput("Conflicting canonical UI versions")
        baseline: dict[str, Any] = {
            "contract_version": 1,
            "canonical_repository": "NikaSir/ha-contract-generated-ui",
            "canonical_revision": git_value(TOOL_ROOT, "rev-parse", "HEAD"),
            "declaration_sha256": digest(local_path(TOOL_ROOT, declaration_path)),
        }
        for version_key, path_key, hash_key, prefix, title in (
            ("version", "standard_path", "standard_sha256", "ui",
             "# NikaS Specialized Panel UI Standard v"),
            ("navigation_contract_version", "navigation_contract_path", "navigation_contract_sha256", "navigation",
             "# NikaS Panel Navigation and Return Contract v"),
        ):
            version = declaration.get(version_key)
            if not isinstance(version, str) or not re.fullmatch(r"[0-9]+(?:\.[0-9]+)+", version):
                raise InvalidInput(f"Invalid canonical {version_key}")
            path = local_path(TOOL_ROOT, declaration.get(path_key))
            declared_hash = declaration.get(hash_key)
            if not isinstance(declared_hash, str) or not re.fullmatch(r"[0-9a-f]{64}", declared_hash):
                raise InvalidInput(f"Invalid canonical {hash_key}")
            actual_hash = digest(path)
            if actual_hash != declared_hash:
                raise InvalidInput(f"Canonical document hash mismatch: {path_key}")
            document = read_text(TOOL_ROOT, declaration[path_key])
            if not document.splitlines() or document.splitlines()[0] != title + version:
                raise InvalidInput(f"Canonical document version mismatch: {path_key}")
            baseline[prefix + "_version"] = version
            baseline[prefix + "_sha256"] = actual_hash
        return baseline
    except (OSError, UnicodeError, json.JSONDecodeError) as exc:
        raise InvalidInput(f"Cannot read canonical standard baseline: {exc}") from exc


def load_profile(path: Path) -> dict[str, Any]:
    try:
        profile = json.loads(path.read_text(encoding="utf-8"))
        schema = json.loads(SCHEMA_PATH.read_text(encoding="utf-8"))
        jsonschema.Draft202012Validator(schema).validate(profile)
        for field in ("artifacts", "findings"):
            ids = [item["id"] for item in profile[field]]
            if len(ids) != len(set(ids)):
                raise InvalidInput(f"Duplicate {field} IDs")
        evidence_ids = [item["requirement"] for item in profile["evidence"]]
        if len(evidence_ids) != len(set(evidence_ids)):
            raise InvalidInput("Duplicate requirement evidence")
        for artifact in profile["artifacts"]:
            for binding in artifact["bindings"]:
                compiled = re.compile(binding["pattern"])
                if compiled.groups != 1 or compiled.groupindex != {"value": 1}:
                    raise InvalidInput("Binding pattern must contain exactly one named group: value")
        if "ci_dependency_policy" in profile:
            ci_profile_semantics(profile["ci_dependency_policy"])
        return profile
    except (OSError, json.JSONDecodeError, jsonschema.ValidationError, re.error) as exc:
        raise InvalidInput(f"{path}: {exc}") from exc


def _regex_worker(connection: Any, pattern: str, source: str) -> None:
    try:
        values = []
        for match in re.finditer(pattern, source, re.MULTILINE):
            values.append(match.group("value"))
            if len(values) > 8:
                break
        connection.send(values)
    except Exception as exc:  # Child failure is an unverified binding, never PASS.
        connection.send({"error": type(exc).__name__})
    finally:
        connection.close()


def bounded_matches(pattern: str, source: str) -> list[str] | None:
    """Untrusted regexes have bounded input, output, and wall-clock execution."""
    method = "fork" if "fork" in multiprocessing.get_all_start_methods() else "spawn"
    context = multiprocessing.get_context(method)
    parent, child = context.Pipe(duplex=False)
    process = context.Process(target=_regex_worker, args=(child, pattern, source))
    process.start()
    child.close()
    try:
        if not parent.poll(0.5 if method == "fork" else 3):
            return None
        result = parent.recv()
        return result if isinstance(result, list) else None
    except EOFError:
        return None
    finally:
        if process.is_alive():
            process.terminate()
        process.join(timeout=1)
        parent.close()


def js_tokens(source: str) -> tuple[list[tuple[str, str]], list[str]]:
    """Small conservative lexer; unresolved template imports stay explicit.

    This is deliberately not a JavaScript evaluator. Regex literals and comments
    are skipped so documentation examples do not masquerade as executed imports.
    """
    tokens: list[tuple[str, str]] = []
    unresolved: list[str] = []
    index = 0
    while index < len(source):
        char = source[index]
        if char.isspace():
            index += 1
            continue
        if source.startswith("//", index):
            end = source.find("\n", index)
            index = len(source) if end < 0 else end
            continue
        if source.startswith("/*", index):
            end = source.find("*/", index + 2)
            if end < 0:
                unresolved.append("unterminated comment")
                break
            index = end + 2
            continue
        if char in "\"'`":
            quote, start = char, index
            index += 1
            escaped = False
            while index < len(source):
                if source[index] == "\\":
                    escaped = True
                    index += 2
                elif source[index] == quote:
                    break
                else:
                    index += 1
            value = source[start + 1:index]
            if index >= len(source):
                unresolved.append("unterminated string/template")
            if quote == "`" and "${" in value and re.search(r"\bimport\s*\(", value):
                unresolved.append("import inside template interpolation")
            kind = "template" if quote == "`" else "string"
            if escaped:
                kind = "escaped_string"
            tokens.append((kind, value))
            index += 1
            continue
        # Regex literals can contain text such as import('example').
        previous = tokens[-1][1] if tokens else "="
        if char == "/" and previous in {"=", "(", ":", ",", "[", "!", "return", "=>", "|", "&", "?", ";", "{"}:
            index += 1
            in_class = False
            while index < len(source):
                if source[index] == "\\":
                    index += 2
                    continue
                if source[index] == "[":
                    in_class = True
                elif source[index] == "]":
                    in_class = False
                elif source[index] == "/" and not in_class:
                    index += 1
                    break
                index += 1
            while index < len(source) and source[index].isalpha():
                index += 1
            tokens.append(("regex", ""))
            continue
        if char.isalpha() or char in "_$":
            end = index + 1
            while end < len(source) and (source[end].isalnum() or source[end] in "_$"):
                end += 1
            tokens.append(("name", source[index:end]))
            index = end
            continue
        if source.startswith("=>", index):
            tokens.append(("punctuation", "=>"))
            index += 2
        else:
            tokens.append(("punctuation", char))
            index += 1
    return tokens, unresolved


def imports_from(source: str) -> tuple[list[dict[str, Any]], list[str]]:
    tokens, unresolved = js_tokens(source)
    imports = []
    for index, (kind, token) in enumerate(tokens):
        if kind != "name" or token not in {"import", "export"}:
            continue
        if index and tokens[index - 1][1] in {".", "?."}:
            continue
        following = tokens[index + 1:]
        if not following or following[0][1] == ".":
            continue
        dynamic = token == "import" and following[0][1] == "("
        if dynamic:
            value = following[1] if len(following) > 1 else ("", "")
            closing = following[2][1] if len(following) > 2 else ""
            if value[0] in {"string", "template"} and "${" not in value[1] and closing == ")":
                imports.append({"specifier": value[1], "dynamic": True})
            else:
                unresolved.append("computed dynamic import")
            continue
        if token == "import" and following[0][0] == "string":
            imports.append({"specifier": following[0][1], "dynamic": False})
            continue
        if token == "import" and following[0][0] == "escaped_string":
            unresolved.append("escaped static import specifier")
            continue
        for offset, (next_kind, next_value) in enumerate(following[:128]):
            if next_value == ";":
                break
            if next_kind == "name" and next_value == "from":
                value = following[offset + 1] if len(following) > offset + 1 else ("", "")
                if value[0] == "string":
                    imports.append({"specifier": value[1], "dynamic": False})
                else:
                    unresolved.append("unresolved import/export source")
                break
    return imports, unresolved


def import_graph(root: Path, entry: str) -> dict[str, Any]:
    queue = [entry]
    files: dict[str, str] = {}
    edges, unresolved, missing = [], [], []
    while queue:
        relative = queue.pop()
        if relative in files:
            continue
        if len(files) >= MAX_GRAPH_FILES:
            unresolved.append("runtime graph exceeds limit")
            break
        path = local_path(root, relative)
        if not path.is_file():
            missing.append(relative)
            continue
        source = read_text(root, relative)
        files[relative] = digest(path)
        imports, unknowns = imports_from(source)
        unresolved.extend(f"{relative}: {item}" for item in unknowns)
        for imported in imports:
            specifier = imported["specifier"]
            edge = {"from": relative, **imported}
            if specifier.startswith("."):
                target = (path.parent / specifier.split("?", 1)[0].split("#", 1)[0]).resolve()
                if not target.is_relative_to(root.resolve()):
                    raise InvalidInput(f"Runtime import escapes repository: {specifier}")
                edge["to"] = target.relative_to(root.resolve()).as_posix()
                queue.append(edge["to"])
            else:
                edge["external"] = True
            edges.append(edge)
    return {"files": files, "edges": edges, "unresolved": unresolved, "missing": sorted(set(missing))}


def uncomment(source: str, suffix: str) -> str:
    if suffix == ".py":
        try:
            tokens = tokenize.generate_tokens(io.StringIO(source).readline)
            return tokenize.untokenize(t for t in tokens if t.type != tokenize.COMMENT)
        except (tokenize.TokenError, IndentationError):
            return ""
    # Bindings are anchored declarations; erase actual comments while preserving
    # quoted strings (including https://) and source coordinates.
    result, index = [], 0
    quote = None
    while index < len(source):
        char = source[index]
        if quote:
            result.append(char)
            if char == "\\" and index + 1 < len(source):
                index += 1
                result.append(source[index])
            elif char == quote:
                quote = None
        elif char in "\"'`":
            quote = char
            result.append(char)
        elif source.startswith("//", index) or (char == "#" and suffix in {".sh", ".yaml", ".yml"}):
            end = source.find("\n", index)
            if end < 0:
                break
            result.append("\n")
            index = end
        elif source.startswith("/*", index):
            end = source.find("*/", index + 2)
            if end < 0:
                break
            result.append(" " + "\n" * source[index:end + 2].count("\n"))
            index = end + 1
        else:
            result.append(char)
        index += 1
    return "".join(result)


def _result(requirement: str, status: str, detail: str, **facts: Any) -> dict[str, Any]:
    return {"requirement": requirement, "status": status, "detail": detail, **facts}


def git_value(root: Path, *args: str) -> str | None:
    try:
        result = subprocess.run(["git", "-C", str(root), *args], capture_output=True,
                                text=True, timeout=5, check=False)
        return result.stdout.strip() if result.returncode == 0 else None
    except (OSError, subprocess.TimeoutExpired):
        return None


def check_identity(profile: dict[str, Any], root: Path) -> list[dict[str, Any]]:
    results = []
    actual_revision = git_value(root, "rev-parse", "HEAD")
    if actual_revision is None:
        results.append(_result("source_identity", "not_verified", "Git source revision is unavailable"))
    else:
        dirty = git_value(root, "status", "--porcelain", "--untracked-files=no")
        status = "pass" if actual_revision == profile["source_revision"] and dirty == "" else "not_verified"
        results.append(_result("source_identity", status, "Observed revision compared with pinned inventory",
                               observed=actual_revision, declared=profile["source_revision"], tracked_worktree_modified=bool(dirty)))
    remote = git_value(root, "config", "--get", "remote.origin.url")
    if remote:
        if remote.startswith("git@github.com:"):
            remote_identity = remote[len("git@github.com:"):]
            recognized = True
        else:
            parsed = urlsplit(remote)
            recognized = parsed.hostname == "github.com" and parsed.scheme in {"https", "ssh"}
            remote_identity = parsed.path.lstrip("/")
        normalized = re.sub(r"\.git$", "", remote_identity.rstrip("/"))
        matched = recognized and normalized == profile["repository"]
        status = "pass" if matched else "fail" if recognized else "not_verified"
        results.append(_result("repository_identity", status,
                               "Origin repository matches declared identity" if matched else "Origin identity differs or its host is unsupported"))
    else:
        results.append(_result("repository_identity", "not_verified", "Origin repository is unavailable"))
    if profile["kind"] != "ha_integration":
        manifests = list((root / "custom_components").glob("*/manifest.json"))
        results.append(_result("manifest_identity", "fail" if manifests else "not_applicable",
                               "HA manifests exist despite non-integration kind" if manifests else "No HA integration declared or observed"))
        return results
    try:
        manifest = json.loads(read_text(root, profile["manifest_path"]))
    except (OSError, json.JSONDecodeError) as exc:
        results.append(_result("manifest_identity", "fail", f"Manifest cannot be read: {type(exc).__name__}"))
        return results
    if not isinstance(manifest, dict):
        results.append(_result("manifest_identity", "fail", "Manifest must be a JSON object"))
        return results
    expected_path = f"custom_components/{profile['domain']}/manifest.json"
    valid = (manifest.get("domain") == profile["domain"] and profile["manifest_path"] == expected_path
             and isinstance(manifest.get("version"), str) and bool(manifest["version"]))
    results.append(_result("manifest_identity", "pass" if valid else "fail", "Manifest domain/path/version checked",
                           observed_domain=manifest.get("domain"), integration_version=manifest.get("version")))
    return results


def check_artifact(artifact: dict[str, Any], root: Path) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    graph = import_graph(root, artifact["path"])
    prefix = artifact["id"]
    results = []
    if graph["missing"]:
        results.append(_result("artifact_integrity", "fail", "Missing shipped runtime files", artifact=prefix, paths=graph["missing"]))
    elif not graph["files"]:
        results.append(_result("artifact_integrity", "not_verified", "No runtime inspected", artifact=prefix))
    else:
        results.append(_result("artifact_integrity", "pass", "Declared runtime files exist", artifact=prefix))
    # Absence from a partial lexer cannot prove absence of indirect loaders,
    # eval, constructed scripts, or other executable dependency mechanisms.
    autonomous = "fail" if graph["edges"] else "not_verified"
    results.append(_result("artifact_autonomy", autonomous, "Recognized runtime imports inspected; full autonomy needs build/runtime evidence",
                           artifact=prefix, imports=graph["edges"], unresolved=graph["unresolved"]))
    results.append(_result("artifact_syntax", "not_verified", "Runtime graph inventoried but not checked by the JavaScript engine", artifact=prefix))
    results.append(_result("reproducible_build", "not_verified", "No deterministic build execution evidence; profile commands are never executed", artifact=prefix))
    roles: dict[str, list[str]] = {}
    for binding in artifact["bindings"]:
        role = binding["role"]
        roles.setdefault(role, []).append(binding["path"])
        try:
            source = uncomment(read_text(root, binding["path"]), Path(binding["path"]).suffix)
            values = bounded_matches(binding["pattern"], source)
        except OSError:
            values = None
        expected = binding["expected"]
        if values is None or len(values) != 1:
            results.append(_result("artifact_bindings", "not_verified", "Binding unresolved or ambiguous",
                                   artifact=prefix, role=role, path=binding["path"], observed=values))
            continue
        actual = values[0]
        valid = actual == expected
        if role == "entrypoint":
            if binding.get("path_mode", "relative") == "basename":
                valid = valid and PurePosixPath(actual).name == PurePosixPath(artifact["path"]).name
            else:
                valid = valid and actual == artifact["path"]
        elif role == "ui_version":
            valid = valid and actual == artifact["ui_version"]
        results.append(_result("artifact_bindings", "pass" if valid else "fail", "Static binding compared to declared artifact",
                               artifact=prefix, role=role, path=binding["path"], observed=actual, expected=expected))
        if role == "ui_version" and binding["path"] not in graph["files"]:
            results.append(_result("version_coherence", "not_verified", "UI version source is outside inspected runtime graph",
                                   artifact=prefix, path=binding["path"]))
    required_roles = {"entrypoint", "ui_version", "cache_key"}
    missing_roles = sorted(required_roles.difference(roles))
    if missing_roles:
        results.append(_result("version_coherence", "not_verified", "Required version/registration bindings missing",
                               artifact=prefix, missing=missing_roles))
    evidence = artifact["registration_evidence_paths"]
    absent = [p for p in evidence if not local_path(root, p).is_file()]
    # Listed registration files are review inputs, not proof of a reachable call.
    # A supplied registration binding must additionally resolve its actual value.
    if not evidence or absent or "registration" not in roles:
        results.append(_result("registration_reachability", "not_verified", "Active setup-to-registration chain needs verification",
                               artifact=prefix, evidence_paths=evidence, missing=absent))
    else:
        results.append(_result("registration_reachability", "not_verified", "Static markers do not establish execution reachability",
                               artifact=prefix, evidence_paths=evidence))
    if artifact["binding_limitations"]:
        results.append(_result("version_coherence", "not_verified", "Declared static-resolution limitations remain",
                               artifact=prefix, limitations=artifact["binding_limitations"]))
    # A comparison to the preceding published artifact is needed to prove that
    # changed runtime content has received a new UI version and cache key.
    results.append(_result("version_change_policy", "not_verified", "Previous-publication version/cache comparison has no execution evidence", artifact=prefix))
    return results, graph


def check_standards(profile: dict[str, Any], root: Path,
                    baseline: dict[str, Any] | None = None) -> list[dict[str, Any]]:
    if baseline is None:
        baseline = load_standard_baseline()
    standard = profile["standards"]
    if not standard["applicable"]:
        if profile["artifacts"]:
            return [_result("ui_standard", "fail", "Frontend artifacts cannot disable applicable UI requirements")]
        evidence = standard["evidence_paths"]
        for path in evidence:
            local_path(root, path)
        return [_result("ui_standard", "not_verified", "Declared UI exclusion requires actual setup/capability verification",
                        declared_reason=standard["reason"], evidence_paths=evidence)]
    declaration_path = standard.get("declaration_path")
    if not declaration_path:
        return [_result("ui_standard", "not_verified", "No UI standard declaration")]
    try:
        declaration = json.loads(read_text(root, declaration_path))
    except (OSError, json.JSONDecodeError):
        return [_result("ui_standard", "fail", "UI declaration missing or malformed")]
    if not isinstance(declaration, dict):
        return [_result("ui_standard", "fail", "UI declaration must be a JSON object")]
    results = []
    for field, target in (("version", baseline["ui_version"]),
                          ("navigation_contract_version", baseline["navigation_version"])):
        observed = declaration.get(field, declaration.get("standard_version") if field == "version" else None)
        conflict = field == "version" and "version" in declaration and "standard_version" in declaration and declaration["version"] != declaration["standard_version"]
        status = "fail" if conflict else "not_verified" if observed is None else "pass" if observed == target else "fail"
        results.append(_result("ui_standard", status, "Normative version compared with canonical target",
                               field=field, observed=observed, required=target))
    for path_key, hash_key, target in (("standard_path", "standard_sha256", baseline["ui_sha256"]),
                                      ("navigation_contract_path", "navigation_contract_sha256", baseline["navigation_sha256"])):
        declared_path = declaration.get(path_key)
        if not isinstance(declared_path, str):
            results.append(_result("ui_standard", "not_verified", f"Missing {path_key}"))
            continue
        try:
            actual_hash = digest(local_path(root, declared_path))
        except OSError:
            actual_hash = None
        declared_hash = declaration.get(hash_key)
        status = "not_verified" if actual_hash is None or declared_hash is None else "pass" if actual_hash == target and declared_hash == target else "fail"
        results.append(_result("ui_standard", status, "Actual document and declared hash compared with canonical target",
                               path=declared_path, observed_hash=actual_hash, declared_hash=declaration.get(hash_key), required_hash=target))
    results.append(_result("ui_behavior", "not_verified" if profile["artifacts"] else "not_applicable",
                           "Document parity does not prove shell behavior" if profile["artifacts"] else "No active frontend declared"))
    return results


def forbidden_shell_commands(script: str) -> list[str]:
    """Inspect shell command positions; comments and echo examples are ignored."""
    findings = []
    for line in script.replace("\\\n", "").splitlines():
        try:
            lexer = shlex.shlex(line, posix=True, punctuation_chars=";&|()")
            lexer.whitespace_split = True
            lexer.commenters = "#"
            tokens = list(lexer)
        except ValueError:
            continue
        commands, command = [], []
        for token in tokens:
            if token and all(c in ";&|()" for c in token):
                if command:
                    commands.append(command)
                    command = []
            else:
                command.append(token)
        if command:
            commands.append(command)
        for parts in commands:
            while parts and (parts[0] in {"if", "then", "do", "!", "env", "command"} or re.match(r"^[A-Za-z_][A-Za-z0-9_]*=", parts[0])):
                parts = parts[1:]
            if len(parts) >= 3 and parts[:3] == ["gh", "release", "create"]:
                findings.append("gh release create")
            if len(parts) >= 2 and parts[:2] == ["gh", "api"] and any("/releases" in p for p in parts):
                if "POST" in parts or "-f" in parts or "-F" in parts:
                    findings.append("gh api release mutation")
            if len(parts) > 2 and parts[:2] == ["git", "tag"] and not any(p in {"-l", "--list", "-v", "--verify"} for p in parts):
                findings.append("git tag mutation")
    return findings


def check_publication(profile: dict[str, Any], root: Path) -> list[dict[str, Any]]:
    policy = profile["publication"]
    supported_policies = (
        {"default_branch": "main", "github_releases": False, "automatic_tags": False},
        {"default_branch": "main", "github_releases": True, "automatic_tags": False},
        {"default_branch": "main", "github_releases": True, "automatic_tags": True},
    )
    valid = policy in supported_policies
    results = [_result(
        "publication_policy",
        "pass" if valid else "fail",
        "Declared publication policy compared with main-only, manually published release and automated HACS release models",
    )]
    paths = sorted(set((root / ".github/workflows").glob("*.yml")) | set((root / ".github/workflows").glob("*.yaml")))
    findings, parse_errors, jobs = [], [], []
    for path in paths:
        relative = path.relative_to(root).as_posix()
        try:
            workflow = yaml.safe_load(read_text(root, relative))
            if not isinstance(workflow, dict) or not isinstance(workflow.get("jobs"), dict):
                raise ValueError("workflow jobs are missing")
        except (yaml.YAMLError, ValueError, OSError):
            parse_errors.append(relative)
            continue
        for job_id, job in workflow["jobs"].items():
            if not isinstance(job, dict):
                parse_errors.append(relative)
                continue
            jobs.append({"workflow": relative, "job": job_id, "name": job.get("name", job_id)})
            steps = job.get("steps", [])
            if not isinstance(steps, list):
                parse_errors.append(relative)
                continue
            for step in steps:
                if not isinstance(step, dict):
                    continue
                uses = str(step.get("uses", "")).lower()
                if any(uses.startswith(action + "@") for action in ("softprops/action-gh-release", "ncipollo/release-action", "actions/create-release")):
                    findings.append({"path": relative, "command": uses})
                run = step.get("run")
                if isinstance(run, str):
                    findings.extend({"path": relative, "command": item} for item in forbidden_shell_commands(run))
    release_mutation_forbidden = bool(findings) and not (
        policy.get("github_releases") and policy.get("automatic_tags")
    )
    status = "fail" if parse_errors or release_mutation_forbidden else "not_verified"
    results.append(_result("publication_workflows", status, "Recognized release/tag commands compared with declared policy; version, target, idempotence and indirect scripts/actions need further evidence",
                           findings=findings, invalid_workflows=parse_errors))
    names = [item["name"] for item in jobs if isinstance(item["name"], str)]
    duplicates = sorted({name for name in names if names.count(name) > 1})
    results.append(_result("ci_job_identity", "fail" if duplicates else "pass" if jobs else "not_verified",
                           "Job names must be unique across workflows", duplicates=duplicates, jobs=jobs))
    # Profile baseline is preserved as an observation; it cannot stand in for a
    # dated GitHub ruleset/API response. No remote settings are changed here.
    results.append(_result("required_ci", "not_verified", "Effective GitHub branch protection and required contexts need live evidence",
                           observed_required_checks=profile.get("existing_required_checks", [])))
    return results


def check_evidence(profile: dict[str, Any], root: Path, hashes: dict[str, str]) -> list[dict[str, Any]]:
    records = {item["requirement"]: item for item in profile["evidence"]}
    results = []
    for requirement, scenarios in REQUIREMENTS.items():
        record = records.get(requirement)
        if record is None or record["status"] != "recorded" or not record.get("report_path"):
            results.append(_result(requirement, "not_verified", record["note"] if record else "No executable result evidence",
                                   evidence_paths=record["paths"] if record else []))
            continue
        try:
            report = json.loads(read_text(root, record["report_path"]))
        except (OSError, json.JSONDecodeError):
            results.append(_result(requirement, "not_verified", "Machine evidence report unavailable or not JSON"))
            continue
        if not isinstance(report, dict):
            results.append(_result(requirement, "not_verified", "Machine evidence must be an object"))
            continue
        evidence_hashes = report.get("subject_files", {})
        subject_valid = isinstance(evidence_hashes, dict) and bool(evidence_hashes) and bool(hashes)
        for relative, expected in evidence_hashes.items() if isinstance(evidence_hashes, dict) else []:
            try:
                subject_valid = subject_valid and digest(local_path(root, relative)) == expected
            except OSError:
                subject_valid = False
        report_scenarios = report.get("scenarios", [])
        scenarios_valid = (isinstance(report_scenarios, list) and all(isinstance(item, str) for item in report_scenarios)
                           and scenarios.issubset(set(report_scenarios)))
        expected_runners = {"device_acceptance"} if requirement == "device_acceptance" else {"behavior_test", "browser_test"}
        provenance_valid = (isinstance(report.get("runner_id"), str) and bool(report["runner_id"].strip())
                            and isinstance(report.get("environment"), dict) and bool(report["environment"]))
        revision = git_value(root, "rev-parse", "HEAD")
        revision_valid = isinstance(revision, str) and re.fullmatch(r"[0-9a-f]{40}", revision) is not None
        scope_valid = (report.get("schema_version") == 1 and report.get("repository") == profile["repository"]
                       and report.get("requirement") == requirement
                       and revision_valid and report.get("source_revision") == revision
                       and isinstance(evidence_hashes, dict)
                       and all(evidence_hashes.get(path) == value for path, value in hashes.items())
                       and scenarios_valid
                       and report.get("runner_kind") in expected_runners and provenance_valid)
        if not subject_valid or not scope_valid:
            results.append(_result(requirement, "not_verified", "Evidence scope, subjects, scenarios, or source revision do not match"))
        else:
            result = report.get("result")
            status = "pass" if result == "pass" else "fail" if result == "fail" else "not_verified"
            results.append(_result(requirement, status, "Recorded machine evidence checked against source and scenario scope; not re-executed",
                                   evidence_path=record["report_path"]))
    return results


CI_DEP_IDS = tuple(f"CI-DEP-{number:02d}" for number in range(1, 8))
FIXTURES = {"pytest-homeassistant-custom-component", "pytest-homeassistant"}
CI_FAILURES = {"failure", "cancelled", "skipped", "neutral", "timed_out", "action_required"}


def ci_profile_semantics(policy: dict[str, Any]) -> None:
    """Reject ambiguous declarations, not incomplete evidence."""
    ids = [cell["id"] for cell in policy["cells"]]
    if len(ids) != len(set(ids)):
        raise InvalidInput("Duplicate CI dependency matrix cell IDs")
    if policy["applicability"] != "real_ha" and ids:
        raise InvalidInput("Only real HA applicability may declare HA matrix cells")
    try:
        for entry in policy["runtime_requirements"]:
            Requirement(entry)
        if policy["minimum_ha"] is not None:
            Version(policy["minimum_ha"])
        for cell in policy["cells"]:
            Version(cell["ha"])
            Version(cell["fixture"]["version"])
            if len({canonicalize_name(Requirement(entry).name) for entry in cell["direct_requirements"]}) != len(cell["direct_requirements"]):
                raise InvalidInput("Duplicate direct dependency in a CI cell")
            for entry in cell["direct_requirements"] + cell["manifest_minimum_requirements"]:
                req = Requirement(entry)
                if req.marker or req.url:
                    raise InvalidInput("Cell requirements must be resolved marker-free PEP 508 entries")
            names = [entry["dependency"] for entry in cell["compatibility"]]
            if len(names) != len(set(names)):
                raise InvalidInput("Duplicate compatibility dependency in a CI cell")
            for entry in cell["compatibility"]:
                Version(entry["validated_version"])
                if not str(SpecifierSet(entry["incompatible_range"])):
                    raise InvalidInput("Compatibility boundary must be nonempty")
                datetime.strptime(entry["review_date"], "%Y-%m-%d")
    except (ValueError, InvalidRequirement, InvalidSpecifier, InvalidVersion) as exc:
        raise InvalidInput(f"Invalid CI dependency declaration: {exc}") from exc


def ci_requirements(source: str, python: str) -> dict[str, Requirement] | None:
    """Recognize plain PEP 508 requirement files only; never resolve or install.

    Includes, editable installs, URLs, extras and non-python_version markers
    require a future adapter or a separate reviewed source observation.
    """
    parsed = {}
    try:
        for line in source.splitlines():
            line = re.split(r"\s+#", line, maxsplit=1)[0].strip()
            if not line or line.startswith("#"):
                continue
            req = Requirement(line)
            if req.url or req.extras:
                return None
            if req.marker:
                # Small supported grammar; do not evaluate the inspector host's
                # platform, Python patch, or extra markers in another cell.
                if not re.fullmatch(r'python_version\s*(?:===|==|!=|<=|>=|<|>)\s*["\']3\.\d+["\']', str(req.marker)):
                    return None
                if not req.marker.evaluate({"python_version": python}):
                    continue
            name = canonicalize_name(req.name)
            if name in parsed:
                return None
            parsed[name] = req
    except InvalidRequirement:
        return None
    return parsed


def ci_req_key(req: Requirement) -> tuple:
    return canonicalize_name(req.name), str(req.specifier), tuple(sorted(req.extras))


def ci_exact(req: Requirement | None, version: str) -> bool:
    return req is not None and str(req.specifier) == f"=={version}"


def ci_read_json(root: Path, relative: str) -> dict[str, Any]:
    value = json.loads(read_text(root, relative))
    if not isinstance(value, dict):
        raise ValueError("JSON object required")
    return value


def ci_report(profile: dict[str, Any], root: Path, evidence_root: Path | None,
              subjects: set[str]) -> tuple[dict[str, Any] | None, str]:
    """Read an explicitly retained, digest-pinned report outside consumer code.

    This authenticates neither GitHub nor the report producer. The reviewed
    canonical profile and evidence acquisition are the external trust boundary.
    """
    reference = profile["ci_dependency_policy"].get("evidence")
    if reference is None or evidence_root is None:
        return None, "No retained evidence report supplied"
    try:
        path = local_path(evidence_root, reference["path"])
        if digest(path) != reference["sha256"]:
            return None, "Retained evidence digest mismatch"
        report = ci_read_json(evidence_root, reference["path"])
        schema = json.loads(SCHEMA_PATH.read_text(encoding="utf-8"))
        jsonschema.Draft202012Validator({"$ref": "#/$defs/ciReport", "$defs": schema["$defs"]},
                                        format_checker=jsonschema.Draft202012Validator.FORMAT_CHECKER).validate(report)
        if (report["repository"] != profile["repository"]
                or report["source_revision"] != profile["source_revision"]):
            return None, "Retained evidence repository or revision mismatch"
        if not subjects.issubset(report["subject_files"]):
            return None, "Retained evidence does not cover all declared source inputs"
        for relative, expected in report["subject_files"].items():
            if (git_value(root, "ls-files", "--error-unmatch", "--", relative) is None
                    or digest(local_path(root, relative)) != expected):
                return None, "Retained evidence subject is untracked or differs"
        for key, field in (("cells", "id"), ("jobs", "context")):
            values = [entry[field] for entry in report[key]]
            if len(values) != len(set(values)):
                return None, "Ambiguous duplicate observation"
        for entry in report["cells"]:
            for version in entry.get("resolved", {}).values():
                Version(version)
        for entry in report["cells"] + report["jobs"]:
            if entry["source_revision"] != profile["source_revision"]:
                return None, "Observed job revision mismatch"
        return report, "Digest-pinned recorded observations (not executed or live-authenticated)"
    except (OSError, UnicodeError, ValueError, jsonschema.ValidationError):
        return None, "Retained evidence unavailable, unsafe or malformed"


def ci_lock_versions(source: str) -> dict[str, str] | None:
    """Recognize an exact SHA-256 hashed pip lock, not a freeze or partial pin."""
    result = {}
    for line in source.replace("\\\n", " ").splitlines():
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        match = re.fullmatch(r"([A-Za-z0-9_.-]+)==([^\s]+)(?:\s+--hash=sha256:[0-9a-f]{64})+", line)
        if not match:
            return None
        name, version = canonicalize_name(match[1]), match[2]
        if name in result or "*" in version:
            return None
        result[name] = version
    return result or None


def check_ci_dependencies(profile: dict[str, Any], root: Path,
                          evidence_root: Path | None = None) -> list[dict[str, Any]]:
    """Offline evidence checks for Repository Contract 1.1 §9.1."""
    policy = profile.get("ci_dependency_policy")
    def common(status: str, detail: str):
        return [_result(rule, status, detail) for rule in CI_DEP_IDS]
    if policy is None:
        return common("not_verified", "Legacy profile has no CI dependency declaration")
    if (git_value(root, "rev-parse", "HEAD") != profile["source_revision"]
            or git_value(root, "status", "--porcelain", "--untracked-files=no") != ""):
        return common("not_verified", "Dependency inspection requires the clean pinned source revision")
    origin = next((r for r in check_identity(profile, root) if r["requirement"] == "repository_identity"), {})
    if origin.get("status") != "pass":
        return common("not_verified", "Dependency inspection repository identity is not verified")
    manifests = list(root.glob("custom_components/*/manifest.json"))
    if policy["applicability"] == "not_applicable":
        if profile["kind"] == "ha_integration" or manifests:
            return common("fail", "An observed HA integration cannot waive dependency policy")
        return common("not_applicable", policy["reason"])
    if policy["applicability"] != "real_ha" or not policy["cells"]:
        return common("not_verified", "Real HA functional test coverage absent or not established: " + policy["reason"])
    notes = {rule: [] for rule in CI_DEP_IDS}
    def add(number, status, detail):
        notes[CI_DEP_IDS[number-1]].append((status, detail))
    def unknown(number, detail): add(number, "not_verified", detail)
    def fail(number, detail): add(number, "fail", detail)
    def observe(number, conclusion, detail):
        if conclusion in CI_FAILURES:
            fail(number, detail + ": " + conclusion)
        elif conclusion != "success":
            unknown(number, detail + ": no successful observation")
    subjects = {cell["workflow_path"] for cell in policy["cells"]}
    subjects.update(path for cell in policy["cells"] for path in cell["requirements_paths"])
    subjects.update(cell["lock_path"] for cell in policy["cells"] if "lock_path" in cell)
    workflow_paths = sorted(set((root / ".github/workflows").glob("*.yml")) | set((root / ".github/workflows").glob("*.yaml")))
    subjects.update(path.relative_to(root).as_posix() for path in workflow_paths)
    for path in (profile.get("manifest_path"), "hacs.json", ".github/dependabot.yml", ".github/dependabot.yaml"):
        if path and local_path(root, path).is_file():
            subjects.add(path)
    try:
        runtime = ci_read_json(root, profile["manifest_path"]).get("requirements", []) if profile.get("manifest_path") else []
        if not isinstance(runtime, list) or not all(isinstance(item, str) for item in runtime):
            raise ValueError("Invalid manifest runtime requirements")
        if sorted(runtime) != sorted(policy["runtime_requirements"]):
            fail(1, "Runtime manifest requirements differ from declaration")
        runtime_names = {canonicalize_name(Requirement(req).name) for req in runtime}
        if FIXTURES & runtime_names:
            fail(1, "HA pytest fixture is an integration runtime requirement")
    except (OSError, ValueError, InvalidRequirement):
        runtime, runtime_names = [], set()
        unknown(1, "Manifest requirements unreadable or unsupported")
    try:
        actual_minimum = ci_read_json(root, "hacs.json").get("homeassistant")
    except (OSError, ValueError):
        actual_minimum = None
    if actual_minimum is not None and actual_minimum != policy["minimum_ha"]:
        fail(2, "HACS minimum conflicts with declaration")
    if actual_minimum is None or policy["minimum_ha"] is None:
        unknown(2, "No corroborated declared HA minimum")
    elif not any("minimum" in cell["roles"] and cell["ha"] == actual_minimum for cell in policy["cells"]):
        unknown(2, "Minimum HA functional cell absent")
    if not any("current" in cell["roles"] for cell in policy["cells"]):
        unknown(2, "Current validated environment absent")
    if any(git_value(root, "ls-files", "--error-unmatch", "--", path) is None for path in subjects):
        return common("not_verified", "Declared dependency-policy source inputs are missing or untracked")
    report, evidence_note = ci_report(profile, root, evidence_root, subjects)
    observations = {item["id"]: item for item in report["cells"]} if report else {}
    if report and set(observations) - {cell["id"] for cell in policy["cells"]}:
        fail(2, "Retained evidence contains undeclared HA cells")
    try:
        dep_paths = [path for path in (".github/dependabot.yml", ".github/dependabot.yaml") if local_path(root, path).exists()]
        if len(dep_paths) > 1:
            raise ValueError("Ambiguous Dependabot declarations")
        dependabot = yaml.safe_load(read_text(root, dep_paths[0])) if dep_paths else {"updates": []}
        if not isinstance(dependabot, dict) or not isinstance(dependabot.get("updates"), list):
            raise ValueError("Unsupported Dependabot configuration")
        ecosystems = [entry for entry in dependabot["updates"] if isinstance(entry, dict)
                      and entry.get("package-ecosystem") in {"pip", "uv"}]
        for entry in ecosystems:
            if not isinstance(entry.get("ignore", []), list) or not all(isinstance(rule, dict) for rule in entry.get("ignore", [])):
                raise ValueError("Unsupported Dependabot ignore rules")
            for rule in entry.get("ignore", []):
                if not all(isinstance(rule.get(key, []), list) and all(isinstance(value, str) for value in rule.get(key, [])) for key in ("versions", "update-types")):
                    raise ValueError("Unsupported Dependabot ignore versions/update-types")
            if entry.get("allow") or entry.get("open-pull-requests-limit") == 0:
                unknown(3, "Routine update scope or disabled version proposals require review")
            if any(rule.get("dependency-name") == "*" for rule in entry.get("ignore", []) if isinstance(rule, dict)):
                fail(3, "Global Python dependency ignore")
    except (OSError, ValueError, yaml.YAMLError, TypeError):
        ecosystems = None
        unknown(3, "Dependabot configuration unavailable or unsupported")

    workflows = {}
    for path in workflow_paths:
        relative = path.relative_to(root).as_posix()
        try:
            wf = yaml.safe_load(read_text(root, relative))
            if not isinstance(wf, dict) or not isinstance(wf.get("jobs"), dict):
                raise ValueError("Missing jobs")
            workflows[relative] = wf["jobs"]
        except (OSError, ValueError, yaml.YAMLError):
            unknown(5, "Workflow unreadable: " + relative)
    declared_matrix = {}
    for cell in policy["cells"]:
        prefix = cell["id"] + ": "
        observation = observations.get(cell["id"], {})
        fixture = cell["fixture"]
        required = {}
        recognized = True
        for path in cell["requirements_paths"]:
            try:
                parsed = ci_requirements(read_text(root, path), cell["python"])
            except (OSError, ValueError):
                parsed = None
            if parsed is None or set(required) & set(parsed):
                recognized = False
                break
            required.update(parsed)
        if not recognized:
            unknown(1, prefix + "requirements format or source cannot be evaluated")
            unknown(2, prefix + "effective source pins cannot be evaluated")
        else:
            if {ci_req_key(req) for req in required.values()} != {ci_req_key(Requirement(req)) for req in cell["direct_requirements"]}:
                fail(2, prefix + "active direct requirements differ from declaration")
            if set(required) & FIXTURES != {fixture["name"]} or not ci_exact(required.get(fixture["name"]), fixture["version"]):
                fail(2, prefix + "fixture must be one exact, mutually exclusive version")
                if len(set(required) & FIXTURES) > 1:
                    fail(6, prefix + "overlapping fixture frameworks")
            if "homeassistant" in required and not ci_exact(required["homeassistant"], cell["ha"]):
                fail(2, prefix + "HA direct version not exact or differs")
        if ecosystems:
            fixture_update_types = {"version-update:semver-major", "version-update:semver-minor", "version-update:semver-patch"}
            fixture_ignores = [rule for entry in ecosystems for rule in entry.get("ignore", []) if isinstance(rule, dict)
                               and entry.get("directory") == "/"
                               and canonicalize_name(str(rule.get("dependency-name", ""))) == fixture["name"]]
            if not any(fixture_update_types.issubset(rule.get("update-types", [])) for rule in fixture_ignores):
                unknown(3, prefix + "Coordinated fixture updates in Dependabot not established")
        for constraint in cell["compatibility"]:
            name, version = constraint["dependency"], constraint["validated_version"]
            boundary = SpecifierSet(constraint["incompatible_range"])
            if Version(version) in boundary:
                fail(3, prefix + name + " validated version is inside incompatible range")
            if recognized and not ci_exact(required.get(name), version):
                fail(3, prefix + name + " compatibility pin missing or differs in this cell")
            if name in runtime_names:
                unknown(1, prefix + name + " compatibility pin overlaps runtime; independent purpose required")
            if ecosystems:
                scope = constraint.get("dependabot")
                matched = [entry for entry in ecosystems if scope and entry.get("package-ecosystem") == scope["ecosystem"]
                           and entry.get("directory") == scope["directory"]]
                if not matched:
                    unknown(3, prefix + name + " Dependabot scope not established")
                else:
                    try:
                        ignores = [rule for entry in matched for rule in entry.get("ignore", []) if isinstance(rule, dict)
                                   and canonicalize_name(str(rule.get("dependency-name", ""))) == name]
                        if not any(str(SpecifierSet(item)) == str(boundary) for rule in ignores for item in rule.get("versions", [])):
                            fail(3, prefix + name + " declared incompatible range missing from scoped Dependabot rules")
                    except (ValueError, TypeError):
                        unknown(3, prefix + name + " unsupported Dependabot version rule")
        # A known compatibility pin active in another cell must have its own
        # reviewed scope there; an unconditional legacy pin cannot leak.
        scoped_names = {entry["dependency"] for entry in cell["compatibility"]}
        for other in policy["cells"]:
            for constraint in other["compatibility"]:
                name = constraint["dependency"]
                if recognized and name in required and ci_exact(required[name], constraint["validated_version"]) and name not in scoped_names:
                    fail(3, prefix + name + " compatibility pin leaks from another cell")
        job = workflows.get(cell["workflow_path"], {}).get(cell["job_id"])
        matrix_key = (cell["workflow_path"], cell["job_id"])
        declared_matrix.setdefault(matrix_key, []).append(cell["python"])
        if not isinstance(job, dict) or not isinstance(job.get("steps"), list):
            unknown(2, prefix + "declared matrix job unavailable")
            unknown(5, prefix + "declared checks unavailable")
            job = {}
        elif job.get("runs-on") != cell["runner"]:
            unknown(2, prefix + "runner differs or is dynamic")
        steps = [step for step in job.get("steps", []) if isinstance(step, dict)]
        named = {step["name"]: step for step in steps if isinstance(step.get("name"), str)}
        setup = [step.get("with", {}).get("python-version") for step in steps
                 if str(step.get("uses", "")).startswith("actions/setup-python@") and isinstance(step.get("with"), dict)]
        cfg = job.get("strategy", {})
        matrix = cfg.get("matrix", {}) if isinstance(cfg, dict) else {}
        if matrix:
            if not isinstance(matrix, dict) or set(matrix) != {"python-version"} or setup != ["${{ matrix.python-version }}"]:
                unknown(2, prefix + "complex or unsupported matrix")
        elif setup != [cell["python"]]:
            unknown(2, prefix + "literal Python setup not corroborated")
        checks = cell["checks"]
        expected_checks = {"policy", "negative", "pip_check", "smoke", "functional"}
        if set(checks) != expected_checks:
            unknown(5, prefix + "Required checks not fully declared")
            if "pip_check" not in checks:
                unknown(4, prefix + "Resolver check not declared")
            if "negative" not in checks:
                unknown(3, prefix + "Negative compatibility check not declared")
        if set(checks) != expected_checks or any(list(step.get("name") for step in steps).count(name) != 1 for name in checks.values()):
            unknown(5, prefix + "check step missing or ambiguous")
        else:
            indices = {key: steps.index(named[name]) for key, name in checks.items()}
            if not all(indices[key] < indices["functional"] for key in ("policy", "negative", "pip_check", "smoke")):
                fail(5, prefix + "required policy/API/resolver checks must precede functional tests")
            if any(named[name].get("continue-on-error") for name in checks.values()) or job.get("continue-on-error"):
                fail(5, prefix + "mandatory check can suppress failure")
            pip_command = named[checks["pip_check"]].get("run", "")
            if not isinstance(pip_command, str) or not any(
                line.strip() in {"python -m pip check", "python3 -m pip check", "pip check"}
                for line in pip_command.splitlines()
            ):
                unknown(4, prefix + "literal resolver check or independently verified equivalent absent")
            # A recognized later pip install/override invalidates the previous
            # resolver check. Dynamic shell/reusable actions require review.
            for step in steps[indices["pip_check"] + 1:]:
                run = step.get("run", "")
                if isinstance(run, str) and any(re.match(r"^\s*(?:(?:python|python3)\s+-m\s+)?pip\s+install\b", line) for line in run.splitlines()):
                    fail(4, prefix + "later pip installation occurs after declared resolver check")
            if any(not isinstance(named[name].get("run"), str) for name in checks.values()):
                unknown(5, prefix + "indirect check steps need reviewed adapter")
            if any(named[name].get("if") for name in checks.values()) or job.get("if"):
                unknown(5, prefix + "conditional mandatory checks require cell-specific review")
        if not observation:
            for number in (2, 3, 4, 5, 6):
                unknown(number, prefix + evidence_note if not report else prefix + "no recorded cell observation")
            continue
        observe(5, observation["conclusion"], prefix + "matrix job")
        resolved = observation.get("resolved", {})
        if not resolved or not observation.get("metadata_requires"):
            unknown(2, prefix + "resolved versions or package metadata missing")
        else:
            for name, version in (("homeassistant", cell["ha"]), (fixture["name"], fixture["version"])):
                if name not in resolved:
                    unknown(2, prefix + name + " effective version missing")
                elif resolved[name] != version:
                    fail(2, prefix + name + " effective version differs")
            if (FIXTURES - {fixture["name"]}) & resolved.keys():
                fail(6, prefix + "overlapping fixture frameworks installed")
            overrides = {}
            for entry in cell["manifest_minimum_requirements"]:
                req = Requirement(entry)
                name = canonicalize_name(req.name)
                matches = [Requirement(r) for r in runtime if canonicalize_name(Requirement(r).name) == name]
                allowed = {spec.version for r in matches for spec in r.specifier if spec.operator == ">="}
                if "minimum" not in cell["roles"] or not any(ci_exact(req, version) for version in allowed):
                    fail(2, prefix + name + " unsubstantiated manifest minimum override")
                else:
                    overrides[name] = req
            if recognized:
                for name, original in required.items():
                    req = overrides.get(name, original)
                    if name not in resolved:
                        unknown(2, prefix + name + " not present in resolved graph")
                    elif not req.specifier.contains(resolved[name], prereleases=True):
                        fail(2, prefix + name + " violates direct requirement")
            for constraint in cell["compatibility"]:
                name = constraint["dependency"]
                if name not in resolved:
                    unknown(3, prefix + name + " effective version missing")
                elif resolved[name] != constraint["validated_version"] or SpecifierSet(constraint["incompatible_range"]).contains(resolved[name], prereleases=True):
                    fail(3, prefix + name + " effective version violates reviewed pin/boundary")
            try:
                for package in ("homeassistant", fixture["name"]):
                    if package not in observation["metadata_requires"]:
                        unknown(2, prefix + package + " metadata missing")
                # Check applicable HA/fixture metadata requirements against the
                # resolved graph; unsupported markers never use the host state.
                for package in ("homeassistant", fixture["name"]):
                    for text in observation["metadata_requires"].get(package, []):
                        req = Requirement(text)
                        if req.marker:
                            marker = str(req.marker)
                            if re.fullmatch(r'python_version\s*(?:===|==|!=|<=|>=|<|>)\s*["\']3\.\d+["\']', marker):
                                if not req.marker.evaluate({"python_version": cell["python"]}):
                                    continue
                            elif re.fullmatch(r'extra\s*==\s*["\'][^"\']+["\']', marker):
                                # Optional extras are not selected by the supported
                                # requirements adapter (extras are unverified).
                                continue
                            else:
                                unknown(4, prefix + package + " metadata marker requires target environment adapter")
                                continue
                        name = canonicalize_name(req.name)
                        if req.url or req.extras:
                            unknown(4, prefix + name + " metadata URL/extras require review")
                        elif name not in resolved:
                            unknown(4, prefix + name + " metadata requirement missing in graph")
                        elif not req.specifier.contains(resolved[name], prereleases=True):
                            fail(4, prefix + name + " resolved version violates " + package + " metadata")
                for req in runtime:
                    requirement = Requirement(req)
                    name = canonicalize_name(requirement.name)
                    if requirement.marker or requirement.url:
                        unknown(4, prefix + name + " runtime marker/URL requires review")
                    elif name not in resolved:
                        unknown(4, prefix + name + " runtime dependency missing in graph")
                    elif not requirement.specifier.contains(resolved[name], prereleases=True):
                        fail(4, prefix + name + " violates manifest dependency constraint")
                fixture_ha_metadata = False
                for text in observation["metadata_requires"].get(fixture["name"], []):
                    req = Requirement(text)
                    if canonicalize_name(req.name) == "homeassistant" and not req.marker:
                        fixture_ha_metadata = True
                        if not req.specifier.contains(cell["ha"], prereleases=True):
                            fail(2, prefix + "fixture package metadata is incompatible with HA")
                if "homeassistant" not in required and not fixture_ha_metadata:
                    unknown(2, prefix + "HA version is not bound by direct pin or fixture metadata")
            except (ValueError, InvalidRequirement):
                unknown(2, prefix + "unsupported package metadata")
        if not str(observation.get("python", "")).startswith(cell["python"] + ".") or observation.get("runner") != cell["runner"]:
            unknown(2, prefix + "effective Python or runner not corroborated")
            if observation.get("python") and not str(observation["python"]).startswith(cell["python"] + "."):
                fail(2, prefix + "effective Python differs")
        if set(cell["platform_prerequisites"]) != set(observation.get("platform_prerequisites", [])):
            unknown(2, prefix + "native/system prerequisites not corroborated")
        if "minimum" in cell["roles"]:
            if set(cell["manifest_minimum_requirements"]) != set(observation.get("manifest_minimum_requirements", [])):
                unknown(2, prefix + "manifest-minimum test evidence differs")
            for requirement in runtime:
                req = Requirement(requirement)
                lower = [spec.version for spec in req.specifier if spec.operator == ">="]
                if lower and not all(f"{req.name}=={v}" in cell["manifest_minimum_requirements"] for v in lower):
                    unknown(2, prefix + "manifest minimum dependency not exercised")
        for key in sorted(expected_checks):
            observe(4 if key == "pip_check" else 5, observation.get("checks", {}).get(checks.get(key)), prefix + key)
        observe(3, observation.get("checks", {}).get(checks.get("negative")), prefix + "negative constraint test")
        test = observation.get("tests")
        if not test or not test["passed"]:
            unknown(5, prefix + "positive test count unavailable")
        if test and test["failed"]:
            fail(5, prefix + "functional tests failed")
        if test:
            for skip in test["skips"]:
                covered = observations.get(skip["covering_cell"], {})
                if (skip.get("category") not in {"capability", "version"} or skip["covering_cell"] == cell["id"]
                        or covered.get("conclusion") != "success" or skip["test"] not in covered.get("tests", {}).get("executed", [])) :
                    unknown(5, prefix + "skip lacks another successful covering cell")

        clean = observation.get("clean_install")
        if not clean or not observation.get("installer") or not observation.get("platform"):
            unknown(4, prefix + "clean install/runner/installer evidence missing")
        else:
            observe(4, clean["conclusion"], prefix + "clean install")
            graph_hash = hashlib.sha256(json.dumps({"resolved": resolved, "metadata_requires": observation.get("metadata_requires", {})},
                                                  sort_keys=True, separators=(",", ":")).encode()).hexdigest()
            if (clean["graph_sha256"] != graph_hash or clean["step"] not in named
                    or clean["command"] not in str(named[clean["step"]].get("run", ""))):
                unknown(4, prefix + "resolved graph or install step not bound")
            elif checks.get("pip_check") in named and steps.index(named[clean["step"]]) >= steps.index(named[checks["pip_check"]]):
                fail(4, prefix + "resolver check occurs before final installation")
        lock = observation.get("lock_install")
        try:
            lock_path = cell.get("lock_path")
            if not lock_path or not lock:
                raise ValueError("No hashed lock")
            locked = ci_lock_versions(read_text(root, lock_path))
            if locked is None or locked != resolved or digest(local_path(root, lock_path)) != lock["lock_sha256"] or "--require-hashes" not in shlex.split(lock["command"]) or lock["step"] not in named or lock["command"] not in str(named[lock["step"]].get("run", "")):
                raise ValueError("No full matching hashed lock installation")
            observe(4, lock["conclusion"], prefix + "hash-verified lock installation")
            if checks.get("pip_check") in named and steps.index(named[lock["step"]]) >= steps.index(named[checks["pip_check"]]):
                fail(4, prefix + "resolver check occurs before final lock installation")
        except (OSError, ValueError):
            unknown(4, prefix + "full reproducible hash-verified lock not demonstrated")
        if not observation.get("review"):
            unknown(3, prefix + "dependency/security review evidence missing")
            unknown(4, prefix + "resolved drift/runner/action review evidence missing")

    for (workflow, job_id), declared in declared_matrix.items():
        job = workflows.get(workflow, {}).get(job_id, {})
        strategy = job.get("strategy", {}) if isinstance(job, dict) else {}
        matrix = strategy.get("matrix", {}) if isinstance(strategy, dict) else {}
        if isinstance(matrix, dict) and set(matrix) == {"python-version"} and isinstance(matrix["python-version"], list):
            if sorted(str(value) for value in matrix["python-version"]) != sorted(declared):
                fail(2, "Declared cells differ from observed simple Python matrix")
        elif not matrix and len(declared) != 1:
            fail(2, "Multiple declarations for a non-matrix job")
    # All pre-existing required contexts plus applicable HACS/Hassfest and
    # aggregate gate are checked against captured exact-SHA job observations.
    contexts = set(profile.get("existing_required_checks", []))
    all_jobs = [(key, job) for workflow in workflows.values() for key, job in workflow.items() if isinstance(job, dict)]
    for target in ("hacs", "hassfest"):
        matches = {str(job.get("name", key)) for key, job in all_jobs if target in (key + " " + str(job.get("name", ""))).lower()}
        if not matches:
            unknown(5, "Applicable " + target + " job not identified")
        contexts.update(matches)
    gates = set()
    for workflow, workflow_jobs in workflows.items():
        for key, job in workflow_jobs.items():
            if not isinstance(job, dict) or not (key == "validate" or "gate" in key):
                continue
            if "always()" not in str(job.get("if", "")) or not job.get("needs"):
                fail(5, "Recognized aggregate gate can be skipped: " + workflow + "/" + key)
                continue
            gates.add(str(job.get("name", key)))
            needs = job["needs"] if isinstance(job["needs"], list) else [job["needs"]]
            relevant_cells = {cell["job_id"] for cell in policy["cells"] if cell["workflow_path"] == workflow}
            relevant_validation = {job_id for job_id, item in workflow_jobs.items()
                                   if isinstance(item, dict) and any(t in (job_id + " " + str(item.get("name", ""))).lower()
                                                                     for t in ("hacs", "hassfest"))}
            if not (relevant_cells | relevant_validation).issubset(needs):
                fail(5, "Aggregate gate omits declared HA matrix or validation jobs")
            steps = job.get("steps", [])
            if (job.get("continue-on-error") or not isinstance(steps, list) or not steps
                    or any(isinstance(step, dict) and step.get("continue-on-error") for step in steps)):
                fail(5, "Aggregate gate empty or permits failure suppression")
    if not gates:
        unknown(5, "Fail-closed aggregate gate not identified")
    contexts.update(gates)
    jobs = {job["context"]: job for job in report["jobs"]} if report else {}
    for context in sorted(contexts):
        observe(5, jobs.get(context, {}).get("conclusion"), "Required context " + context)
    # A recorded review does not itself prove the live settings. Keep the
    # independent legacy required_ci result unchanged.
    migration = report.get("migration") if report else None
    if not migration:
        unknown(6, "Baseline/candidate migration and required-context readback evidence absent")
    else:
        observe(6, migration["baseline_conclusion"], "Prior validated baseline")
        if migration["baseline_revision"] == profile["source_revision"]:
            unknown(6, "Baseline and candidate revisions are identical")
        if migration["phase"] == "merged":
            main_run = migration.get("main_run", {})
            if main_run.get("source_revision") != profile["source_revision"]:
                unknown(6, "Post-merge main evidence does not match inspected revision")
            else:
                observe(6, main_run.get("conclusion"), "Main CI")
    if not report or not policy.get("adoption_review") or report.get("adoption_review") != policy.get("adoption_review"):
        unknown(7, "Reviewed adoption and revision-scoped retained evidence not established")
    security = report.get("security_review") if report else None
    if not security:
        unknown(3, "Security-alert settings and routine update policy require independent readback")
    else:
        for field in ("alerts_enabled", "security_updates_enabled", "routine_updates_preserved",
                      "relevant_alerts_reviewed", "mitigations_reviewed"):
            if not security[field]:
                fail(3, "Recorded security/dependency review failed: " + field)
    gate = report.get("gate_review") if report else None
    if not gate:
        unknown(5, "Full gate semantics, fixture authenticity and scenario coverage require independent review")
    else:
        if not contexts.issubset(gate["required_contexts"]):
            unknown(5, "Required context readback is incomplete")
        if not {"failure", "cancelled", "skipped", "neutral", "missing"}.issubset(gate["negative_gate_cases"]):
            unknown(5, "Fail-closed negative gate cases not established")
        for field in ("real_apis_no_shims", "all_scenarios_covered", "all_mandatory_jobs_preserved"):
            if not gate[field]:
                fail(5, "Recorded gate/scenario review failed: " + field)
    # Controlled acceptance depends on the underlying environment/check results.
    for number in (2, 3, 4, 5):
        if notes[CI_DEP_IDS[number-1]]:
            unknown(6, f"CI-DEP-{number:02d} has unresolved observations")
    if any(notes[rule] for rule in CI_DEP_IDS[:6]):
        unknown(7, "Applicable dependency-policy gaps remain")
    results = []
    for rule in CI_DEP_IDS:
        findings = notes[rule]
        status = "fail" if any(s == "fail" for s, _ in findings) else "not_verified" if findings else "pass"
        results.append(_result(rule, status, "; ".join(detail for _, detail in findings) or "Declared and observed facts checked within offline inspection scope",
                               observations=[{"status": s, "detail": detail} for s, detail in findings]))
    return results


def aggregate(results: list[dict[str, Any]]) -> str:
    statuses = {item["status"] for item in results}
    return "fail" if "fail" in statuses else "not_verified" if "not_verified" in statuses else "pass"


def validate_repository(profile: dict[str, Any], root: Path,
                        baseline: dict[str, Any] | None = None,
                        evidence_root: Path | None = None) -> dict[str, Any]:
    if baseline is None:
        baseline = load_standard_baseline()
    root = root.resolve()
    if not root.is_dir():
        return {"repository": profile["repository"], "source_revision": profile["source_revision"], "status": "not_verified", "policy": baseline,
                "requirements": [_result("repository_available", "not_verified", "Repository checkout is missing"), *[_result(rule, "not_verified", "Repository checkout is missing") for rule in CI_DEP_IDS]], "artifacts": []}
    results = check_identity(profile, root)
    graphs, hashes = [], {}
    for artifact in profile["artifacts"]:
        checks, graph = check_artifact(artifact, root)
        results.extend(checks)
        graphs.append({"id": artifact["id"], "path": artifact["path"], **graph})
        hashes.update(graph["files"])
    if profile["kind"] == "ha_integration":
        component = root / "custom_components" / profile["domain"]
        for path in sorted(component.rglob("*")):
            if path.is_file() and path.suffix in {".py", ".json", ".js", ".mjs"}:
                relative = path.relative_to(root).as_posix()
                hashes[relative] = digest(local_path(root, relative))
    untracked_subjects = [relative for relative in hashes
                          if git_value(root, "ls-files", "--error-unmatch", "--", relative) is None]
    if untracked_subjects:
        results.append(_result("source_subject_tracking", "not_verified", "Inspected product files are not tracked at the source revision",
                               paths=untracked_subjects))
    if not profile["artifacts"]:
        results.append(_result("runtime_applicability", "not_verified", "Empty frontend inventory requires capability/setup verification; kind alone is not proof"))
    results.extend(check_standards(profile, root, baseline))
    results.extend(check_publication(profile, root))
    results.extend(check_evidence(profile, root, hashes))
    results.extend(check_ci_dependencies(profile, root, evidence_root))
    for finding in profile["findings"]:
        results.append(_result(finding["requirement"], "fail" if finding["status"] == "open" else "not_verified",
                               finding["note"], finding=finding["id"]))
    return {"repository": profile["repository"], "source_revision": profile["source_revision"],
            "observed_revision": git_value(root, "rev-parse", "HEAD"),
            "policy": baseline,
            "status": aggregate(results), "requirements": results, "artifacts": graphs}


def write_outputs(report: dict[str, Any], args: argparse.Namespace) -> None:
    report.setdefault("checked_at", datetime.now(timezone.utc).isoformat())
    report.setdefault("tool", {"version": TOOL_VERSION, "inspector_sha256": digest(Path(__file__)), "schema_sha256": digest(SCHEMA_PATH)})
    if args.json_output:
        path = Path(args.json_output)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    if args.markdown_output:
        path = Path(args.markdown_output)
        path.parent.mkdir(parents=True, exist_ok=True)
        scope = report.get("scope", "strict compliance")
        rows = ["# NikaS repository contract v1", "", f"Scope: {scope}.", "", f"Result: **{report['status']}**.", "",
                "Missing verification is not a pass. Static inventory and behavioral acceptance are separate evidence.", ""]
        repositories = report.get("repositories", [report] if "requirements" in report else [])
        for repository in repositories:
            rows.extend([f"## {repository['repository']}", "", f"Result: **{repository['status']}**.", "",
                         "| Requirement | Status | Detail |", "|---|---|---|"])
            for item in repository["requirements"]:
                clean = lambda value: str(value).replace("|", "\\|").replace("\n", " ")
                rows.append(f"| {clean(item['requirement'])} | {item['status']} | {clean(item['detail'])} |")
            rows.append("")
        if report.get("errors"):
            rows.extend(["Input errors:", "", *[f"- {str(item).replace(chr(10), ' ')}" for item in report["errors"]], ""])
        path.write_text("\n".join(rows), encoding="utf-8")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    subparsers = parser.add_subparsers(dest="command", required=True)
    for name in ("schema", "validate", "fleet"):
        child = subparsers.add_parser(name)
        child.add_argument("--json-output")
        child.add_argument("--markdown-output")
        if name in {"validate", "fleet"}:
            child.add_argument("--ci-evidence-root", type=Path, help="Optional reviewed retained CI evidence directory")
        if name in {"schema", "fleet"}:
            child.add_argument("--registry", type=Path, required=True)
        if name == "validate":
            child.add_argument("--profile", type=Path, required=True)
            child.add_argument("--root", type=Path, required=True)
        if name == "fleet":
            child.add_argument("--repos-root", type=Path, required=True)
    args = parser.parse_args(argv)
    try:
        baseline = load_standard_baseline()
        if args.command == "validate":
            profile = load_profile(args.profile)
            report = validate_repository(profile, args.root, baseline, args.ci_evidence_root)
        else:
            paths = sorted(args.registry.glob("*.json"))
            if not paths:
                raise InvalidInput(f"Registry contains no profiles: {args.registry}")
            profiles = [load_profile(path) for path in paths]
            identities = [profile["repository"] for profile in profiles]
            if len(identities) != len(set(identities)):
                raise InvalidInput("Registry contains duplicate repositories")
            if args.command == "schema":
                report = {"schema_version": 1, "status": "pass", "scope": "profile schema and canonical baseline only; no product compliance asserted",
                          "profiles": identities}
            else:
                reports = [validate_repository(profile, args.repos_root / profile["repository"].split("/")[1], baseline, args.ci_evidence_root) for profile in profiles]
                report = {"schema_version": 1, "status": aggregate(reports), "repositories": reports}
        report.setdefault("policy", baseline)
        report["dependency_policy"] = {"contract": "1.1", "requirements": list(CI_DEP_IDS), "profile_versions": [1, 2]}
        write_outputs(report, args)
        print(json.dumps({"status": report["status"], "scope": report.get("scope", "strict compliance")}, ensure_ascii=False))
        return 0 if report["status"] == "pass" else 1
    except (InvalidInput, OSError, UnicodeError) as exc:
        report = {"schema_version": 1, "status": "fail", "scope": "malformed input", "errors": [str(exc)]}
        write_outputs(report, args)
        print(f"Invalid contract input: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
