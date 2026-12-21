# NikaS HACS Publication Contract v1.1

**Status:** REQUIRED companion to NikaS Specialized Panel UI Standard v2.2  
**Canonical source:** `NikaSir/ha-contract-generated-ui`  
**Applies to:** every NikaS custom integration distributed to the user through HACS  
**Supersedes:** the sentence in NikaS UI Standard v2.2 section 15 that GitHub Releases are not used, but only for repositories whose HACS delivery depends on release versions  
**Approved direction:** 2026-12-21 (fleet migration; operational acceptance remains separate)  
**Machine contract:** `.nikas-ui-standard.json` → `hacs_publication`

## Why this rule exists

HO-SC-8W reached `main` at integration `1.0.0-b006.31` / UI `0.7.10`, while HACS still offered only `1.0.0-b006.29`. The release automation had been removed, so the latest GitHub Release remained `.29`. Installing `main` through `update.install` was then rejected by HACS for that integration. After restoring a minimal release workflow, HACS exposed `.31` correctly.

Therefore, for a release-driven HACS repository, merge to `main` is code publication but is **not** user delivery. A version is considered delivered only when the HACS-visible release exists.

## Mandatory publication model

### HACS-01 — One source of version truth

The integration version is read from `custom_components/<domain>/manifest.json`. Release automation must not invent, transform or independently increment the version.

### HACS-02 — Release is the delivery boundary

Every NikaS integration distributed via HACS must use a GitHub Release/tag with the exact same version string as `manifest.json` for each version intended for users. `main` alone is not an installable release and must not be described as already delivered.

For the central contract/toolkit, `main` remains the source publication channel for specifications and tooling; the installed Home Assistant integration is delivered through Releases. Legacy exceptions remain recorded until migrated.

### HACS-03 — Publication runs after merge

The normal sequence is:

1. PR CI passes;
2. PR is merged to `main`;
3. all required main CI workflows pass for the same SHA;
4. publication workflow reads the merged `manifest.json` and an explicitly approved version/SHA/prerelease request;
5. if the requested version and source are valid and no matching release exists, create exactly one release;
6. if it already exists, verify exact tag target, publication status and prerelease flag; a match is a successful no-op, a conflict blocks publication.

The release must target the exact approved commit in merged `main` history that contains the declared version. If CI ran on a later metadata-only commit, verify identical supplied files (including `hacs.json` and build inputs) before using the earlier SHA. Do not publish newer documentation/test-only commits merely to eliminate an apparent update.

### HACS-04 — Minimal release surface

For NikaS custom integrations, a HACS delivery Release is a transport marker, not a second development process. By default it contains no uploaded assets and does not modify integration code. GitHub-generated source archives are sufficient unless a repository documents another requirement.

### HACS-05 — No skipped user versions

A merged version may be intentionally skipped only before it is presented as delivered. If `.30` and `.31` are both merged before publication and `.31` supersedes `.30`, publishing only `.31` is allowed when `.31` contains all `.30` changes. The changelog/release notes must make that traceable.

### HACS-06 — Verification after publication

After release creation, verify all of the following:

- GitHub latest Release/tag equals the version in `manifest.json`;
- the Release targets a commit containing that same manifest version;
- HACS validation passes;
- after HACS repository data refresh, the same version appears as installable;
- after install/restart, Home Assistant reports the integration version and the panel displays its matching UI version.

Until these checks pass, publication status is `GAP` / `not delivered`, not success.

### HACS-07 — Idempotence and permissions

The release workflow is idempotent. Re-running it for an already published version must not create a second tag or release. `contents: write` is granted only to the publication job/workflow that needs it; normal CI remains read-only.

### HACS-08 — HACS failure modes are explicit

If HACS rejects a branch name such as `main` as a version, do not instruct the user to retry the same path. Record the observed failure, restore/repair the supported publication mechanism, and retest delivery end to end.

## Required repository checks

For a release-driven HACS integration, repository automation must verify:

| Case | Required assertion |
|---|---|
| `manifest_version` | `manifest.json` contains a non-empty version string. |
| `release_exact_match` | Intended HACS release/tag equals the manifest version exactly. |
| `release_target` | Release/tag points to a commit containing that manifest version. |
| `idempotent_publish` | Existing release causes success/no-op, not duplicate creation. |
| `hacs_validation` | HACS repository validation succeeds. |
| `no_release_assets_by_default` | No custom assets are required unless repository policy explicitly says so. |
| `delivery_acceptance` | HACS refresh exposes the release and installed Home Assistant reports it after restart. |

The first six can be automated in repository/GitHub CI. `delivery_acceptance` is a real HACS/Home Assistant acceptance step and cannot be replaced by a GitHub-only test.

## Relationship to `main`

`main` remains the authoritative code branch and merge target. Releases do not replace PR review, CI or version history. They only expose an already accepted `main` state to HACS for every HACS-distributed installed integration.

Thus:

- **merged to `main`** = code accepted;
- **matching Release exists** = version published to HACS channel;
- **HACS exposes and installs it** = version delivered;
- **device/phone acceptance passes** = version accepted in operation.

These states must not be conflated.

### HACS-09 — Explicit version request and immutable source

The reference implementation uses `.nikas-release-request.json` with `version`, `source_sha` (full commit SHA), and boolean `prerelease`. Publish after successful required main checks; if several workflows are mandatory, require all at the same SHA. Verify ancestry, exact manifest version, and supplied-file equivalence. A request does not replace approval. If there is no request matching the current manifest, do not publish. Existing tags and Releases are never repointed or deleted as a migration technique. Ordinary CI stays read-only. Conflicts fail closed.

### HACS-10 — Beta / stable

New beta versions follow MAJOR.MINOR.PATCH-betaNNN and use GitHub prerelease=true; stable promotion requires explicit operational acceptance. Preserve legacy tags and version lineage. Exposing an already accepted exact stable source as a Release is channel migration, not promotion of a beta. Keep an approved rollback reference.

### HACS-11 — HACS migration and acceptance

Refresh repository information. Enable beta visibility per repository only where the intended prerelease is not older than the installed package. Enable hide_default_branch only after an appropriate release exists, and verify on the distributed tag. Do not globally enable automatic updates. A SHA-based install may be normalized to the exact same supplied files via a versioned release; a differing package needs a new version and separate installation acceptance. Do not hide false updates with skip. Verify installed_version, latest_version, state and skipped_version; a later metadata-only commit must not create an update. Distinguish publication, HACS availability, installation, loaded runtime and operational acceptance; restart only in an authorized service window.

## Additional required checks

| Case | Required assertion |
|---|---|
| `explicit_release_request` | Exact approved version, source SHA and prerelease status; all mandatory main checks succeed. |
| `immutable_tag` | Existing tag target is identical; otherwise fail closed. |
| `prerelease_flag` | Beta / stable channel matches the approved version. |
| `no_metadata_update` | After service-only commits, HACS does not offer a false update. |
| `source_equivalence` | Normalizing SHA installs uses identical supplied files; no downgrade or accidental changed build. |
