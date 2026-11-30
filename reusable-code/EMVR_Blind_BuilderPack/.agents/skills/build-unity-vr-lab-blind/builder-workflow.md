# Build Unity VR Lab Blind
Use the Builder Pack plus explicitly user-provided conversation documents as the
complete information boundary. Never search its parent or siblings for an older
Lab.

Never read workflow-development or maintenance material outside this Pack,
including `../EMVR_Workflow_Maintenance/` and any file named
`WORKFLOW_MAINTAINER_GUIDE.md`. Maintainer context is deliberately excluded from
clean run Packs and is not an authorized requirement, lesson, or implementation
source.

## Report the current gate

Treat each gate as one atomic conversation work package. In one substantive
response, perform all currently possible reading, writing, and validation for
exactly one gate. Do not split a complete gate into repeated `continue` pauses
or mix work from two gates in one response.

If required user information is missing, ask one consolidated blocker question
set (at most three related questions) and remain in the same gate. A blocked
response is not gate completion and does not request approval.

Start every substantive response with this localized block:

```text
Current gate: <gate>
Purpose: <one sentence>
Verified: <artifacts/evidence>
Remaining/blockers: <items or none>
Need from user: <exact requirement, approval, or Unity action>
```

After completing and verifying the gate, end with:

```text
Gate result: COMPLETE - AWAITING USER APPROVAL
Approval requested: reply with a clear progression intent (for example "继续",
"OK", "go ahead", or "批准 Gate <N>"), or reject/request changes.
Next-gate changes made: none
```

Interpret approval by intent, in the context of the currently completed gate.
Treat an unambiguous affirmative or progression message as approval, including
`继续`, `通过`, `同意`, `OK`, `go ahead`, `proceed`, `continue`, `next step`,
and equivalent wording in the user's language.
The user does not need to name the gate or use a fixed phrase. When a message approves a gate and supplies instructions for the next one,
record the approval and acknowledge those instructions. Start the next gate
on the next user message, using the instructions already supplied.

Do not treat silence, a successful tool log, the Agent's own judgment, a pure
question (for example `Is it okay to proceed?`), a negated instruction (for example
`先别继续`), or a message that only requests corrections as approval. If a
message mixes progression language with a correction or unresolved condition,
remain in the current gate unless it clearly accepts the current gate as-is.
If the user rejects or requests changes, apply only gate-local corrections and
submit the same gate again.

After semantic approval, record it in `workflow_state.json` with `labflow
approve-gate`. The next substantive response may execute only the next gate in
`0 -> 1 -> 2 -> 3 -> 4 -> 5 -> 6 -> 8` (Gate 6 advances to Gate 8). Never
skip a gate, pre-build the next gate while waiting, or approve a gate on the
user's behalf.

Record approval only after the user's approving/progression message, preserving
that message in the note:

```powershell
python Tools/labflow/labflow.py approve-gate --lab-id <lab_id> --gate <N> --note "<user approval>"
```

The command rejects out-of-order approval and a gate whose required evidence is
not complete. It records the Agent's semantic decision; it does not require a
specific approval phrase.

Before Gate 0, follow **Create or resume a run** below. In the master Pack,
perform only child creation and handoff: do not write Gate 0 artifacts or call
the workspace switch a blocked Gate. Gate 0 begins after `labflow new` in the child.

## Verify the boundary first
1. Confirm the working root contains `Policies/reuse-allowlist.json` and
   `Policies/reuse-source-references.json`. The latter is the authoritative,
   read-only catalog of reusable source/code/asset references.
2. Run `scripts/verify_builder_pack.ps1`.
3. Read `Policies/reuse-policy.md` and
   [references/reuse-categories.md](references/reuse-categories.md).
4. Run `scripts/list_code_inventory.ps1` and read
   [references/mandatory-reuse-matrix.md](references/mandatory-reuse-matrix.md).
5. Enumerate every `*.md` file under `KnowledgeBase/rebuild-lessons/`, excluding
   `README.md`; read each file and complete
   `LabSpecs/<lab_id>/prior-lessons-review.md`. If none exist, record `none
   available`. Carry applicable safeguards into the current design and Gate
   checks without importing another Lab's requirements. Files under
   `build-experience/` are curated construction lessons from work completed
   before this Gate workflow and are the recommended source for API defaults,
   lifecycle constraints, interaction pitfalls, and prevention checks.
6. Do not read, search, summarize, or cite
   `KnowledgeBase/legacy-lab-specific-summaries/` during a blind rebuild. It is
   a restricted archive containing old Lab implementation details, coordinates,
   class names, scene wiring, and answers. It may be opened only when the user
   explicitly authorizes an exact file for a non-blind comparison task; that
   authorization does not make it a Gate 0 lesson or reusable source.
7. Refuse to search outside the Builder Pack, except for the exact files the
   user uploaded/attached in the current conversation and asked the Agent to
   use. Never enumerate an attachment's parent directory.
8. Create/update `BuildEvidence/<lab_id>/reuse-report.md` as soon as anything is
   reused. Never use another run's evidence file.

After the verifier actually passes, record Gate 0 evidence and create the
one-time protected run baseline before requesting approval:
```powershell
python Tools/labflow/labflow.py record --lab-id <lab_id> --boundary-verifier passed --note "<observed PASS output>"
python Tools/labflow/labflow.py capture-gate0-baseline --lab-id <lab_id>
```
Never edit release frozen hashes or recapture/overwrite this baseline; every later gate verifies it.

For a maintainer-repaired pre-scaffold Gate 4 run, follow the compatibility
receipt rules in `Policies/reuse-policy.md`. Preserve the original baseline,
`BuildEvidence/<lab_id>/protected-maintenance/*.json` and the state
`protected_maintenance` registrations. The Builder cannot issue, edit, remove,
rehash or register receipts. Rerun Boundary, source-references and status;
resume the same Gate 4 only when integrity passes. Prior approvals remain
unchanged, and scaffold generation/Unity compile evidence are still required.

Treat Unity MCP as disabled. Do not call Unity MCP tools or MCP-provided Skills,
do not add `com.ivanmurzak.unity.mcp`, and do not set `UNITY_MCP_READY`. Use
filesystem work plus the user-owned Unity validation handoff instead.

Treat a failed boundary check as a blocker. Do not weaken the check to proceed.
Read [references/foundation-preflight.md](references/foundation-preflight.md)
and finish its dependency checks before writing any Lab C#.

## Repair a shared script in this run

After capture of the Gate 0 baseline and before Gate 6 acceptance, the agent may repair existing implementation scripts compiled by Unity in this run. Eligible paths are `.cs` files under `UnityProject/LocalPackages/com.emvr.lab-common/{Runtime,Editor}/` and the current lab's materialized `UnityProject/Assets/Generated/<lab_id>/Gate5Foundation/{Runtime,Editor}/`. Tests and validators remain protected. Use the run workspace and lab ID that own these files. In the unified workflow, run the following from the distribution root with the project interpreter:

1. Identify the failing behavior and the files responsible. Before editing, run `python emvr-lab-workflow/scripts/builder.py "PACK" begin-shared-repair --lab-id LAB_ID --file "path/relative/to/PACK.cs" --problem "observed failure"`. Repeat `--file` for each affected implementation file.
2. Modify the registered copies, recompile in Unity, and repeat the failing action or targeted test. Keep the repair open while the check fails. If verification needs student input, ask for the exact Unity observation.
3. After the retest passes, run `python emvr-lab-workflow/scripts/builder.py "PACK" finish-shared-repair --lab-id LAB_ID --retest "steps performed and observed passing result"`. Resolve any related blocker with its evidence, repeat affected gate checks, and continue the current gate. To abandon the repair, restore all registered files to their exact pre-edit bytes, then run `python emvr-lab-workflow/scripts/builder.py "PACK" cancel-shared-repair --lab-id LAB_ID`.

Gate 8 delivers the review archive with the Markdown repair report. The maintainer reviews the originals, revised bytes and retest evidence to decide whether to merge a change into a release. Continue to use the normal gate approval sequence. When resuming a frozen older pack, invoke the updated distribution's boundary verifier with `-BuilderRoot "PACK"` and its Gate 5 materializer with `--builder-root "PACK" --lab-id LAB_ID`.

## Preserve the workflow foundation
During a rebuild, preserve the following protected inputs:

- `.gitattributes`, `.gitignore`, `AGENTS.md`, `.agents/`, `Policies/`, and `Tools/`;
- `LocalPackages/`, `ApprovedAssets/`, and `KnowledgeBase/`;
- `ReusableFoundation/`, including every Gate 5 source and manifest;
- `LabSpecs/templates/` and all restricted legacy material;
- `UnityProject/Packages/`, `UnityProject/ProjectSettings/`,
  `UnityProject/Assets/ApprovedReuse/`, `UnityProject/Assets/Plugins/`, and any
  other pre-existing cross-Lab implementation.

In addition to registered shared-script repairs, write only the current `LabSpecs/<lab_id>/`, its five non-example contracts,
Lab-specific Unity files declared in its implementation handoff, and
`BuildEvidence/<lab_id>/`. Approved assets may be copied only through
`scripts/import_approved_asset_closure.py` into
`UnityProject/Assets/Generated/<lab_id>/ApprovedDependencies/`; this generated
copy is current-Lab output, while the approved source remains read-only. Read
Category A/B/C resources without changing their source.

`labflow new` creates `LabSpecs/<lab_id>/source-references.json` from the
protected catalog and locks its SHA-256 in `workflow_state.json`. This manifest
transfers references to the original reusable code/assets without altering
their content. Preserve the source catalog, the generated manifest and the baseline originals. For an eligible installed script, record and verify its run-local repair using the procedure above. Persist only repository-relative POSIX paths; do
not write drive letters, UNC paths, or any machine-specific absolute path into
Lab code, contracts, scenes, specifications, or evidence.

The only reusable C# foundation-copy mechanism is the Gate 5 materializer. It verifies
and copies `ReusableFoundation/Gate5MinimalSlice/Source/` byte-for-byte into
`UnityProject/Assets/Generated/<lab_id>/Gate5Foundation/` and records its
manifest. Preserve its source and captured hashes. For a defect in an eligible materialized implementation script, register a run-local repair before editing. Keep lab-specific domain code in separate declared output paths.
The controlled knowledge-write exception is automatic blocker recovery at any
gate. `labflow retrospective --resolve` appends verified lessons only to the
current run's root-level lesson; earlier entries and all other lessons stay read-only.
Incident records live under `BuildEvidence/<lab_id>/blocker-retrospectives/`.
Follow `references/workflow-gates.md` for entry, verification and resolution.

When a defect requires a change outside the registered shared-script repair scope:

1. keep the current gate and automatically open a protected-foundation retrospective;
2. report the affected protected path, direct evidence, rebuild impact, and the
   user action required;
3. wait for the user to repair it and ask for verification.

Do not repair the resource, change the Skill or validator, weaken a policy,
copy a patched substitute into the Lab, hide the failure, or advance the gate.
Do not provide ready-to-paste replacement code, a patch, or a repair command
for the protected resource. Describe the defect and expected behavior in prose
so the user can make the change. A generic instruction such as `continue`,
`fix the Lab`, or `finish the rebuild` is not permission to alter the
foundation.

For namespace/type compile failures, verify the owning package and assembly
first. Do not delete or replace correct `EMVR.Common` usages merely because the
Common assembly failed to resolve. Stop after the first root dependency error;
do not continue generating Lab code through cascaded compiler failures.

Use this blocker report:

```text
Foundation defect: <short description>
Affected protected path: <path>
Evidence: <observed log/check/result>
Impact/current gate: <why work cannot safely continue>
Need from user: <repair or decision the user must perform>
```

## Accept user-provided conversation documents

Treat a PDF, image, Word document, spreadsheet, text file, or similar
requirements/reference document explicitly uploaded or attached by the user in
the current conversation as an authorized input. Its app-resolved or temporary
filesystem path may be outside the Builder Pack. Read that exact attachment
directly; do not ask the user to move it into the Builder Pack solely because of
its path.

Limit this exception to the exact attachment. Do not list or search its parent
directory, follow paths to sibling projects, or use it to locate Gold code. An
uploaded source repository, Unity project, code archive, scene, or prefab does
not become allowed automatically; require the user to explicitly approve it as
a reusable implementation source.

Read [references/user-provided-inputs.md](references/user-provided-inputs.md)
before extracting requirements. Record the attachment name and supporting
page/section in `LabSpecs/<lab_id>/brief.yaml`.

## Load only relevant context

Read:

- [references/project-map.md](references/project-map.md) for paths;
- [references/workflow-gates.md](references/workflow-gates.md) for gate evidence;
- [references/brief-interview.md](references/brief-interview.md) while defining
  or changing requirements;
- [references/user-provided-inputs.md](references/user-provided-inputs.md) when
  the user attaches a requirements/reference document;
- `KnowledgeBase/docs/unity-compile-error-playbook.md` before writing new Lab
  C# or diagnosing any Unity Console compiler error;
- every file under `KnowledgeBase/rebuild-lessons/`, excluding `README.md`, at
  Gate 0 of every new run; record the review in the current LabSpec;
- the current `LabSpecs/<lab_id>/workflow_state.json` when resuming;
- only the Common docs, approved assets, and knowledge files relevant to the
  current gate.

Do not treat example contracts or old issue summaries as target requirements.
Prefer the normalized files under `KnowledgeBase/rebuild-lessons/build-experience/`
over any old narrative summary. Never load the restricted Lab-specific archive
as background context for a blind rebuild.

## Create or resume a run

First classify the task mode and inspect `.emvr-workspace.json`. If the current
root is already the valid fixed child for this `lab_id`, do not copy again;
initialize or resume the run there. Otherwise, for a **blind rebuild**,
recreation, or comparison against an old result, the rebuilding Agent must run
the following command from the opened master Pack; never tell the user to run
PowerShell or copy the Pack:
```powershell
powershell -ExecutionPolicy Bypass -File Tools/create_blind_run_pack.ps1 -LabId <lab_id>
```
After PASS, give the user the exact absolute child path
`RebuildWorkspaces/EMVR_Blind_Rebuild_<lab_id>` and ask them only to open it as
the workspace. Continue there and have the Agent run:
```powershell
python Tools/labflow/labflow.py new --mode blind-rebuild --lab-id <lab_id> --title "<title>" --domain <domain> --scene Assets/Scenes/<Output>.unity
python Tools/labflow/labflow.py source-references --lab-id <lab_id>
python Tools/labflow/labflow.py status --lab-id <lab_id>
```
The `source-references` command validates the immutable manifest and resolves
its entries from the currently opened Builder Pack root. Its absolute paths
are runtime-only diagnostic output for the Agent and must not be copied into a
file. After a GitHub clone, rerun this command; never edit paths to match the
new machine.
The workflow creates a new scene and never copies a donor scene. `labflow new`
requires no other run output. Never overwrite/delete an existing destination or
use the master Pack, its parent/sibling, another name, or a prior run; report a
conflict or resume the single matching run.
For a genuinely new Lab in a host project containing the Pack, impose no
workspace-location rule; run `labflow new --mode integrated-development` at the
integration root. All other Gate, reuse, evidence, and foundation rules apply.

## Confirm the Brief
First extract every supported fact from user-provided conversation documents.
Then interview the user only for unresolved observable learning goals, ordered
tasks, formulas,
units, parameter ranges, expected results, object behavior, desktop actions and
only exceptional XR semantics,
reset/lifecycle behavior, telemetry, assist context, environment/room strategy,
initial versus first-action visibility, UI/camera layout, and evidence. Ask no more
than three related questions at once.

Treat functional desktop-to-XR equivalence as the default, not a Gate 1 user
input: the same target, state transition, visible feedback, and success result
must be reachable through Common desktop pointer/drag and the approved XRI
Select/Trigger/Grab adapter. Derive and record that default automatically. Ask
the user about mapping only when an uploaded requirement conflicts with it, the
user requests different semantics, or the Common/XRI baseline cannot represent
the action. Record every confirmed exception explicitly; do not invent one.

Always plan to reuse the mandatory room and verified XR baselines:

- `ApprovedAssets/EMVRRoom/Prefabs/Room_Big_Part_01.prefab`, Part 02 and Part 03, composed using frozen `Policies/emvr-room-assembly.json`;
- `ApprovedAssets/XRInteractionToolkitSamples/Starter Assets/Prefabs/XR Interaction Setup.prefab`;
- `ApprovedAssets/XRInteractionToolkitSamples/XR Device Simulator/XR Device Simulator.prefab`.

Record these sources and their intended generated paths in the Brief/design,
using `LabSpecs/<lab_id>/source-references.json` as the binding to the original
original sources. For a repaired installed script, check the original and registered replacement. Resolve paths
from the current Builder Pack root rather than copying an absolute path from a
different machine.
but do not copy them during Gate 1. The actual imports belong to Gate 5 so one response
does not perform work from multiple gates. At Gate 5, instantiate the result under
`Assets/Generated/<lab_id>/ApprovedDependencies/` in a new Lab scene. Preserve
the generated import manifest as provenance. Never copy `DemoScene.unity` and
never replace the room with generated primitive walls/floors. If a mandatory
Prefab or an approved dependency is missing, report a protected-foundation
blocker.

Label information as `confirmed`, `inferred-needs-confirmation`, or
`unresolved`. Do not convert inference into a requirement. Present the complete
Brief summary and obtain confirmation through either a direct approval or an
unambiguous progression message, then record Gate 1 using the standard command:

```powershell
python Tools/labflow/labflow.py approve-gate --lab-id <lab_id> --gate 1 --note "<confirmation>"
```

## Complete contracts and design

Finalize the five canonical JSON contracts in `LabInterfaceContracts` and run:

```powershell
python Tools/labflow/labflow.py validate --lab-id <lab_id>
```

Resolve every error before Lab-specific C#. Then write the shortest design in
`LabSpecs/<lab_id>/design.md`, naming every Common API and approved asset to use.
Include the mandatory Common/room/XR reuse audit, room placement/adaptation plan, authored
initial state and expected post-action visible state, builder failure policy,
and Game View camera/UI layout. Add an API signature audit for every Common,
Unity, and XRI member that Lab-specific code will call: record the exact source
path or package version, assembly, type/member signature, and planned call
site. Read the real declaration; never infer an API from its name or memory. A
reusable component is mandatory when the matrix says so; `new_scene` never
waives reuse.
Obtain design approval through either a direct approval or an unambiguous
progression message and run:

```powershell
python Tools/labflow/labflow.py approve-gate --lab-id <lab_id> --gate 3 --note "<approval>"
```

## Scaffold, compile, then implement

With the unified skill, run this command from the delivery root:

```powershell
python emvr-lab-workflow/scripts/builder.py "PACK" scaffold --lab-id LAB_ID
```

Give the user the verified `unity_editor_project` for Unity Hub. If entry creation fails, resolve it before asking the user to open Unity. Independent native pack users can run `python Tools/labflow/labflow.py scaffold --lab-id <lab_id>` from their short local workspace.

Keep Gate 4 limited to the generated runtime/editor skeleton. Before adding
domain logic, note that the runtime skeleton deliberately makes no Common or
domain API calls. Ask the user to open Unity, wait for compilation, Clear the
Console, force one clean recompile, and report the earliest error plus the first
20 relevant messages if it fails. Record the observed result:

```powershell
python Tools/labflow/labflow.py record --lab-id <lab_id> --scaffold-compile <passed|failed> --note "<observed Console evidence>"
```

Do not approve Gate 4 until `scaffold_compile` is `passed` with zero compiler
errors. After Gate 4 approval, Gate 5 must begin with the reusable foundation,
not target-domain code. First import the mandatory approved room and the
Lab1-validated generic XR setup/simulator closures, then materialize the
protected C# foundation. Run these exact commands from the Builder Pack root:

```powershell
python .agents/skills/build-unity-vr-lab-blind/scripts/import_approved_asset_closure.py --lab-id <lab_id> --source "EMVRRoom/Prefabs/Room_Big_Part_01.prefab"
python .agents/skills/build-unity-vr-lab-blind/scripts/import_approved_asset_closure.py --lab-id <lab_id> --source "EMVRRoom/Prefabs/Room_Big_Part_02.prefab"
python .agents/skills/build-unity-vr-lab-blind/scripts/import_approved_asset_closure.py --lab-id <lab_id> --source "EMVRRoom/Prefabs/Room_Big_Part_03.prefab"
python .agents/skills/build-unity-vr-lab-blind/scripts/import_approved_asset_closure.py --lab-id <lab_id> --source "EMVRRoom/Lighting/RoomLighting.lighting"
```

```powershell
python .agents/skills/build-unity-vr-lab-blind/scripts/import_approved_asset_closure.py --lab-id <lab_id> --source "XRInteractionToolkitSamples/Starter Assets/Prefabs/XR Interaction Setup.prefab"
```

```powershell
python .agents/skills/build-unity-vr-lab-blind/scripts/import_approved_asset_closure.py --lab-id <lab_id> --source "XRInteractionToolkitSamples/XR Device Simulator/XR Device Simulator.prefab"
```

```powershell
python .agents/skills/build-unity-vr-lab-blind/scripts/materialize_gate5_foundation.py --lab-id <lab_id>
```

Use the copied helpers plus direct Common calls to assemble the neutral
foundation checkpoint defined in `references/workflow-gates.md`: mandatory
room, complete XR Interaction Setup and XR Device Simulator, camera/controller
rays configured through Common `EmVrXrRayRuntimeTuner`, exactly one XR UI
EventSystem, one persistent
interactable button, Common replacement spawner with an active offstage neutral
template, a visible collidable spawned object, desktop drag, state/reset,
status, telemetry, assist, and fail-closed build handling. Do not implement a
parallel Lab-specific pointer, XR, button-wiring, replacement-spawn, state,
status, telemetry, assist, or room system. Enforce the room-shell and runtime-camera/UI-front contracts in `references/workflow-gates.md`; never flip both the camera and UI.

Room lighting must use the complete, immutable
`Policies/emvr-room-lighting.json` and the imported original `RoomLighting.lighting`.
Preserve all room Parts and lighting source/import bytes. Apply its original
values using the published LF-serialized RoomLighting asset. Its LF serialization
is a maintainer-owned release normalization (2026-09-12); all values and GUIDs
are preserved. Source/import equality remains byte-exact, with no EOL exception
and no Builder-owned normalization or manifest rehash. Apply its original
RenderSettings except the user-approved Flat ambient RGB lift (original x1.5,
2026-09-12). Use the profile's `render_settings` as current defaults and retain
`original_render_settings` as provenance only. Reference its LightingSettings asset (realtime GI on, baked
GI off); never replace them with Unity defaults or guessed brightness values.
Historical `Policies/EMVRRoomLightingReference/LightingData.asset` is read-only
reference data tied to old scene objects; never import/assign it to a new scene.
The user-invoked Editor Build must automatically bind and validate current-Lab
execution settings, save the assembled scene and verify protected source bytes.
Finish with the manual Lighting-window handoff; do not automatically bake in Build.
Keep a generation-only recovery menu using the same adapter/save protection.
Declare generated `UnityProject/Assets/Scenes/<lab_id>/` lighting output in the
implementation handoff. Build success is not GI completion or Gate 5 acceptance.

For a copy-hash mismatch on the imported `XR Interaction Setup.prefab`, save the scene and close that Unity project. In the unified distribution, run `python emvr-lab-workflow/scripts/builder.py "PACK" repair-xr-import --lab-id LAB_ID` from the distribution root with this run’s pack and lab ID. This restores recognized input-reference rewrites from the approved source and retains the old copy under `BuildEvidence/<lab_id>/xr-import-recovery/`. Reopen through the verified project entry, retest mouse and XR ray interaction, save, and rerun the normal Gate 5 checks before recording a pass. Escalate other differences for review.

If the simulated HMD rotation changes in Input Debugger while Game view stays fixed, inspect the active rendering camera and its enabled Input System Tracked Pose Driver. In the unified workflow use **Tools → EMVR → Diagnostics → Check Head Tracking** and read the Console. The expected actions are `XRI Head/Position`, `Rotation` and `Tracking State` on that map. For missing references, compare the scene instance with the imported XR Rig, check the imported actions and their metadata against the import receipt, and reimport the verified input actions before the rig and setup prefabs in Edit Mode. For resolved but disabled actions, inspect the Input Action Manager during Play. If the camera transform rotates, check which camera renders Game view. Correct lab-owned scene generation errors and rerun the same runtime check. Preserve the approved prefab bytes. Report simulated head tracking as pending until Game view follows the head, even when mouse dragging passes.

For the initial Gate 5A foundation build, give these steps in order:

1. Exit Play Mode.
2. Run the current lab's generated Build menu once. Give the exact menu name from its scene builder.
3. `Window > Rendering > Lighting > Generate Lighting, wait, then save.`

If Build already succeeded for this scene, resume at the first outstanding step.
After lighting has been generated, saved and verified for the current build,
carry that result forward when diagnosing input or camera issues. A later
rebuild or a change that invalidates lighting requires fresh lighting evidence.

For the observed native workflow=0 import mismatch, use reuse-policy's current-scene
execution adapter: clone via Unity's native APIs into the declared Lab lighting output,
disable Auto Generate only there, validate all source parameters/provenance and reference
that execution asset. Keep the original source/import bytes intact. Reuse the
user-verified source-cache retirement and exact-path save guard from reuse-policy
as mandatory defaults; do not rewrite or replace available code without an
explicit user change request. This supersedes
earlier direct-reference wording; it does not authorize arbitrary replacement settings.
Follow `Policies/reuse-policy.md` "Gate 5 lighting handoff": require automatic
reference assignment, save protection and manual generation sequence defined there. Check
completion, the target scene and its saved data reference; failures remain pending. Never ask users to create or drag in
LightingSettings. Report build, interaction readiness, GI generation and
visual acceptance separately. Generate only after the last required Build;
after the prescribed Build has completed, generation-only recovery may retry GI
without another rebuild. Never reject GI solely because LightingData has an older file timestamp
than the scene. Saving and Git checkout can change these times. A valid saved reference
still requires native completion and visual evidence. Every later rebuild requires
new lighting generation. Keep Auto Generate and
all source defaults unchanged; do not claim READY means the lighting passed.

Instantiate `XR Interaction Setup.prefab` as the top-level setup; do not use
the bare `XR Origin (XR Rig).prefab` as an equivalent baseline. Preserve the
approved simulator's Up/Down-arrow `Keyboard Y Translate` bindings and never
patch the imported copy.

Before target-domain code, run the exact `EMVR.ReusableFoundation.Gate5.Tests`
EditMode assembly containing three tests:

- `InactiveReplacementTemplateIsRejected`
- `PersistentButtonSpawnsActiveVisibleCollidableObject`
- `DuplicateActiveEventSystemsAreRejected`

Also observe the neutral button -> visible object, drag, reset, and clean
Console path in the current Lab scene. Record this checkpoint separately:

```powershell
python Tools/labflow/labflow.py record --lab-id <lab_id> --gate5-foundation <passed|failed> --note "<3/3 tests, neutral scene, and clean-Console evidence>"
```

Only after `gate5_foundation` passes, implement one smallest end-to-end domain
slice: one domain object/result, one desktop interaction plus approved XR
adapter, one state/reset path, one telemetry event, and one assist-grounding
result. Compile again from a cleared Console before adding the rest of the Lab.
Record the domain results:

```powershell
python Tools/labflow/labflow.py record --lab-id <lab_id> --domain-slice <passed|failed> --domain-compile <passed|failed> --note "<tests and clean-Console evidence>"
```

Adding the domain slice intentionally makes the earlier foundation observation
stale. After the domain command passes, rerun the same three foundation tests,
neutral button/visible-object/drag/reset observation, and clean-Console check
against the combined current Lab. Record `--gate5-foundation passed` again in a
separate command. Do not edit files between the final domain and foundation
records. `labflow` stores content digests and refuses Gate 5 approval when
either evidence set is stale.

Do not approve Gate 5 unless all three results (`gate5_foundation`,
`domain_slice`, and `domain_compile`) pass. After any Lab-specific C# edit,
treat prior compile evidence for the current gate as stale and rerun the clean
compile check before requesting approval.

Implement under `UnityProject/Assets`. Reuse Category A directly. For Category
B, extract only the generic responsibility, decouple Lab-specific names and
answers into the current Lab's declared output, add validation, and record
provenance. Never edit the Category B source. Use Category C only for reasoning
and debugging. For a shared implementation defect, follow the run-local repair procedure above. Report changes outside its scope to the maintainer.

Keep target physics, presets, steps, rubric rules, and report questions in the
new Lab. Do not move them into Common. Never hand-edit `.unity` YAML and never
run Unity batch mode unless the user explicitly requests it.

Do not allocate Unity native-backed objects such as `MaterialPropertyBlock`,
`Material`, `Mesh`, `Texture2D`, or `RenderTexture` in a `MonoBehaviour`
constructor or instance-field initializer. Initialize them in `Awake`,
`OnEnable`, or a guarded lazy method and validate them before use.

Make every scene builder fail closed: capture build-time errors/exceptions,
abort before saving on any error, and print success only after validation and a
successful save. A success log is not evidence when the same build emitted an
error. A builder may reopen an existing output scene only when it contains the
current run's generated marker root; otherwise refuse to adopt it. Do not leave
or accept a partially initialized scene.

## Triage compiler errors before continuing

Clear the Console and compile once, then diagnose the earliest root error before
later cascades. Classify ownership before editing:

- an eligible shared implementation script: register the repair in the run workspace, edit the registered copy, and retest the original failure;
- package resolution, assembly definitions in the shared package, shared assets, or project settings: report a protected-foundation blocker;
- Lab-specific `asmdef`, namespace/import, API call, type mismatch, event
  signature, Editor/runtime boundary, or lifecycle code: fix the current Lab
  output directly and rerun the current gate compile check;
- missing Common types after an owning assembly failure: treat later messages
  as cascades and do not rewrite correct Common usages.

Never continue generating more Lab code while the current gate has compiler
errors. Do not claim that a Package constrained code generation unless the
earliest error proves package resolution, assembly visibility, or API-version
incompatibility.

## Hand off Unity-owned validation

Before asking the user to click anything in Unity, read and follow
[references/unity-beginner-handoff.md](references/unity-beginner-handoff.md).
Assume zero prior Unity experience. Give a complete numbered procedure in the
current response: exact top-menu path, expected tab/window location, exact
button/selection, current Lab target, success observation, failure screenshots,
and actions to avoid. Never use a shorthand such as `run Test Runner`, `Clear
Console`, `open Game View`, or `run the Builder` without those details, and do
not wait for the user to ask where a Unity feature is located.

For the unified workflow, open the verified Hub entry returned by `builder.py "PACK" unity-project`. For a standalone pack outside the unified skill, use a short local project path. Then provide detailed instructions to:

1. wait for compilation and clear/report relevant Console errors;
2. run the generated `Tools > EMVR > Labs > Build ...` menu;
3. run `Tools > EMVR > Common > Validate Active Scene`;
4. test the complete desktop path;
5. test XR Device Simulator against the same target/state/feedback/result as
   desktop except for confirmed exceptions, then real hardware when available;
6. test Capture/Restore/Reset and Start/Lab/Back as applicable;
7. verify the authored initial state and the visible state after every spawn/
   load/first required action;
8. verify readable, non-overlapping UI and an unobstructed experiment region in
   the actual Game View;
9. capture initial/completed Game View and Console evidence.

For EditMode tests, always include the primary Unity 2022.3 menu path
`Window > General > Test Runner`, explain that the tab normally appears in the
lower panel, select the **EditMode** tab, give the exact current test assembly
and expected test names/count, identify **Run Selected**, define the green/pass
success state, and request Test Runner plus Console screenshots on failure.

Record only observed evidence:

```powershell
python Tools/labflow/labflow.py record --lab-id <lab_id> --compile <pending|passed|failed> --scene-built <pending|passed|failed> --note "<Gate 6 evidence>"
python Tools/labflow/labflow.py record --lab-id <lab_id> --playtest <pending|passed|failed> --note "<optional Gate 6 observation>"
```

Compilation or scene generation alone is not acceptance.

## Archive Gate 5B code with the unified skill

When launched from the unified Design and Builder skill, the host agent also
archives the accepted Gate 5B code. Keep the delivery root and the active
Builder workspace (`PACK`) from the handoff. The host runs these commands from
the delivery root. All selected source paths are relative to
`PACK/UnityProject/Assets/`. The Builder continues working inside its run pack.

| When | Host action | Check before continuing |
| --- | --- | --- |
| Gate 5A foundation checks have passed, before the first Gate 5B edit | `python emvr-lab-workflow/scripts/code_archive.py begin --workspace "PACK" --lab-id LAB_ID` | Confirm `baseline_recorded` for this run. |
| Gate 5B implementation and tests are ready, before Gate 5 approval | `python emvr-lab-workflow/scripts/code_archive.py capture --workspace "PACK" --lab-id LAB_ID --file "Scripts/Example.cs"` | Replace the example and repeat `--file` for each new or modified domain source, shader, assembly definition or test. Review `selected` and `unselected_changes` against the types the selected scripts use. If a changed dependency belongs to the slice, repeat capture with the full file list. Record any dependencies supplied by the existing project in the developer handbook. |
| User accepts the Gate 6 scene | `python emvr-lab-workflow/scripts/builder.py "PACK" approve-gate --lab-id LAB_ID --gate 6 --note "USER_FEEDBACK" --turn-id TURN_ID` | Use the user's actual acceptance message. Read `archive`, `files`, and `status_line` from the returned JSON. Verify the selected files and their available Unity metadata under `reusable-code/newcode/<lab_id>/<accepted-digest>/`. |

If publication fails after Gate 6 approval was recorded, inspect the selection.
For a file conflict, compare the archived file with the accepted source before retrying.
Once resolved, run `python emvr-lab-workflow/scripts/code_archive.py publish --workspace "PACK" --lab-id LAB_ID` using the existing approval. A
revalidated revision can be published again. The existing reuse policy applies
when selecting archived code for another lab.

## Gate 6 acceptance, Gate 8 handbooks, and automatic blocker recovery

The main sequence is 0, 1, 2, 3, 4, 5, 6, 8. Gate 6 includes user acceptance;
after presenting the validated result, accept clear progression wording such as
`继续`, `可以`, `下一步` or `通过`, preserving it in the approval note. Gate 8
generates Lab manuals in 8A, then increments the existing project handbook in 8B.
Submit one confirmation after both steps are verified. Gates 7 and 9 are removed.

At every code or logic blocker, automatically enter the retrospective subflow
defined in `references/workflow-gates.md` (formerly Gate 10), without requesting
permission to start it. Failed evidence/contract commands open it automatically;
for other observed blockers invoke `retrospective --kind ... --note ...` immediately.
Diagnose, repair within ownership, verify, and resolve with verified lessons, then
return to the same gate. Do not advance or approve a gate during unresolved recovery.
Distinguish pending evidence from an observed failure. The maintainer reviews run-local shared-script changes for possible release after delivery.
When this pack is run through the unified skill, prepare the run retrospective before requesting joint Gate 8 approval. Record the user's approval with the delivery root’s `emvr-lab-workflow/scripts/builder.py` as described in the unified Skill, passing the draft via `--notes`. Check the returned `knowledge_update`, `repair_updates`, `shared_repair_files`, `newcode` and `newknowledge` before reporting delivery. If publication is pending, retry with the recorded approval. Blocker retrospectives remain in the run's evidence directory. At Gate 8 the host agent prepares both upload folders from the accepted project and this run’s knowledge updates. Check the build dependencies and give the user both local paths. The user uploads the folders. If preparation fails after acceptance, resume with the unified skill’s `prepare-upload` command.


## Gate 8: Lab Manual generation after experiment acceptance

After Gate 6 user acceptance is recorded, enter this existing Gate 8 to generate
the student Lab Manual. Do not insert a duplicate gate or generate the formal
manual before acceptance. Read [student-lab-manual.md](references/student-lab-manual.md)
for reference roles, exact filenames and the six content sections. Preserve the
independent developer handbook and incremental project handbook steps below.

Keep original Gate 8 numbering in the sequence 0,1,2,3,4,5,6,8. Read
`.agents/skills/build-unity-vr-lab-blind/references/developer-handbooks.md`.
Accumulate current-project developer material at Gates 0-6 and each resolved
blocker with `handbooks.py collect`; never invent observations at the end.
8A generates independent student PDF and single-Lab developer DOCX/PDF from the
same Gate 6 accepted version. Preserve `Lab <number> <theme>` naming, adding
` Developer Handbook` only for the developer book. Verify content consistency
and every PDF page. Clearly label executed versus document-checked procedures.
8B starts only after 8A is verified. Increment a saved copy of the existing
project Development Handbook: only the current Lab's tagged section, references
to existing general material and verified unique information. Preserve all other
chapters, images and package parts. Reruns update that section without duplicates.
Retain the before-version, increment change list and old issues left untouched;
render/review the whole master PDF. Never regenerate the entire master or turn
its old implementation details into new Lab requirements or reusable sources.
All three manuals bind the same acceptance; changed final 8A evidence invalidates
8B. Keep current-run outputs in `BuildEvidence/<lab_id>/handbooks/`; host publishing
is a separate release instruction. Retain reuse/validation reports internally.
Submit both steps together for one Gate 8 user confirmation. Neither 8A nor file
existence is approval. Missing captures/results remain pending. Workflow maintenance
does not execute current Lab gates or request its course metadata.

When generating the Gate 5 scene builder, load the current Lab's imported XR Device Simulator
prefab with `EmVrGate5FoundationSceneUtility.LoadSimulatorPrefab(prefabPath)` before
instantiating it. This checks the device, controller and hand input assets in Unity and
retries their import when needed. Use the same loader on subsequent scene rebuilds.

Maintenance closure rules: Gate 5 must call the protected portable
`EmVrRoomLighting` from `Gate5Foundation/Editor/`, imported by the foundation
materializer; do not recreate its execution-settings/cache/save-guard implementation
in Lab code. See `ReusableFoundation/Gate5MinimalSlice/README.md` and reuse-policy.
Gate 6 compile and scene checks each require matching current content digests,
including .meta. Revised Brief/contracts use non-advancing `recheck-contracts` and
actual user `reconfirm-inputs` for Brief/design; no silent acceptance refresh.
During Gate 8 blocker recovery the current step may repair/build/render/check, but
approval/advancement remains forbidden. Resolve requires a successful current-incident
`handbooks.py check-8a` (8A) or `check` (8B), with unchanged verified bindings.
See `references/workflow-gates.md` for commands and change/reacceptance rules.

When accepted Lab content changes during blocked Gate 8, explicitly backtrack with
`reopen-acceptance`: the incident is archived as unverified/superseded, Gates 6/8 are
withdrawn and current compile/scene checks become pending. This exception does not
approve a gate or bypass protection. Unchanged-content blockers still require their
verified rechecks. Gate 5 domain observations also bind independent content digests.
