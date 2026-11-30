# Project map

- Blind rebuild workspace: `EMVR_Blind_BuilderPack/RebuildWorkspaces/EMVR_Blind_Rebuild_<lab_id>`.
  The master verifier and copy tool ignore this
  container when auditing/copying foundation inputs.
- Integrated new-Lab development in a host project has no required workspace
  location; use `labflow new --mode integrated-development`.

- `.gitattributes`: portable LF checkout and binary-asset rules required by
  frozen integrity hashes.
- `.gitignore`: excludes internal rebuild workspaces, Unity caches, IDE output,
  and Python caches from the maintained source Pack.
- `AGENTS.md`: repository boundary and Unity safety rules.
- `Policies/reuse-policy.md`: authoritative three-category reuse policy.
- `Policies/reuse-allowlist.json`: machine-readable allowlist.
- `Policies/reuse-source-references.json`: protected catalog of original
  reusable code/asset sources, transfer modes, and repository-relative paths.
- `Policies/gold-exclusions.json`: forbidden target artifacts and uses.
- `UnityProject/`: clean Unity project and generated Lab code/scenes.
- `UnityProject/LocalPackages/com.emvr.lab-common/`: canonical validated shared
  package used by the Unity manifest.
- `LocalPackages/com.emvr.lab-common/`: legacy integrity mirror; read-only and
  used to verify the original package bytes. Later registered repairs live only in the copy under `UnityProject/LocalPackages/`.
- `OptionalIntegrations/UnityMCP/`: disabled MCP materials outside Unity import
  scope; never use during a rebuild.
- `OptionalIntegrations/LabMCP/`: disabled legacy Lab MCP/tooling material
  outside active Unity and Skill scope; never use during a rebuild.
- `ApprovedAssets/`: approved models, XR/XRI resources, materials, and audio.
- `ReusableFoundation/Gate5MinimalSlice/`: protected cross-Lab Gate 5 wiring,
  fail-closed builder helpers, and generic regression tests. Copy only through
  `scripts/materialize_gate5_foundation.py`. Preserve the source and register any eligible implementation fix to the copy.
- `LabSpecs/<lab_id>/`: Brief, design, state, implementation handoff, and the
  immutable `source-references.json` generated from the protected catalog.
- `LabInterfaceContracts/`: exactly five canonical JSON contracts for the
  single current run; legacy examples are restricted elsewhere.
- `KnowledgeBase/ReusableCodeArchive/`: Category B staging area. It is
  currently empty except for policy documentation; new candidates require
  separate user curation and validation before a rebuild may use them.
- `KnowledgeBase/rebuild-lessons/build-experience/`: normalized, cross-Lab
  construction experience from pre-workflow rebuilds; recommended and required
  Gate 0 reading, never a source of target requirements.
- `KnowledgeBase/rebuild-lessons/<lab_id>.md`: verified current-run blocker lessons; read
  every prior file at Gate 0. Recovery may append only to the current run-owned root-level
  `<lab_id>.md`.
- `KnowledgeBase/legacy-lab-specific-summaries/`: restricted old summaries that
  may expose implementation, coordinates, class names, wiring, and answers;
  never read during blind rebuilds or treat as Gate 0 context.
- `Tools/labflow/labflow.py`: gate state and clean-scene scaffold tool.
- `references/unity-beginner-handoff.md`: mandatory click-by-click standard for
  every user-owned Unity action, including the exact Test Runner location.
- `scripts/import_approved_asset_closure.py`: copies an approved GUID dependency
  closure into current-Lab generated output, includes the nearest controlling
  `.asmdef`/`.asmref` for every imported C# script, follows assembly-reference
  GUIDs, and records a manifest. It uses
  Windows extended-length paths, verifies source/copy hashes, adopts exact-hash
  remnants from an interrupted attempt, safely expands an older manifest only
  when every prior asset record is unchanged, and transactionally rolls back
  uncommitted output on failure. A real copy is allowed only at Gate 5;
  `.unity` scene sources are rejected.
- `scripts/materialize_gate5_foundation.py`: verifies the protected Gate 5
  manifest, initially materializes a byte-identical current-Lab copy at
  `UnityProject/Assets/Generated/<lab_id>/Gate5Foundation/`, and records
  `BuildEvidence/<lab_id>/gate5-foundation-import.json`.
- `BuildEvidence/<lab_id>/`: current-run provenance and validation evidence.
- `BuildEvidence/<lab_id>/gate0-protected-baseline.json`: create-once Gate 0
  snapshot made only by `labflow capture-gate0-baseline` after release Boundary
  PASS; immutable and checked through completion.

For a maintainer-repaired pre-scaffold Gate 4 run, follow the compatibility
receipt rules in `Policies/reuse-policy.md`. Preserve the original baseline,
`BuildEvidence/<lab_id>/protected-maintenance/*.json` and the state
`protected_maintenance` registrations. The Builder cannot issue, edit, remove,
rehash or register receipts. Rerun Boundary, source-references and status;
resume the same Gate 4 only when integrity passes. Prior approvals remain
unchanged, and scaffold generation/Unity compile evidence are still required.
- `BuildEvidence/<lab_id>/blocker-retrospectives/<sequence>.json`: automatic
  blocker diagnosis/resolution at any gate; completed records remain immutable.
- `BuildEvidence/EvalTemplates/`: read-only evaluator templates.
- Current-conversation document attachments: authorized requirement inputs at
  their exact resolved paths; their surrounding directories remain forbidden.

Workflow-maintenance documents are intentionally absent from this map and from
clean run Packs. Do not read a sibling `EMVR_Workflow_Maintenance/` directory or
any `WORKFLOW_MAINTAINER_GUIDE.md`; those materials are for a separate maintainer
identity and are not Builder inputs.

Never use a path outside this map to locate an implementation answer.

During a rebuild, every mapped path is read-only except the current
`LabSpecs/<lab_id>/`, its five non-example contracts, Lab-specific Unity output
paths declared in its implementation handoff, generated approved dependencies
under `UnityProject/Assets/Generated/<lab_id>/`, and
`BuildEvidence/<lab_id>/`. During automatic blocker recovery, the controlled additional
writes are `BuildEvidence/<lab_id>/blocker-retrospectives/<sequence>.json` and
`KnowledgeBase/rebuild-lessons/<current_lab_id>.md`. Report
problems in all other paths to the user without changing them or supplying a
replacement patch. Previous retrospectives and lessons remain read-only.
Within current-run evidence, the Gate 0 baseline is a stricter exception: after
its one-time tool creation, the Builder Agent cannot edit or overwrite it.
The same applies to `LabSpecs/<lab_id>/source-references.json`: `labflow new`
creates it once, state locks its SHA-256, and all paths remain relative to the
current Builder Pack root so a GitHub clone needs no path rewrite.

The Gate 5 generated foundation is an additional controlled exception to
ordinary output ownership: the materializer may create it, but the Builder
Agent may not edit it. Lab-specific adapters, domain code, and scene wiring
must remain in the declared editable Lab paths beside that copy.
