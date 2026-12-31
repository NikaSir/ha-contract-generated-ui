# CI dependency inspection — factual profile v2

Authority: Repository Contract v1.1 §9.1. Inspector candidate: 1.1.0.
The UI/navigation authority, report format v1, existing requirement IDs,
exit codes, required checks and publication policies are unchanged.
The initial 1.1.0 toolkit migration left all 19 profiles at schema v1.
The stage 1 pilot adoption proposes two revision-pinned v2 profiles, while
the remaining 17 profiles stay unchanged at v1.

## Scope and trust boundary

The inspector never runs consumer scripts, imports integration modules,
installs packages, resolves dependencies, downloads evidence or touches HA.
It inspects checked-out source and an optional **explicitly supplied** retained
CI observation file. Its configuration and SHA-256 must come from the reviewed
factual profile, not from an unreviewed consumer. Normalizing CI logs and
artifacts into a factual observation requires separate review and collection;
the inspector does not authenticate GitHub, verify remote rulesets or retrieve
security alerts. A report digest protects the bytes, not the reporter's identity.
No source-only positive result certifies a running Home Assistant installation.

The exact checkout HEAD, tracked cleanliness and recognized GitHub origin must
match the profile. Additional subjects named by the report must be tracked and
match SHA-256; the manifest, HACS, Dependabot, workflows, direct requirements
and lock files in scope must all be covered. Historical evidence at a different
SHA, a PR head distinct from the tested checkout SHA, wrong repository,
incomplete subjects, untracked source inputs or invalid evidence stay
not_verified. Review the actual GitHub job's checkout SHA (not merely head_sha
from an event payload).

## Profile and evidence

Schema v1 rejects v2-only fields; v2 requires `ci_dependency_policy`.
The existing profile fields are still required. The JSON schema defines the
complete types: `$defs/ciPolicy`, `ciCell`, `ciConstraint`, `ciReport`,
`ciObservation`, `ciJob`. Partial declarations can record a coverage gap:
use null minimum if none is declared, omit unobserved evidence and check steps.
Do not invent observed versions, run IDs, or reviewed links.

- Applicability: real_ha, no_real_ha, unknown or not_applicable. An HA manifest
  prevents an inapplicability waiver. Lack of a real test environment is a gap.
- Each cell: ID, minimum/current roles (both only if actually the same cell),
  Python minor, HA and exact fixture version, runner, source requirement files,
  active marker-free direct requirements (including floating routine deps where
  appropriate), native prerequisites, exact manifest-minimum overrides, reviewed
  per-cell compatibility boundaries, workflow/job and named steps.
- Constraints: dependency, validated version, incompatible PEP 440 range,
  evidence URL, reason, owner, review date and removal condition; record scoped
  Dependabot ecosystem and directory when applicable. Retain routine updates.
- Evidence reference: path relative to the **separate** evidence directory and
  expected SHA-256. The evidence file itself is a normalized *record* with
  repository, actual tested SHA, source hashes and per-cell/run/job provenance.
  Include observed Python/runner/platform/installer, effective versions and
  package metadata, test counts and checks, lock/clean install observations,
  security/gate review readbacks and migration records. Security and gate
  review booleans are factual records from a reviewed external extraction, not
  commands or automatic live proof. Include actual artifact/log URLs in the
  reviewed sources and keep raw evidence alongside the normalized record.
- Graph SHA-256 is calculated over UTF-8 compact sorted-key JSON of
  `{"resolved": <package-version map>, "metadata_requires": <metadata map>}`
  (Python json.dumps(sort_keys=True, separators=(",", ":"))). Package names
  use canonical lowercase hyphen form. Lock proof requires the complete
  observed graph, exact SHA-256 package hashes and recorded install command
  using --require-hashes, followed by a resolver check. Freeze is not a lock.
- A skip needs category capability/version, explicit reason and another
  successful applicable cell with the same test ID in executed scenario IDs.
  Unexplained skips/missing tests remain gaps. Required job conclusions other
  than success are not successful acceptance (pending is not_verified).
- Migration records baseline revision and successful run, reviewed upstream
  metadata/fixture equivalence, diff, readback, rollback plan and phase.
  A merged record needs main CI at the inspected SHA. An offline reviewed
  acceptance record never authorizes merge, release or HA changes.

```bash
python scripts/nikas_repository_contract.py schema --registry deployments/repository-contracts
python scripts/nikas_repository_contract.py validate \
  --profile /path/to/reviewed-profile-v2.json --root /path/to/pinned/snapshot \
  --ci-evidence-root /path/to/reviewed-evidence \
  --json-output /tmp/inspection.json --markdown-output /tmp/inspection.md
```

The same optional evidence directory can be used with fleet. The canonical
fleet workflow supplies `deployments/repository-contract-evidence` for the
pilot records; evidence is not taken from a consumer checkout. Omit it for
source-only inspection. Read each CI-DEP result; strict aggregation still gives
fail priority over not_verified and never treats not_verified as success.

## Supported static adapter and limitations

The candidate supports plain PEP 508 requirement lines, simple
python_version comparisons (as in Hikvision), one literal Python setup or a
one-axis python-version matrix, named inline workflow checks, and exact
hash-locked pip input. Complex matrices, general markers, requirements
includes/editables/URLs, alternative installers, indirect steps, HACS minimum
absence and incomplete resolved graph cannot be presumed compliant. Extend
adapters in reviewed changes, not by executing repository scripts.
The resolver check is recognized literally; a verified alternative needs an
adapter. Named steps, links or metadata alone cannot prove runtime behavior.
CI-DEP-03 and CI-DEP-05 require separately reviewed security/gate observations;
legacy required_ci and runtime behavior checks remain independent and unchanged.
A full positive test is synthetic, demonstrating inspector semantics; actual
fleet adoption requires real reviewed records, not the synthetic test data.

## Pilot boundaries

- VLESS Gateway #31: main d20afa626a87e4ddc178679b58f01d1e39a84e54,
  Python 3.14/HA 2026.10.0/fixture 0.13.371/frontend 20260930.2/
  habluetooth 9.0.0. HACS minimum absent. pip inspect/freeze retained,
  but not a full hashed lock. Python Dependabot updates not enabled;
  Actions updates retained. No minimum or reproducibility pass implied.
- Hikvision Next #30: main 5447fb17d596e5e9ce8e20257f6fec2feb31633c,
  Python 3.12/HA 2024.11.0/fixture 0.13.181/josepy 1.15.0;
  Python 3.14/HA 2026.10.4/fixture 0.13.375/habluetooth 9.0.0,
  libturbojpeg0 and PyTurboJPEG 2.6.1 for current.
  Manifest minimum xmltodict 1.0.4 is tested in the minimum cell.
  Dependabot pip blocks habluetooth >=10, josepy >=2 and isolated fixture bumps.
  Actual evidence of pip check, graph and hash-locked reproduction at this
  revision is not supplied here. No blanket fleet pins or runtime changes.

## Stage 1 pilot adoption (2026-12-31)

The follow-up CI-only changes were merged without changing either integration
runtime or release version. Main observations below are retained independently
of the trial PR SHA. The two v2 profiles pin these exact main commits.

- [VLESS Gateway #32](https://github.com/NikaSir/ha-vless-gateway/pull/32):
  main `aa6b94db106b694c946bb48f22c6618d49b51acc`;
  [main CI 52968334872](https://github.com/NikaSir/ha-vless-gateway/actions/runs/52968334872),
  all required jobs success.
- [Hikvision Next #31](https://github.com/NikaSir/ha-hikvision-next/pull/31):
  main `43d8a75b6cb68761ce9d39e9fa8d6e9c5c1f9875`;
  [main CI 52968329072](https://github.com/NikaSir/ha-hikvision-next/actions/runs/52968329072)
  and [HACS 52968328997](https://github.com/NikaSir/ha-hikvision-next/actions/runs/52968328997),
  all required jobs success.

All three isolated environments completed pip check, actual fixture API smoke
and functional tests. Python 3.12 Hikvision skipped only the HA child-device
registry test introduced in HA 2026.9; the same test passed on 3.14. All three
resolved package maps and metadata maps match the trial CI observations.
Normalized records are in `deployments/repository-contract-evidence`; they are
digest-bound to the profiles, not runtime lock files. The raw CI ZIPs were
downloaded, size-checked and SHA-256 verified; the public source links and
digests are:

- [vless-ci-python-3.14-environment](https://github.com/NikaSir/ha-vless-gateway/actions/runs/52968334872/artifacts/18330719710):
  `sha256:2c1d928b34026406a9057cdb2d5c1b8805d85da848c958db4be44ce2c3170fb6`.
- [hikvision-ci-python-3.14-environment](https://github.com/NikaSir/ha-hikvision-next/actions/runs/52968329072/artifacts/18331382456):
  `sha256:b7d80b23b0be8e125dca64d2e6ac527b126853bab35ff38b8ef57dc5ec341ac8`.
- [hikvision-ci-python-3.12-environment](https://github.com/NikaSir/ha-hikvision-next/actions/runs/52968329072/artifacts/18331367556):
  `sha256:677ac762b5cc839f9b4151a2bd7098989436fa998b7c35ce4787c3c54878ede4`.

CI-DEP-01 passes in both profiles; CI-DEP-02 also passes in Hikvision. VLESS
has no corroborated declared HA minimum. CI-DEP-03–07 remain not_verified
because independent security, hash-lock, drift/gate and formal migration/
adoption evidence is incomplete. Do not equate the green CI or exact graph
comparison with full policy adoption. Raw artifacts are retained separately;
the automated fleet inspection reads normalized records only.
The defaults mirror is unaffected (the schema and inspector are unchanged).

