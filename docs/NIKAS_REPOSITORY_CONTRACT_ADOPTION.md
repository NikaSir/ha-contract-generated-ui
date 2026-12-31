# Repository contract adoption and inventory

The [Repository Contract v1.1](NIKAS_REPOSITORY_CONTRACT.md), its schema and
inspector support a central inventory of 19 revision-pinned repositories. The
2026-12-08 refresh updates the 18 existing profiles and adds Water Treatment.
Each profile describes the inspected source revision, including the observed
production entrypoints, publication channel and CI configuration. The required
UI standard remains v2.2.

Section 9.1 adds the CI dependency policy (CI-DEP-01 through CI-DEP-07).
Inspector 1.1.0 and factual profile schema v2 add offline evaluation of these
requirements. Schema v1 profiles remain readable, unchanged, and receive
not_verified for the new requirements; successful schema validation is not a
dependency-policy pass. Two pilot profiles (VLESS Gateway and Hikvision Next) are now
proposed for v2 adoption with revision-scoped CI observations. All other
profiles remain v1. Consumer profile adoption and defaults/mirror
synchronization remain separate reviewed changes. Existing mandatory checks and
publication rules remain unchanged.

See [CI dependency inspection and evidence](NIKAS_CI_DEPENDENCY_INSPECTION.md)
for the v2 declaration, retained evidence, scope, limitations and migration.

## Contents

| File | Responsibility |
|---|---|
| `schemas/nikas_repository_contract.schema.json` | Factual profile format |
| `scripts/nikas_repository_contract.py` | Canonical baseline validation, profile validation and strict inspection |
| `deployments/repository-contracts/*.json` | Source revision, active delivery, observed standard and open evidence for each repository |
| `deployments/repository-contract-evidence/*.json` | Reviewed normalized CI observations for matching v2 profiles; raw evidence retained separately |
| `scripts/checkout_nikas_contract_snapshots.py` | Public Git snapshots at the exact profile revisions |
| `.github/workflows/repository-checks.yml` (`nikas-contract-toolkit` job) | Inspector regression tests and profile-schema checks |
| `.github/workflows/nikas-fleet-inspection.yml` | Manually invoked strict inspection with retained JSON/Markdown results |

The [initial strict baseline](audits/2026-09-07-repository-contract-baseline.md)
records the exact inspected revisions and retains the full machine-readable report.

The toolkit CI result is **not** a product-compliance result. The fleet workflow
does not use `continue-on-error`; failing or unverified applicable requirements
leave it failed while its report is uploaded. The first package does not alter
consumer workflows, branch protection, device commands or approved interfaces.

## Run locally

Install the repository's existing development dependencies:

```bash
python -m pip install -e '.[test]'
python -m pytest -q
python scripts/nikas_repository_contract.py schema \
  --registry deployments/repository-contracts
```

Validate one profile against its matching checkout:

```bash
python scripts/nikas_repository_contract.py validate \
  --profile deployments/repository-contracts/ha-ho-sc-8w.json \
  --root ../ha-ho-sc-8w \
  --json-output /tmp/nikas-one.json \
  --markdown-output /tmp/nikas-one.md
```

For a reproducible fleet inspection, use an empty destination on a clean build
runner. Snapshot acquisition respects the runner's Git configuration; it does
not install or run the fetched projects' dependencies, tests or integrations.

```bash
python scripts/checkout_nikas_contract_snapshots.py \
  --registry deployments/repository-contracts \
  --destination /tmp/nikas-snapshots
python scripts/nikas_repository_contract.py fleet \
  --registry deployments/repository-contracts \
  --repos-root /tmp/nikas-snapshots \
  --ci-evidence-root deployments/repository-contract-evidence \
  --json-output /tmp/nikas-fleet.json \
  --markdown-output /tmp/nikas-fleet.md
```

The destination is not overwritten if a checkout already exists. Each profile
uses a full Git commit SHA; `main` is the publication policy, not a floating
inspection revision. Updating to newer consumer commits is a reviewed inventory
change after checking the actual entrypoints and evidence again.

Exit codes:

- `0`: all checks in the requested scope passed or were factually inapplicable;
- `1`: strict inspection found a failure or an unverified applicable requirement;
- `2`: malformed profile/input or setup error.

In particular, exit 0 from `schema` means only that profiles conform to the
profile format and the inspector's canonical baseline is internally consistent.
Read the report scope and per-requirement results; this is not product compliance.

## Canonical baseline (inspector 1.0.2 and later)

The inspector reads `.nikas-ui-standard.json` from **its own canonical checkout**,
resolved relative to the inspector file. UI/navigation versions and SHA-256 values
come from this one declaration. Before inspecting any consumer, it verifies the
declared hashes against the actual document bytes and the versions against the
document headings. Missing, malformed, conflicting or inconsistent authority
inputs produce exit 2 and an input-error report. The `schema`, `validate` and
`fleet` commands all perform this check, including the toolkit CI job.

This fixes A19's stale target in inspector 1.0.0: its hard-coded hashes could
reject updated canonical documents and accept the older mirror even while both
still declared UI 2.2 / Navigation 1.2. Updating the reviewed canonical documents
and their declaration together now updates the inspection target; there is no
second hash list in the inspector to synchronize.

The consumer checkout, profile, document paths, matching local hashes and working
directory cannot select the authority. There is no consumer-supplied baseline
CLI option or network lookup of `main`. For consumer CI adoption, check out the
**inspector, schema, canonical declaration and documents together at a reviewed
full commit SHA**. Do not copy only the Python script into the consumer or fetch
a floating implementation. The pinned canonical checkout is the trust boundary:
an intentional document-and-declaration update in that checkout requires review.

JSON reports record the canonical repository/revision, declaration hash, document
hashes and required versions under `policy`, alongside inspector/schema hashes
under `tool`. Historical reports retain the baseline they actually used; their
hashes and pinned consumer profiles are not rewritten by a tool upgrade.

Document parity still leaves applicable `ui_behavior` as `not_verified`. This
fix does not migrate consumer shells, grant exceptions, update their standard
versions or prove browser/HA acceptance. Consumer gate adoption and product
behaviour remain open A19 work.

## Evidence discipline

Profiles not yet refreshed preserve their observed standards, including old
1.9/2.1 declarations, and open audit IDs. The required baseline is recorded separately.
A `pending` entry is not an exception or acceptance. Existing test/workflow
paths are inventory only; they do not prove those tests cover the active product.

Literal bindings identify statically observable values. They do not execute
Home Assistant or prove the complete registration control flow. Missing or
unsupported bindings and ambiguous registration remain unverified. Behavioural
and physical acceptance require separate evidence tied to the exact revision
and relevant runtime artifacts.

The inspected central integration `0.42.4` registers Device Availability at UI
`1.0.0-beta008` with build key `b008`. The registered JavaScript bundle includes
the panel and its model in one file. The standalone House repository owns the
House panel. Its historical files in the central integration remain outside the
active registration graph.

The Water Treatment profile describes the inspected `main` at integration and
UI `0.2.0-beta011`. The [published GitHub prerelease](https://github.com/NikaSir/ha-water-treatment/releases/tag/0.2.0-beta011)
and its tag identify that same commit. Live Home Assistant and iPhone acceptance
remains pending.

The refreshed profiles retain earlier audit findings and their acceptance
status. Findings fixed in code remain `fixed_pending_verification` until the
required HA, browser, iPhone or device acceptance is recorded. Historical
reports remain available at their original revisions.

## Subsequent consumer migration

The [first CI migration](NIKAS_CI_GATE.md) establishes one aggregate `validate`
context in the canonical repository, House and StarLine while preserving the
existing checks. It is one adoption step; product compliance remains separate.

1. Review this canonical package and the matching defaults/mirror PR.
2. Use each strict report to choose a focused consumer PR, starting with actual
   delivery/validation mismatch and command/data-quality defects.
3. Add a local factual profile and uniquely named CI check, preserving existing
   mandatory gates. Extend real scenario coverage and close open findings.
4. After applicable gaps are closed, make strict compliance required and verify
   the GitHub setting by readback. A checked-in settings declaration is not proof
   that GitHub enforces it.
5. Record the required browser/HA/iPhone acceptance before declaring the product
   migration complete.

Manual fleet inspection remains an audit tool; it is not a substitute for a
required consumer check. Do not automatically merge old PRs, delete publication
objects or change product capabilities as a side effect of adoption.
