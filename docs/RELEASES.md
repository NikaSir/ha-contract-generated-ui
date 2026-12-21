# Publication policy

## Principles

- Functional updates reach `main` only after required CI and Home Assistant validation checks pass.
- Every published state is traceable to its contracts, verified inventory snapshot(s), panel manifest, renderer-engine fingerprint, generated RenderTrace and reviewed pull request.
- Generated Lovelace output must be reproducible from the accepted source commit.
- A green syntax/schema/test run is necessary but not sufficient: the semantic release gate must also allow the candidate.
- Semantic changes are documented in `CHANGELOG.md`.
- No published update may contain credentials, private Home Assistant storage, tokens or diagnostic payloads with sensitive data.
- `main` and its reviewed commit history are the publication record for specifications and toolkit source. The installed Home Assistant integration is a separate HACS delivery surface and uses explicit, versioned GitHub Releases.

This main-only policy describes specification and toolkit source distribution, not the installed HA integration. All HACS-distributed NikaS integrations, including this repository's HA component, follow
[`NIKAS_HACS_PUBLICATION_CONTRACT.md`](NIKAS_HACS_PUBLICATION_CONTRACT.md).
The owner's approved beta/stable transition for the fleet (initially five consumers) is tracked in
[`BETA_RELEASE_ADOPTION.md`](BETA_RELEASE_ADOPTION.md); it is not a claim that
their delivery automation or device acceptance is complete.

## Versioning

The project version format will be fixed before the first functional publication. Existing Home Assistant NikaS project version history must not be rewritten merely to satisfy a generic versioning convention, and an internal toolkit version does not require a Git tag. A published HA integration version does require the exact matching Release.

## Semantic release gate

Every production candidate is compared with the currently approved baseline RenderTrace.

```bash
ha-contract-ui diff render release/baseline.meta.json .generated/candidate.meta.json
ha-contract-ui gate render release/baseline.meta.json .generated/candidate.meta.json
```

The gate is fail-closed:

- no semantic changes → allow;
- semantic changes without approval → block;
- invalid or stale approval → block;
- exact `RenderApproval v1` matching the current baseline SHA, candidate SHA and semantic-diff SHA → allow.

The gate also fingerprints the renderer engine. A renderer implementation change is therefore a reviewable publication event. A canonical dashboard SHA change that cannot be explained by render-affecting trace semantics is classified as critical `unclassified_render_drift`.

Approvals are not generated or refreshed automatically. A reviewer creates an approval only after inspecting the semantic diff. Any later candidate, source, renderer or semantic-diff change invalidates the approval.

## Publication gate

Before a functional update is merged into `main`:

1. repository validation and regression tests are green;
2. Home Assistant Hassfest is green;
3. contract, inventory, manifest and snapshot inputs are valid;
4. deterministic candidate Lovelace YAML and RenderTrace are generated;
5. semantic diff against the approved baseline is reviewed;
6. `ha-contract-ui gate render` returns `ALLOW`;
7. generated panels are tested in Home Assistant;
8. the previous approved YAML and RenderTrace remain available for rollback;
9. the candidate YAML, RenderTrace and any exact review approval are retained as publication evidence;
10. `CHANGELOG.md` is updated.

## Rollback

Rollback targets the prior approved generated artifact and its RenderTrace, not a manually edited dashboard. A rollback must preserve the same traceability and validation rules as a forward release.
