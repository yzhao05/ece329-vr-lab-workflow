#!/usr/bin/env python3
"""Contract-first workflow CLI for Summer26 Unity VR labs.

This tool writes project metadata and C# source only. It never starts Unity,
edits scene YAML, or marks editor-only checks as passed.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import os
import re
import stat
import sys
import tempfile
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path, PurePosixPath
from typing import Any


CONTRACT_KINDS = ("lab_spec", "objects", "steps", "rubric", "telemetry_map")
LAB_ID_PATTERN = re.compile(r"^[a-z][a-z0-9_]{2,63}$")
RESULT_VALUES = ("pending", "passed", "failed")
CURRENT_STATE_SCHEMA = "2.0.0"
PROTECTED_BASELINE_SCHEMA = "1.0.0"
PROTECTED_MAINTENANCE_SCHEMA = "1.0.0"
PROTECTED_MAINTENANCE_PROFILE = "gate4_pre_scaffold_tooling_v1"
# This compatibility profile covers workflow tooling/instructions only. It never
# authorizes changing reusable implementation, assets, packages, or Lab inputs.
PROTECTED_MAINTENANCE_PATHS = frozenset((
    "Tools/labflow/labflow.py",
    "Tools/labflow/test_labflow.py",
    "AGENTS.md",
    "Policies/reuse-policy.md",
    "Policies/reuse-allowlist.json",
    ".agents/skills/build-unity-vr-lab-blind/builder-workflow.md",
    ".agents/skills/build-unity-vr-lab-blind/references/workflow-gates.md",
    ".agents/skills/build-unity-vr-lab-blind/references/foundation-preflight.md",
    ".agents/skills/build-unity-vr-lab-blind/references/project-map.md",
    "README.md",
    "README_USER.md",
    "KnowledgeBase/docs/lab-workflow-mvp.md",
    "KnowledgeBase/docs/user-rebuild-workflow.md",
))
ROOM_MAINTENANCE_PROFILE = "gate5_room_assembly_guidance_v1"
ROOM_MAINTENANCE_PATHS = frozenset((
    "Tools/labflow/labflow.py",
    "Tools/labflow/test_labflow.py",
    "AGENTS.md",
    "Policies/reuse-policy.md",
    ".agents/skills/build-unity-vr-lab-blind/references/mandatory-reuse-matrix.md",
))
PROTECTED_MAINTENANCE_PROFILES = {
    PROTECTED_MAINTENANCE_PROFILE: (4, PROTECTED_MAINTENANCE_PATHS),
    ROOM_MAINTENANCE_PROFILE: (5, ROOM_MAINTENANCE_PATHS),
}
XR_MAINTENANCE_PROFILE = "gate5_xr_reuse_defaults_v1"
PROTECTED_MAINTENANCE_PROFILES[XR_MAINTENANCE_PROFILE] = (5, ROOM_MAINTENANCE_PATHS)
EMVRLABS_ROOM_PROFILE = "gate5_emvrlabs_room_sources_v1"
EMVRLABS_ROOM_ADDITIONS = frozenset((
    "ApprovedAssets/EMVRRoom/Prefabs/Room_Big_Part_02.prefab",
    "ApprovedAssets/EMVRRoom/Prefabs/Room_Big_Part_02.prefab.meta",
    "ApprovedAssets/EMVRRoom/Prefabs/Room_Big_Part_03.prefab",
    "ApprovedAssets/EMVRRoom/Prefabs/Room_Big_Part_03.prefab.meta",
    "ApprovedAssets/EMVRRoom/Meshes/Light_01.FBX",
    "ApprovedAssets/EMVRRoom/Meshes/Light_01.FBX.meta",
    "Policies/emvr-room-assembly.json",
))
EMVRLABS_ROOM_PATHS = ROOM_MAINTENANCE_PATHS | EMVRLABS_ROOM_ADDITIONS | frozenset((
    "Policies/reuse-allowlist.json",
    "Policies/pack-inventory.json",
    ".agents/skills/build-unity-vr-lab-blind/builder-workflow.md",
    ".agents/skills/build-unity-vr-lab-blind/scripts/verify_builder_pack.ps1",
))
PROTECTED_MAINTENANCE_PROFILES[EMVRLABS_ROOM_PROFILE] = (5, EMVRLABS_ROOM_PATHS)
LIGHTING_MAINTENANCE_PROFILE = "gate5_full_room_lighting_v1"
LIGHTING_ADDITIONS = frozenset((
    "Policies/emvr-room-lighting.json",
    "Policies/EMVRRoomLightingReference/LightingData.asset",
    "Policies/EMVRRoomLightingReference/LightingData.asset.meta",
    "ApprovedAssets/EMVRRoom/Lighting/RoomLighting.lighting",
    "ApprovedAssets/EMVRRoom/Lighting/RoomLighting.lighting.meta",
))
LIGHTING_PATHS = ROOM_MAINTENANCE_PATHS | LIGHTING_ADDITIONS | frozenset((
    "Policies/reuse-allowlist.json", "Policies/pack-inventory.json",
    ".agents/skills/build-unity-vr-lab-blind/builder-workflow.md",
    ".agents/skills/build-unity-vr-lab-blind/scripts/verify_builder_pack.ps1",
))
PROTECTED_MAINTENANCE_PROFILES[LIGHTING_MAINTENANCE_PROFILE] = (5, LIGHTING_PATHS)
GIT_DISTRIBUTION_PROFILE = "gate5_git_byte_preservation_v1"
GIT_DISTRIBUTION_PATHS = frozenset((
    ".gitattributes", "Tools/labflow/labflow.py", "Tools/labflow/test_labflow.py",
    ".agents/skills/build-unity-vr-lab-blind/scripts/verify_builder_pack.ps1",
    "AGENTS.md", "Policies/reuse-policy.md", "README.md", "README_USER.md",
))
PROTECTED_MAINTENANCE_PROFILES[GIT_DISTRIBUTION_PROFILE] = (5, GIT_DISTRIBUTION_PATHS)

COMPACT_WORKFLOW_PROFILE = "gate5_compact_workflow_v1"
COMPACT_WORKFLOW_PATHS = frozenset(('Tools/labflow/labflow.py', 'Tools/labflow/test_labflow.py', 'AGENTS.md', 'README.md', 'README_USER.md', 'Policies/reuse-policy.md', 'Policies/reuse-allowlist.json', 'KnowledgeBase/docs/lab-workflow-mvp.md', 'KnowledgeBase/docs/user-rebuild-workflow.md', '.agents/skills/build-unity-vr-lab-blind/builder-workflow.md', '.agents/skills/build-unity-vr-lab-blind/references/workflow-gates.md', '.agents/skills/build-unity-vr-lab-blind/references/foundation-preflight.md', '.agents/skills/build-unity-vr-lab-blind/references/project-map.md', '.agents/skills/build-unity-vr-lab-blind/scripts/import_approved_asset_closure.py', '.agents/skills/build-unity-vr-lab-blind/scripts/materialize_gate5_foundation.py', 'KnowledgeBase/docs/unity-compile-error-playbook.md', 'KnowledgeBase/rebuild-lessons/README.md', 'Policies/pack-inventory.json'))
PROTECTED_MAINTENANCE_PROFILES[COMPACT_WORKFLOW_PROFILE] = (5, COMPACT_WORKFLOW_PATHS)
MANUAL_WORKFLOW_PROFILE = "gate5_student_manual_workflow_v1"
MANUAL_WORKFLOW_PATHS = frozenset(('Tools/labflow/labflow.py', 'Tools/labflow/test_labflow.py', 'AGENTS.md', 'README.md', 'README_USER.md', 'Policies/reuse-policy.md', 'Policies/reuse-allowlist.json', 'LabSpecs/templates/lab-brief.template.yaml', '.agents/skills/build-unity-vr-lab-blind/builder-workflow.md', '.agents/skills/build-unity-vr-lab-blind/references/workflow-gates.md', '.agents/skills/build-unity-vr-lab-blind/references/brief-interview.md', 'KnowledgeBase/docs/lab-workflow-mvp.md', 'KnowledgeBase/docs/user-rebuild-workflow.md', 'Tools/labflow/manuals.py', 'Tools/labflow/test_manuals.py', 'Tools/labflow/manual-requirements.txt', 'LabSpecs/templates/lab-manual.template.json', 'LabSpecs/templates/manual-review.template.json', 'LabSpecs/templates/rubric-manual-assessment.template.json', '.agents/skills/build-unity-vr-lab-blind/references/student-lab-manual.md'))
MANUAL_WORKFLOW_ADDITIONS = frozenset(('Tools/labflow/manuals.py', 'Tools/labflow/test_manuals.py', 'Tools/labflow/manual-requirements.txt', 'LabSpecs/templates/lab-manual.template.json', 'LabSpecs/templates/manual-review.template.json', 'LabSpecs/templates/rubric-manual-assessment.template.json', '.agents/skills/build-unity-vr-lab-blind/references/student-lab-manual.md'))
PROTECTED_MAINTENANCE_PROFILES[MANUAL_WORKFLOW_PROFILE] = (5, MANUAL_WORKFLOW_PATHS)
HANDBOOK_WORKFLOW_PROFILE = "gate5_two_step_handbooks_v1"
HANDBOOK_WORKFLOW_PATHS = frozenset(('Tools/labflow/labflow.py', 'Tools/labflow/test_labflow.py', 'AGENTS.md', 'README.md', 'README_USER.md', 'Policies/reuse-policy.md', 'Policies/reuse-allowlist.json', '.agents/skills/build-unity-vr-lab-blind/builder-workflow.md', '.agents/skills/build-unity-vr-lab-blind/references/workflow-gates.md', 'KnowledgeBase/docs/lab-workflow-mvp.md', 'KnowledgeBase/docs/user-rebuild-workflow.md', 'Tools/labflow/manuals.py', 'Tools/labflow/test_manuals.py', 'Tools/labflow/manual-requirements.txt', '.agents/skills/build-unity-vr-lab-blind/references/student-lab-manual.md', 'Tools/labflow/handbooks.py', 'Tools/labflow/export_handbook_pdf.ps1', 'Tools/labflow/test_handbooks.py', 'LabSpecs/templates/developer-handbook.template.json', 'LabSpecs/templates/handbook-review.template.json', 'LabSpecs/templates/project-handbook-addendum.template.json', '.agents/skills/build-unity-vr-lab-blind/references/developer-handbooks.md'))
HANDBOOK_WORKFLOW_ADDITIONS = frozenset(('Tools/labflow/handbooks.py', 'Tools/labflow/export_handbook_pdf.ps1', 'Tools/labflow/test_handbooks.py', 'LabSpecs/templates/developer-handbook.template.json', 'LabSpecs/templates/handbook-review.template.json', 'LabSpecs/templates/project-handbook-addendum.template.json', '.agents/skills/build-unity-vr-lab-blind/references/developer-handbooks.md'))
PROTECTED_MAINTENANCE_PROFILES[HANDBOOK_WORKFLOW_PROFILE] = (5, HANDBOOK_WORKFLOW_PATHS)
CLOSURE_WORKFLOW_PROFILE = "gate5_portable_lighting_and_rechecks_v1"
CLOSURE_WORKFLOW_PATHS = frozenset(('Tools/labflow/labflow.py', 'Tools/labflow/test_labflow.py', 'Tools/labflow/manuals.py', 'Tools/labflow/handbooks.py', 'Tools/labflow/test_handbooks.py', 'Tools/labflow/test_workflow_closure.py', 'ReusableFoundation/Gate5MinimalSlice/manifest.json', 'ReusableFoundation/Gate5MinimalSlice/README.md', 'ReusableFoundation/Gate5MinimalSlice/Source/Editor/EmVrRoomLighting.cs', 'ReusableFoundation/Gate5MinimalSlice/Source/Tests/LightingEditMode/EMVR.ReusableFoundation.Lighting.Tests.asmdef', 'ReusableFoundation/Gate5MinimalSlice/Source/Tests/LightingEditMode/EmVrRoomLightingTests.cs', '.agents/skills/build-unity-vr-lab-blind/scripts/materialize_gate5_foundation.py', '.agents/skills/build-unity-vr-lab-blind/references/workflow-gates.md', '.agents/skills/build-unity-vr-lab-blind/references/developer-handbooks.md', '.agents/skills/build-unity-vr-lab-blind/references/student-lab-manual.md', '.agents/skills/build-unity-vr-lab-blind/references/mandatory-reuse-matrix.md', '.agents/skills/build-unity-vr-lab-blind/builder-workflow.md', 'Policies/reuse-policy.md', 'Policies/reuse-allowlist.json', 'README_USER.md', 'AGENTS.md'))
CLOSURE_WORKFLOW_ADDITIONS = frozenset(('Tools/labflow/test_workflow_closure.py', 'ReusableFoundation/Gate5MinimalSlice/Source/Editor/EmVrRoomLighting.cs', 'ReusableFoundation/Gate5MinimalSlice/Source/Tests/LightingEditMode/EMVR.ReusableFoundation.Lighting.Tests.asmdef', 'ReusableFoundation/Gate5MinimalSlice/Source/Tests/LightingEditMode/EmVrRoomLightingTests.cs'))
PROTECTED_MAINTENANCE_PROFILES[CLOSURE_WORKFLOW_PROFILE] = (5, CLOSURE_WORKFLOW_PATHS)




REVIEW_WORKFLOW_PROFILE = "gate5_review_recovery_portability_v1"
REVIEW_WORKFLOW_PATHS = frozenset(('Tools/labflow/test_labflow.py', 'Tools/labflow/labflow.py', 'Tools/labflow/test_workflow_closure.py', 'Tools/labflow/test_project_integrity.py', '.agents/skills/build-unity-vr-lab-blind/scripts/verify_builder_pack.ps1', '.agents/skills/build-unity-vr-lab-blind/scripts/materialize_gate5_foundation.py', '.agents/skills/build-unity-vr-lab-blind/references/workflow-gates.md', '.agents/skills/build-unity-vr-lab-blind/references/developer-handbooks.md', '.agents/skills/build-unity-vr-lab-blind/builder-workflow.md', 'AGENTS.md', 'README_USER.md', 'Policies/reuse-policy.md', 'Policies/reuse-allowlist.json', 'ReusableFoundation/Gate5MinimalSlice/README.md', 'ReusableFoundation/Gate5MinimalSlice/manifest.json', 'ReusableFoundation/Gate5MinimalSlice/Source/Editor/EmVrRoomLighting.cs', 'ReusableFoundation/Gate5MinimalSlice/Source/Tests/LightingEditMode/EmVrRoomLightingTests.cs'))
REVIEW_WORKFLOW_ADDITIONS = frozenset(('Tools/labflow/test_project_integrity.py',))
PROTECTED_MAINTENANCE_PROFILES[REVIEW_WORKFLOW_PROFILE] = (5, REVIEW_WORKFLOW_PATHS)


AUDIT_MANUAL_PROFILE = "gate5_handbook_review_consistency_v1"
AUDIT_MANUAL_PATHS = frozenset(('Tools/labflow/labflow.py', 'Tools/labflow/handbooks.py', 'Tools/labflow/test_handbooks.py', '.agents/skills/build-unity-vr-lab-blind/references/workflow-gates.md', '.agents/skills/build-unity-vr-lab-blind/references/developer-handbooks.md', '.agents/skills/build-unity-vr-lab-blind/scripts/verify_builder_pack.ps1', 'Tools/labflow/test_project_integrity.py'))
PROTECTED_MAINTENANCE_PROFILES[AUDIT_MANUAL_PROFILE] = (5, AUDIT_MANUAL_PATHS)

SOURCE_REFERENCE_SCHEMA = "1.0.0"
SOURCE_REFERENCE_CATALOG = "Policies/reuse-source-references.json"
REQUIRED_SOURCE_REFERENCE_IDS = (
    "common_package",
    "gate5_foundation",
    "approved_assets",
    "mandatory_room",
    "xr_interaction_setup",
    "xr_device_simulator",
    "conditional_reusable_code_archive",
)
WORKFLOW_MODES = ("blind-rebuild", "integrated-development")
REBUILD_WORKSPACE_PREFIX = "EMVR_Blind_Rebuild_"
MASTER_PACK_DIRECTORY_NAME = "EMVR_Blind_BuilderPack"
WORKSPACE_MARKER_SCHEMA = "1.2.0"
PROTECTED_BASELINE_ROOTS = (
    ".gitattributes",
    ".gitignore",
    "AGENTS.md",
    "README.md",
    "README_USER.md",
    ".agents",
    "Policies",
    "Tools",
    "LocalPackages",
    "UnityProject/LocalPackages",
    "OptionalIntegrations",
    "ReusableFoundation",
    "ApprovedAssets",
    "KnowledgeBase",
    "LabSpecs/templates",
    "UnityProject/Packages",
    "UnityProject/ProjectSettings",
    "UnityProject/Assets/ApprovedReuse",
    "UnityProject/Assets/Plugins",
    "UnityProject/Assets/XR",
    "UnityProject/Assets/XRI",
    "UnityProject/Assets/.gitkeep",
    "UnityProject/Assets/ApprovedReuse.meta",
    "UnityProject/Assets/Editor.meta",
    "UnityProject/Assets/Generated.meta",
    "UnityProject/Assets/Plugins.meta",
    "UnityProject/Assets/Scenes.meta",
    "UnityProject/Assets/Scripts.meta",
    "UnityProject/Assets/Tests.meta",
    "UnityProject/Assets/XR.meta",
    "UnityProject/Assets/XRI.meta",
)
GATE_NAMES = {
    0: "Boundary verified",
    1: "Brief confirmed",
    2: "Contracts ready",
    3: "Design approved",
    4: "Scaffold ready",
    5: "Reusable foundation and domain slice validated",
    6: "Unity scene validated and user accepted",
    8: "Generate and verify Lab Manual after user acceptance (8A manuals, 8B project handbook)",
}

GATE_SEQUENCE = tuple(GATE_NAMES)
WORKFLOW_MODEL = "compact_gates_v1"

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8")


def default_evidence() -> dict[str, Any]:
    return {
        "boundary_verifier": "pending",
        "scaffold_compile": "pending",
        "gate5_foundation": "pending",
        "domain_slice": "pending",
        "domain_compile": "pending",
        "compile": "pending",
        "scene_built": "pending",
        "playtest": "pending",
        "notes": [],
    }


def ensure_evidence(state: dict[str, Any]) -> dict[str, Any]:
    evidence = state.setdefault("evidence", {})
    for key, value in default_evidence().items():
        if key not in evidence:
            evidence[key] = [] if key == "notes" else value
    return evidence


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def write_text(path: Path, content: str, force: bool = False) -> None:
    path = Path(native_path(path))
    path.parent.mkdir(parents=True, exist_ok=True)
    if not force:
        try:
            stream = path.open("x", encoding="utf-8", newline="\n")
        except FileExistsError as error:
            raise RuntimeError(f"Refusing to overwrite existing file: {path}") from error
        try:
            with stream:
                stream.write(content)
        except BaseException:
            path.unlink(missing_ok=True)
            raise
        return

    # A failed save must leave the previous approvals and evidence readable.
    staging = tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", newline="\n", prefix=".labflow-",
                                          suffix=".tmp", dir=path.parent, delete=False)
    try:
        with staging:
            staging.write(content)
        os.replace(staging.name, path)
    finally:
        Path(staging.name).unlink(missing_ok=True)


def write_json(path: Path, payload: dict[str, Any], force: bool = False) -> None:
    write_text(path, json.dumps(payload, ensure_ascii=False, indent=2) + "\n", force)


def read_json(path: Path) -> dict[str, Any]:
    try:
        return json.loads(path.read_text(encoding="utf-8-sig"))
    except json.JSONDecodeError as error:
        raise RuntimeError(f"Invalid JSON in {path}: {error}") from error


def native_path(path: Path) -> str:
    """Return an absolute OS path that bypasses legacy MAX_PATH on Windows."""
    absolute = os.path.abspath(os.fspath(path))
    if os.name != "nt" or absolute.startswith("\\\\?\\"):
        return absolute
    if absolute.startswith("\\\\"):
        return "\\\\?\\UNC\\" + absolute[2:]
    return "\\\\?\\" + absolute


def fs_exists(path: Path) -> bool:
    return os.path.exists(native_path(path))


def fs_is_file(path: Path) -> bool:
    return os.path.isfile(native_path(path))


def iter_files(path: Path):
    if not fs_exists(path):
        return
    scan_root = Path(native_path(path))
    for directory, _subdirectories, files in os.walk(scan_root):
        # Scan with long-path support but keep the path form supplied by the caller.
        display_directory = path / Path(directory).relative_to(scan_root)
        for file_name in files:
            yield display_directory / file_name


def validate_workspace_mode(root: Path, lab_id: str, workflow_mode: str) -> None:
    if workflow_mode not in WORKFLOW_MODES:
        raise RuntimeError(
            "workflow mode must be blind-rebuild or integrated-development"
        )
    if workflow_mode == "integrated-development":
        return

    marker_path = root / ".emvr-workspace.json"
    expected_name = f"{REBUILD_WORKSPACE_PREFIX}{lab_id}"
    if root.name != expected_name:
        raise RuntimeError(
            "Blind rebuilds must run in the fixed internal workspace "
            f"RebuildWorkspaces/{expected_name}; current directory is {root.name}. "
            "The rebuilding Agent must create it from the master Builder Pack with "
            f"`powershell -ExecutionPolicy Bypass -File Tools/create_blind_run_pack.ps1 -LabId {lab_id}`."
        )
    if (
        root.parent.name != "RebuildWorkspaces"
        or root.parent.parent.name != MASTER_PACK_DIRECTORY_NAME
        or not marker_path.is_file()
    ):
        raise RuntimeError(
            "Blind rebuild workspace marker/parent is missing. The rebuilding "
            "Agent must use the fixed create_blind_run_pack.ps1 command from "
            "the master Builder Pack; do not delegate it to the User."
        )
    marker = read_json(marker_path)
    if (
        marker.get("schema_version") != WORKSPACE_MARKER_SCHEMA
        or marker.get("workflow_mode") != "blind-rebuild"
        or marker.get("lab_id") != lab_id
        or marker.get("required_master_directory_name") != MASTER_PACK_DIRECTORY_NAME
        or marker.get("required_directory_name") != expected_name
        or marker.get("reference_base") != "builder_pack_root"
        or marker.get("path_format") != "repository_relative_posix"
        or marker.get("absolute_paths_persisted") is not False
    ):
        raise RuntimeError("Blind rebuild workspace marker does not match the requested Lab ID.")


def file_sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with open(native_path(path), "rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest().upper()


def directory_digest(path: Path) -> str:
    digest = hashlib.sha256()
    if not path.exists():
        return digest.hexdigest().upper()
    lines = []
    files = [item for item in path.rglob("*") if item.is_file()]
    for file_path in sorted(files, key=lambda item: item.relative_to(path).as_posix()):
        relative = file_path.relative_to(path).as_posix()
        lines.append(f"{relative}\t{file_sha256(file_path)}")
    digest.update("\n".join(lines).encode("utf-8"))
    return digest.hexdigest().upper()


def source_reference_relative_path(lab_id: str) -> Path:
    return Path("LabSpecs") / lab_id / "source-references.json"


def portable_repository_path_error(value: Any, label: str) -> str | None:
    if not isinstance(value, str) or not value.strip():
        return f"{label} must be a non-empty repository-relative path."
    if value != value.strip() or "\\" in value:
        return f"{label} must use normalized repository-relative POSIX syntax: {value!r}"
    if value.startswith(("/", "//")) or re.match(r"^[A-Za-z]:", value):
        return f"{label} must not contain an absolute path: {value}"
    parts = PurePosixPath(value).parts
    if not parts or any(part in ("", ".", "..") for part in parts):
        return f"{label} must not contain empty, dot, or parent traversal segments: {value}"
    if PurePosixPath(value).as_posix() != value:
        return f"{label} is not a normalized repository-relative POSIX path: {value}"
    return None


def source_catalog_errors(root: Path, catalog: dict[str, Any]) -> list[str]:
    errors: list[str] = []
    if catalog.get("schema_version") != SOURCE_REFERENCE_SCHEMA:
        errors.append("Reusable source-reference catalog schema is unsupported.")
    if catalog.get("reference_base") != "builder_pack_root":
        errors.append("Reusable source references must resolve from builder_pack_root.")
    if catalog.get("path_format") != "repository_relative_posix":
        errors.append("Reusable source references must use repository_relative_posix paths.")
    if catalog.get("absolute_paths_persisted") is not False:
        errors.append("Reusable source references must forbid persisted absolute paths.")
    if catalog.get("source_access") != "read_only":
        errors.append("Reusable source-reference catalog must keep source_access read_only.")

    sources = catalog.get("sources")
    if not isinstance(sources, list) or not sources:
        return errors + ["Reusable source-reference catalog contains no sources."]
    source_ids: list[str] = []
    root_resolved = root.resolve()
    for index, source in enumerate(sources):
        label = f"source[{index}]"
        if not isinstance(source, dict):
            errors.append(f"{label} must be an object.")
            continue
        source_id = source.get("source_id")
        if not isinstance(source_id, str) or not source_id:
            errors.append(f"{label} has no source_id.")
        else:
            source_ids.append(source_id)
        if source.get("access") != "read_only":
            errors.append(f"{label} ({source_id}) must remain read_only.")
        if not isinstance(source.get("transfer_mode"), str) or not source.get("transfer_mode"):
            errors.append(f"{label} ({source_id}) has no transfer_mode.")

        source_path = source.get("path")
        path_error = portable_repository_path_error(source_path, f"{label}.path")
        if path_error:
            errors.append(path_error)
        else:
            target = (root / Path(*PurePosixPath(source_path).parts)).resolve()
            if target != root_resolved and root_resolved not in target.parents:
                errors.append(f"{label}.path escapes the Builder Pack: {source_path}")
            elif source.get("source_kind") == "file" and not target.is_file():
                errors.append(f"Reusable source file is missing: {source_path}")
            elif source.get("source_kind") == "directory" and not target.is_dir():
                errors.append(f"Reusable source directory is missing: {source_path}")
            elif source.get("source_kind") not in ("file", "directory"):
                errors.append(f"{label} ({source_id}) has an invalid source_kind.")

        for key in ("tool", "integrity_reference"):
            if key not in source:
                continue
            referenced = source.get(key)
            reference_error = portable_repository_path_error(
                referenced, f"{label}.{key}"
            )
            if reference_error:
                errors.append(reference_error)
                continue
            referenced_path = (
                root / Path(*PurePosixPath(str(referenced)).parts)
            ).resolve()
            if referenced_path != root_resolved and root_resolved not in referenced_path.parents:
                errors.append(f"{label}.{key} escapes the Builder Pack: {referenced}")
            elif not referenced_path.is_file():
                errors.append(f"Referenced source-control file is missing: {referenced}")

    duplicates = sorted({item for item in source_ids if source_ids.count(item) > 1})
    if duplicates:
        errors.append("Reusable source-reference catalog has duplicate IDs: " + ", ".join(duplicates))
    missing_ids = sorted(set(REQUIRED_SOURCE_REFERENCE_IDS) - set(source_ids))
    if missing_ids:
        errors.append("Reusable source-reference catalog is missing required IDs: " + ", ".join(missing_ids))
    return errors


def load_source_reference_catalog(root: Path) -> tuple[Path, dict[str, Any]]:
    catalog_path = root / SOURCE_REFERENCE_CATALOG
    if not catalog_path.is_file():
        raise RuntimeError(
            f"Reusable source-reference catalog is missing: {SOURCE_REFERENCE_CATALOG}"
        )
    catalog = read_json(catalog_path)
    errors = source_catalog_errors(root, catalog)
    if errors:
        raise RuntimeError("Reusable source-reference catalog is invalid:\n- " + "\n- ".join(errors))
    return catalog_path, catalog


def source_reference_payload(root: Path, lab_id: str) -> dict[str, Any]:
    catalog_path, catalog = load_source_reference_catalog(root)
    return {
        "schema_version": SOURCE_REFERENCE_SCHEMA,
        "lab_id": lab_id,
        "catalog_path": SOURCE_REFERENCE_CATALOG,
        "catalog_sha256": file_sha256(catalog_path),
        "reference_base": "builder_pack_root",
        "path_format": "repository_relative_posix",
        "absolute_paths_persisted": False,
        "source_access": "read_only",
        "runtime_resolution": (
            "Resolve each source path against the current Builder Pack root; "
            "never persist a machine-specific absolute path."
        ),
        "integrity_enforcement": list(catalog.get("integrity_enforcement", [])),
        "sources": catalog["sources"],
    }


def ensure_source_reference_manifest(root: Path, lab_id: str) -> dict[str, Any]:
    relative = source_reference_relative_path(lab_id)
    path = root / relative
    expected = source_reference_payload(root, lab_id)
    if path.exists():
        if read_json(path) != expected:
            raise RuntimeError(
                "Existing per-Lab source-reference manifest differs from the current "
                f"read-only catalog: {relative.as_posix()}"
            )
    else:
        write_json(path, expected)
    return {
        "path": relative.as_posix(),
        "sha256": file_sha256(path),
        "catalog_path": SOURCE_REFERENCE_CATALOG,
        "catalog_sha256": expected["catalog_sha256"],
        "reference_base": "builder_pack_root",
        "path_format": "repository_relative_posix",
        "source_access": "read_only",
    }


def source_reference_errors(root: Path, state: dict[str, Any]) -> list[str]:
    if state.get("schema_version") != CURRENT_STATE_SCHEMA:
        return []
    lab_id = str(state.get("lab_id", ""))
    expected_relative = source_reference_relative_path(lab_id).as_posix()
    metadata = state.get("source_references")
    if not isinstance(metadata, dict):
        return ["Workflow state does not contain the immutable reusable source-reference binding."]
    if metadata.get("path") != expected_relative:
        return ["Workflow state points to an unexpected reusable source-reference manifest."]
    manifest_path = root / expected_relative
    if not manifest_path.is_file():
        return [f"Reusable source-reference manifest is missing: {expected_relative}"]
    errors: list[str] = []
    if file_sha256(manifest_path) != metadata.get("sha256"):
        errors.append("Per-Lab reusable source-reference manifest changed after creation.")
    try:
        actual = read_json(manifest_path)
        expected = source_reference_payload(root, lab_id)
    except RuntimeError as error:
        return errors + [str(error)]
    if actual != expected:
        errors.append(
            "Per-Lab reusable source references differ from the protected repository-relative catalog."
        )
    if metadata.get("catalog_path") != SOURCE_REFERENCE_CATALOG:
        errors.append("Workflow state uses an unexpected source-reference catalog path.")
    if metadata.get("catalog_sha256") != expected.get("catalog_sha256"):
        errors.append("Workflow state source-reference catalog hash does not match the current catalog.")
    if metadata.get("reference_base") != "builder_pack_root":
        errors.append("Workflow state source-reference base must be builder_pack_root.")
    if metadata.get("path_format") != "repository_relative_posix":
        errors.append("Workflow state source-reference paths are not repository-relative POSIX paths.")
    if metadata.get("source_access") != "read_only":
        errors.append("Workflow state does not preserve read-only reusable source access.")
    return errors


def resolved_source_references(root: Path, state: dict[str, Any]) -> dict[str, Any]:
    errors = source_reference_errors(root, state)
    if errors:
        raise RuntimeError("Reusable source-reference validation failed:\n- " + "\n- ".join(errors))
    manifest = read_json(root / state["source_references"]["path"])
    return {
        "lab_id": state["lab_id"],
        "manifest": state["source_references"]["path"],
        "reference_base": "builder_pack_root",
        "resolved_builder_pack_root": str(root.resolve()),
        "absolute_paths_persisted": False,
        "sources": [
            {
                "source_id": source["source_id"],
                "repository_relative_path": source["path"],
                "resolved_runtime_path": str(
                    (root / Path(*PurePosixPath(source["path"]).parts)).resolve()
                ),
                "access": source["access"],
                "transfer_mode": source["transfer_mode"],
            }
            for source in manifest["sources"]
        ],
    }


def protected_baseline_relative_path(lab_id: str) -> Path:
    return Path("BuildEvidence") / lab_id / "gate0-protected-baseline.json"


def repair_tools():
    # Also used by the current dispatcher when validating a previously frozen pack.
    import importlib.util
    spec = importlib.util.spec_from_file_location("emvr_shared_repairs", Path(__file__).with_name("shared_repairs.py"))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def shared_changes(root: Path, lab_id: str):
    folder = root / "BuildEvidence" / lab_id / "shared-repairs"
    if not fs_exists(folder):
        return {}
    if fs_exists(folder / ".pending"):
        raise ValueError("Pending shared implementation repair: finish the retest before gate approval.")
    return {item["path"]: item for record in repair_tools().verified_repairs(root, lab_id) for item in record["files"]}


def protected_baseline_exclusions(lab_id: str) -> tuple[str, ...]:
    # Blocker recovery owns this one current-run lesson. It must not invalidate
    # the run baseline, while all pre-existing and cross-Lab lessons stay frozen.
    return (f"KnowledgeBase/rebuild-lessons/{lab_id}.md",)


def is_protected_baseline_excluded(relative: str, exclusions: set[str]) -> bool:
    parts = Path(relative).parts
    return (
        relative in exclusions
        or "__pycache__" in parts
        or relative.endswith((".pyc", ".pyo"))
    )


def collect_protected_files(
    root: Path,
    scope_roots: tuple[str, ...] | list[str],
    exclusions: tuple[str, ...] | list[str],
    known_files: dict[str, dict[str, Any]] | None = None,
) -> dict[str, Any]:
    excluded = set(exclusions)
    files: dict[str, dict[str, Any]] = {}
    present_roots: list[str] = []
    missing_roots: list[str] = []
    for scope in scope_roots:
        target = root / scope
        if not fs_exists(target):
            missing_roots.append(scope)
            continue
        present_roots.append(scope)
        candidates = [target] if fs_is_file(target) else list(iter_files(target))
        for candidate in candidates:
            relative = candidate.relative_to(root).as_posix()
            if is_protected_baseline_excluded(relative, excluded):
                continue
            stat = os.stat(native_path(candidate))
            known = (known_files or {}).get(relative, {})
            if (
                known.get("size") == stat.st_size
                and known.get("mtime_ns") == stat.st_mtime_ns
                and isinstance(known.get("sha256"), str)
            ):
                digest = known["sha256"]
            else:
                digest = file_sha256(candidate)
            files[relative] = {
                "size": stat.st_size,
                "mtime_ns": stat.st_mtime_ns,
                "sha256": digest,
            }
    return {
        "present_roots": sorted(present_roots),
        "missing_roots": sorted(missing_roots),
        "files": {key: files[key] for key in sorted(files)},
    }


def protected_maintenance_relative_path(lab_id: str, sequence: int) -> Path:
    return Path("BuildEvidence") / lab_id / "protected-maintenance" / f"{sequence:04d}.json"


def maintained_protected_files(
    root: Path, state: dict[str, Any], baseline_files: dict[str, Any]
) -> tuple[dict[str, Any], list[str]]:
    """Verify maintainer-issued receipts; never discover or accept drift itself.

    Issuance is deliberately absent from the Builder CLI. Receipts and their
    state registrations are maintainer-owned, like the original baseline lock.
    """
    effective = dict(baseline_files)
    registrations = state.get("protected_maintenance", [])
    if not isinstance(registrations, list):
        return effective, ["Protected maintenance registrations must be a list."]
    lab_id = state.get("lab_id")
    baseline_sha256 = state.get("protected_baseline", {}).get("sha256")
    previous_sha256 = baseline_sha256
    for sequence, metadata in enumerate(registrations, 1):
        label = f"Protected maintenance receipt {sequence}"
        relative = protected_maintenance_relative_path(lab_id, sequence).as_posix()
        if not isinstance(metadata, dict) or metadata.get("path") != relative:
            return effective, [f"{label} has an unexpected repository-relative path."]
        path = root / relative
        if not fs_is_file(path) or file_sha256(path) != metadata.get("sha256"):
            return effective, [f"{label} is missing or changed after registration."]
        try:
            receipt = read_json(path)
        except (RuntimeError, OSError) as error:
            return effective, [f"{label}: {error}"]
        if not isinstance(receipt, dict):
            return effective, [f"{label} must be a JSON object."]
        profile = receipt.get("profile")
        if not isinstance(profile, str) or profile not in PROTECTED_MAINTENANCE_PROFILES:
            return effective, [f"{label} has an unknown compatibility profile."]
        applied_gate, allowed_paths = PROTECTED_MAINTENANCE_PROFILES[profile]
        binding = {
            "schema_version": PROTECTED_MAINTENANCE_SCHEMA,
            "profile": profile,
            "lab_id": lab_id,
            "sequence": sequence,
            "baseline_sha256": baseline_sha256,
            "previous_receipt_sha256": previous_sha256,
            "source_references_sha256": state.get("source_references", {}).get("sha256"),
            "applied_at_gate": applied_gate,
        }
        if any(receipt.get(key) != value for key, value in binding.items()):
            return effective, [f"{label} has an invalid Lab/baseline/source/profile/chain binding."]
        for key in ("authorization_note", "reason", "validation_summary", "created_at"):
            if not isinstance(receipt.get(key), str) or not receipt[key].strip():
                return effective, [f"{label} requires {key}."]
        if not re.fullmatch(r"[0-9A-F]{64}", str(receipt.get("reviewed_state_sha256", ""))):
            return effective, [f"{label} requires the reviewed pre-maintenance state SHA-256."]
        changes = receipt.get("changes")
        if not isinstance(changes, list) or not changes:
            return effective, [f"{label} requires explicit file changes."]
        seen: set[str] = set()
        for change in changes:
            if not isinstance(change, dict):
                return effective, [f"{label} has an invalid file change."]
            relative = change.get("path")
            if not isinstance(relative, str) or relative not in allowed_paths:
                return effective, [f"{label} names a file outside the tooling compatibility profile."]
            permitted_additions = {EMVRLABS_ROOM_PROFILE: EMVRLABS_ROOM_ADDITIONS,
                                   LIGHTING_MAINTENANCE_PROFILE: LIGHTING_ADDITIONS,
                                   MANUAL_WORKFLOW_PROFILE: MANUAL_WORKFLOW_ADDITIONS,
                                   HANDBOOK_WORKFLOW_PROFILE: HANDBOOK_WORKFLOW_ADDITIONS,
                                   CLOSURE_WORKFLOW_PROFILE: CLOSURE_WORKFLOW_ADDITIONS,
                                   REVIEW_WORKFLOW_PROFILE: REVIEW_WORKFLOW_ADDITIONS}.get(profile, frozenset())
            addition = relative in permitted_additions and relative not in effective
            if relative in seen or (relative not in effective and not addition):
                return effective, [f"{label} has a duplicate or non-existing protected file: {relative}"]
            seen.add(relative)
            old = effective.get(relative, {"sha256": None, "size": None})
            if addition and ("before_sha256" not in change or "before_size" not in change):
                return effective, [f"{label} requires explicit absent-file metadata: {relative}"]
            if change.get("before_sha256") != old.get("sha256") or change.get("before_size") != old.get("size"):
                return effective, [f"{label} does not match the previous frozen bytes: {relative}"]
            digest, size = change.get("after_sha256"), change.get("after_size")
            if not isinstance(digest, str) or not re.fullmatch(r"[0-9A-F]{64}", digest) or type(size) is not int or size < 0:
                return effective, [f"{label} has invalid replacement metadata: {relative}"]
            if digest == old.get("sha256"):
                return effective, [f"{label} includes a change with identical content: {relative}"]
            effective[relative] = {"sha256": digest, "size": size}
        previous_sha256 = metadata["sha256"]
    return effective, []


def protected_baseline_errors(root: Path, state: dict[str, Any]) -> list[str]:
    lab_id = str(state.get("lab_id", ""))
    metadata = state.get("protected_baseline")
    expected_relative = protected_baseline_relative_path(lab_id).as_posix()
    if not isinstance(metadata, dict):
        return [
            "Gate 0 protected baseline has not been captured. After the release-level "
            f"Builder Boundary passes, run `python Tools/labflow/labflow.py capture-gate0-baseline --lab-id {lab_id}`."
        ]
    if metadata.get("path") != expected_relative:
        return ["Workflow state points to an unexpected Gate 0 protected-baseline path."]
    baseline_path = root / expected_relative
    if not fs_is_file(baseline_path):
        return [f"Gate 0 protected baseline is missing: {expected_relative}"]
    if file_sha256(baseline_path) != metadata.get("sha256"):
        return ["Gate 0 protected-baseline file was changed after capture."]
    try:
        baseline = read_json(baseline_path)
    except RuntimeError as error:
        return [str(error)]
    if baseline.get("schema_version") != PROTECTED_BASELINE_SCHEMA:
        return ["Gate 0 protected-baseline schema is unsupported; do not regenerate it mid-run."]
    if baseline.get("lab_id") != lab_id:
        return ["Gate 0 protected baseline belongs to a different Lab ID."]
    if baseline.get("scope_roots") != list(PROTECTED_BASELINE_ROOTS):
        return ["Gate 0 protected-baseline scope differs from the current workflow definition."]
    expected_exclusions = list(protected_baseline_exclusions(lab_id))
    if baseline.get("excluded_paths") != expected_exclusions:
        return ["Gate 0 protected-baseline exclusions differ from the current workflow definition."]

    baseline_files = baseline.get("files", {})
    if not isinstance(baseline_files, dict):
        return ["Gate 0 protected baseline has an invalid files table."]
    if baseline.get("file_count") != len(baseline_files):
        return ["Gate 0 protected baseline file_count does not match its files table."]
    expected_files, maintenance_errors = maintained_protected_files(root, state, baseline_files)
    if maintenance_errors:
        return maintenance_errors
    try:
        repairs = shared_changes(root, lab_id)
    except (ValueError, OSError) as error:
        return [str(error)]
    for relative, change in repairs.items():
        if relative.startswith("UnityProject/LocalPackages/"):
            mirror = relative.removeprefix("UnityProject/")
            if (relative not in expected_files or mirror not in expected_files
                    or expected_files[relative]["sha256"] != expected_files[mirror]["sha256"]):
                return [f"Shared implementation does not match its original Gate 0 package: {relative}"]
            expected_files[relative] = {"sha256": change["after_sha256"].upper(),
                                        "size": os.stat(native_path(root / relative)).st_size}
    # Verify bytes even if size/mtime match. An approved replacement is a new
    # exact hash expectation, never an exclusion from subsequent checks.
    current = collect_protected_files(
        root, PROTECTED_BASELINE_ROOTS, expected_exclusions
    )
    errors: list[str] = []
    # Git stores Plugins.meta but cannot store its empty sibling directory.
    # Unity recreates it on import. All file bytes and other roots stay protected.
    plugins = "UnityProject/Assets/Plugins"
    folder = Path(native_path(root / plugins))
    if (plugins in baseline.get("missing_roots", []) and plugins in current["present_roots"]
            and plugins + ".meta" in baseline_files and folder.is_dir()
            and not folder.is_symlink()
            and not (getattr(folder.lstat(), "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT)
            and not any(folder.iterdir())):
        current["present_roots"].remove(plugins)
        current["missing_roots"] = sorted([*current["missing_roots"], plugins])
    if current["present_roots"] != baseline.get("present_roots"):
        errors.append("Protected root presence changed after Gate 0 capture.")
    if current["missing_roots"] != baseline.get("missing_roots"):
        errors.append("Protected missing-root set changed after Gate 0 capture.")
    current_files = current["files"]
    for relative in sorted(set(expected_files) - set(current_files)):
        errors.append(f"Protected file was removed after Gate 0: {relative}")
    for relative in sorted(set(current_files) - set(expected_files)):
        errors.append(f"Protected file was added after Gate 0: {relative}")
    for relative in sorted(set(expected_files) & set(current_files)):
        baseline_entry = expected_files[relative]
        current_entry = current_files[relative]
        if (
            baseline_entry.get("size") != current_entry.get("size")
            or baseline_entry.get("sha256") != current_entry.get("sha256")
        ):
            errors.append(f"Protected file changed after Gate 0: {relative}")
    return errors


def capture_gate0_protected_baseline(
    root: Path, lab_id: str, state: dict[str, Any]
) -> Path:
    if current_gate(state) != 0:
        raise RuntimeError("The protected baseline may be captured only during Gate 0.")
    if state.get("protected_baseline") is not None:
        raise RuntimeError("Gate 0 protected baseline is already registered and cannot be replaced.")
    evidence = ensure_evidence(state)
    if evidence.get("boundary_verifier") != "passed":
        raise RuntimeError("Record a passed release-level Builder Boundary check before baseline capture.")
    reference_errors = source_reference_errors(root, state)
    if reference_errors:
        raise RuntimeError(
            "Reusable source references are invalid; Gate 0 cannot freeze them:\n- "
            + "\n- ".join(reference_errors)
        )
    release_errors = foundation_errors(root)
    if release_errors:
        raise RuntimeError(
            "Release-level Builder Boundary/foundation checks failed; Gate 0 cannot freeze a bad pack:\n- "
            + "\n- ".join(release_errors)
        )
    relative = protected_baseline_relative_path(lab_id)
    path = root / relative
    if fs_exists(path):
        raise RuntimeError(f"Refusing to overwrite existing Gate 0 baseline: {relative.as_posix()}")
    exclusions = protected_baseline_exclusions(lab_id)
    snapshot = collect_protected_files(root, PROTECTED_BASELINE_ROOTS, exclusions)
    payload = {
        "schema_version": PROTECTED_BASELINE_SCHEMA,
        "lab_id": lab_id,
        "captured_at": utc_now(),
        "state_schema": CURRENT_STATE_SCHEMA,
        "scope_roots": list(PROTECTED_BASELINE_ROOTS),
        "excluded_paths": list(exclusions),
        "present_roots": snapshot["present_roots"],
        "missing_roots": snapshot["missing_roots"],
        "file_count": len(snapshot["files"]),
        "files": snapshot["files"],
    }
    content = json.dumps(payload, ensure_ascii=False, indent=2) + "\n"
    # Only the writer that acquired this new baseline may roll it back.
    write_text(path, content)
    try:
        state["protected_baseline"] = {
            "path": relative.as_posix(),
            "sha256": file_sha256(path),
            "captured_at": payload["captured_at"],
            "file_count": payload["file_count"],
        }
        save_state(root, lab_id, state)
    except Exception:
        if fs_is_file(path):
            os.remove(native_path(path))
        state["protected_baseline"] = None
        raise
    return path


def mandatory_approved_assets(root: Path) -> list[str]:
    policy_path = root / "Policies" / "reuse-allowlist.json"
    if policy_path.exists():
        policy = read_json(policy_path)
        configured = policy.get("mandatory_assets", [])
        if isinstance(configured, list) and configured:
            return [str(item) for item in configured]
    return [
        "ApprovedAssets/EMVRRoom/Prefabs/Room_Big_Part_01.prefab"
    ]


def approved_room_asset_errors(root: Path) -> list[str]:
    room = root / "ApprovedAssets" / "EMVRRoom" / "Prefabs" / "Room_Big_Part_01.prefab"
    if not room.exists():
        return []
    text = room.read_text(encoding="utf-8-sig")
    errors: list[str] = []
    for geometry in ("Floor", "Wall", "Roof"):
        if re.search(rf"^\s*m_Name:\s*.*{geometry}", text, flags=re.MULTILINE) is None:
            errors.append(f"Mandatory EMVR room has no {geometry} geometry: {room.relative_to(root)}")
    renderer_count = len(re.findall(r"^MeshRenderer:$", text, flags=re.MULTILINE))
    if renderer_count < 6:
        errors.append(
            "Mandatory EMVR room is not a complete room shell; "
            f"expected at least 6 MeshRenderers but found {renderer_count}."
        )
    if "ApprovedAssets/EMVRRoom/Prefabs/Room_Big_Part_02.prefab" in mandatory_approved_assets(root):
        recipe_path = root / "Policies/emvr-room-assembly.json"
        if not recipe_path.is_file():
            return errors + ["The approved EMVRLABS room assembly recipe is missing."]
        recipe = read_json(recipe_path)
        inventory = read_json(root / "Policies/pack-inventory.json")
        frozen = inventory.get("sections", {}).get("EMVRRoomAssembly", {})
        if frozen.get("path") != "Policies/emvr-room-assembly.json" or frozen.get("sha256") != file_sha256(recipe_path):
            errors.append("The EMVRLABS room assembly differs from the frozen release recipe.")
        modules = recipe.get("modules", [])
        expected_parts = [1, 2, 3, 2, 1]
        if (recipe.get("schema_version") != "1.0.0" or recipe.get("layout_revision") != "emvrlabs-room-v1"
                or recipe.get("reference_base") != "builder_pack_root" or recipe.get("path_format") != "repository_relative_posix"
                or recipe.get("width") != 15 or recipe.get("depth") != 18
                or not isinstance(modules, list) or len(modules) != 5):
            return errors + ["The EMVRLABS room must use the reviewed five-module 15 x 18 m assembly."]
        for index, part in enumerate(expected_parts):
            module = modules[index]
            relative = f"ApprovedAssets/EMVRRoom/Prefabs/Room_Big_Part_{part:02}.prefab"
            if not isinstance(module, dict) or module.get("prefab") != relative:
                errors.append("The EMVRLABS room recipe has an unexpected module source.")
                continue
            meta = root / (relative + ".meta")
            if not meta.is_file() or f"guid: {module.get('guid')}" not in meta.read_text(encoding="utf-8-sig"):
                errors.append("The EMVRLABS room module GUID does not match its approved asset.")
    return errors


def room_lighting_profile_errors(root: Path) -> list[str]:
    profile_path = root / "Policies/emvr-room-lighting.json"
    required = "ApprovedAssets/EMVRRoom/Lighting/RoomLighting.lighting" in mandatory_approved_assets(root)
    if not profile_path.is_file():
        return ["The immutable full room lighting profile is missing."] if required else []
    profile = read_json(profile_path)
    frozen = read_json(root / "Policies/pack-inventory.json").get("sections", {}).get("EMVRRoomLighting", {})
    if (frozen.get("path") != "Policies/emvr-room-lighting.json"
            or frozen.get("sha256") != file_sha256(profile_path)):
        return ["The full room lighting defaults differ from the frozen release."]
    errors = []
    if (profile.get("access") != "read_only" or profile.get("reference_base") != "builder_pack_root"
            or profile.get("path_format") != "repository_relative_posix"):
        errors.append("Full room lighting must remain read-only with repository-relative POSIX references.")
    files = profile.get("source_files", [])
    if {entry.get("path") for entry in files} != set(LIGHTING_ADDITIONS) - {"Policies/emvr-room-lighting.json"}:
        errors.append("Full room lighting requires all four frozen source/archive files.")
    for entry in files:
        relative = entry.get("path")
        if relative not in LIGHTING_ADDITIONS:
            errors.append("Lighting source reference is outside the frozen bundle.")
            continue
        path = root / relative
        if not path.is_file() or file_sha256(path) != entry.get("sha256") or path.stat().st_size != entry.get("size"):
            errors.append(f"Read-only lighting source/archive changed: {relative}.")
        if path.is_file() and path.suffix == ".lighting" and b"\r" in path.read_bytes():
            errors.append("Published RoomLighting must use LF line endings for Unity serialization; maintainer repair required.")
    return errors


def git_byte_preservation_errors(root: Path) -> list[str]:
    """Reject Git content transformations of any frozen file, including overrides."""
    path = root / ".gitattributes"
    if not path.is_file():
        return ["Missing .gitattributes byte-preservation policy."]
    rules = [line.split("#", 1)[0].split() for line in path.read_text(encoding="utf-8-sig").splitlines()]
    rules = [rule for rule in rules if rule]
    if (["*", "-text"] not in rules
            or any(len(rule) < 2 or any(attribute not in ("-text", "binary") for attribute in rule[1:])
                   for rule in rules)):
        return [".gitattributes must preserve '* -text' without content-transforming overrides so frozen hashes survive Git checkout and archives."]
    return []


def foundation_errors(root: Path) -> list[str]:
    errors: list[str] = []
    for maintenance_leak in (
        root / "WORKFLOW_MAINTAINER_GUIDE.md",
        root / "WorkflowMaintenance",
        root / "EMVR_Workflow_Maintenance",
    ):
        if maintenance_leak.exists():
            errors.append(
                "Maintainer-only material leaked into the Builder Pack: "
                f"{maintenance_leak.relative_to(root)}"
            )
    workspace_marker = root / ".emvr-workspace.json"
    if workspace_marker.exists():
        try:
            marker = read_json(workspace_marker)
            marker_lab_id = str(marker.get("lab_id", ""))
            validate_workspace_mode(root, marker_lab_id, str(marker.get("workflow_mode", "")))
        except RuntimeError as error:
            errors.append(f"Invalid rebuild workspace marker/location: {error}")
    for relative in (
        ".gitattributes",
        ".gitignore",
        "Policies/reuse-allowlist.json",
        "Policies/reuse-source-references.json",
        "Policies/gold-exclusions.json",
        "Policies/pack-inventory.json",
        "AGENTS.md",
        "README.md",
        ".agents/skills/build-unity-vr-lab-blind/builder-workflow.md",
        ".agents/skills/build-unity-vr-lab-blind/references/workflow-gates.md",
        ".agents/skills/build-unity-vr-lab-blind/references/foundation-preflight.md",
        ".agents/skills/build-unity-vr-lab-blind/references/mandatory-reuse-matrix.md",
        ".agents/skills/build-unity-vr-lab-blind/references/unity-beginner-handoff.md",
        "Tools/labflow/labflow.py",
        "Tools/create_blind_run_pack.ps1",
        "KnowledgeBase/rebuild-lessons/README.md",
        "KnowledgeBase/rebuild-lessons/build-experience/README.md",
        "ReusableFoundation/Gate5MinimalSlice/manifest.json",
        "ReusableFoundation/Gate5MinimalSlice/Source/Runtime/EmVrGate5FoundationHarness.cs",
        ".agents/skills/build-unity-vr-lab-blind/scripts/import_approved_asset_closure.py",
        ".agents/skills/build-unity-vr-lab-blind/scripts/materialize_gate5_foundation.py",
        ".agents/skills/build-unity-vr-lab-blind/scripts/verify_builder_pack.ps1",
    ):
        if not (root / relative).exists():
            errors.append(f"Required Builder foundation item is missing: {relative}")

    source_catalog_path = root / SOURCE_REFERENCE_CATALOG
    if source_catalog_path.is_file():
        try:
            errors.extend(source_catalog_errors(root, read_json(source_catalog_path)))
        except RuntimeError as error:
            errors.append(str(error))

    errors.extend(git_byte_preservation_errors(root))

    if (root / "KnowledgeBase" / "EMVR-Agent-Knowledge").exists():
        errors.append("Unsafe legacy Agent knowledge bundle was not moved to the restricted archive")
    if (root / "KnowledgeBase" / "EMVR-Agent-Knowledge" / "summary").exists():
        errors.append("Old Lab-specific summaries were not moved to the restricted archive")
    if list((root / "LabInterfaceContracts").glob("*.example.json")):
        errors.append("Legacy example contracts remain in the active contract directory")
    restricted_archive = root / "KnowledgeBase" / "legacy-lab-specific-summaries"
    if restricted_archive.exists() and not (restricted_archive / "README.md").exists():
        errors.append("Restricted legacy archive exists without its boundary README")

    errors.extend(gate5_foundation_source_errors(root))

    manifest_path = root / "UnityProject" / "Packages" / "manifest.json"
    lock_path = manifest_path.parent / "packages-lock.json"
    if not manifest_path.exists() or not lock_path.exists():
        errors.append("Unity manifest.json or packages-lock.json is missing.")
        return errors

    manifest = read_json(manifest_path)
    lock = read_json(lock_path)
    dependencies = manifest.get("dependencies", {})
    locked_dependencies = lock.get("dependencies", {})
    for package_name, version in dependencies.items():
        if not isinstance(version, str) or not version.lower().startswith("file:"):
            continue
        resolved = (manifest_path.parent / version[5:]).resolve()
        if not (resolved / "package.json").exists():
            errors.append(f"{package_name} does not resolve to package.json: {version} -> {resolved}")
        locked = locked_dependencies.get(package_name, {})
        if locked.get("version") != version:
            errors.append(f"{package_name} differs between manifest.json and packages-lock.json")

    common_value = dependencies.get("com.emvr.lab-common")
    expected_common = (root / "UnityProject" / "LocalPackages" / "com.emvr.lab-common").resolve()
    if common_value != "file:../LocalPackages/com.emvr.lab-common":
        errors.append("com.emvr.lab-common must use file:../LocalPackages/com.emvr.lab-common")
    elif (manifest_path.parent / common_value[5:]).resolve() != expected_common:
        errors.append("com.emvr.lab-common does not resolve to UnityProject/LocalPackages")

    if "com.ivanmurzak.unity.mcp" in dependencies:
        errors.append("Unity MCP is disabled but remains in manifest.json")
    settings = root / "UnityProject" / "ProjectSettings" / "ProjectSettings.asset"
    if settings.exists() and "UNITY_MCP_READY" in settings.read_text(encoding="utf-8-sig"):
        errors.append("UNITY_MCP_READY is present while Unity MCP is disabled")
    if (root / "UnityProject" / "Assets" / "Plugins" / "NuGet").exists():
        errors.append("MCP NuGet DLLs remain in UnityProject/Assets while MCP is disabled")

    canonical_common = root / "UnityProject" / "LocalPackages" / "com.emvr.lab-common"
    canonical_package_json = (
        root / "UnityProject" / "LocalPackages" / "com.emvr.lab-common" / "package.json"
    )
    inventory_path = root / "Policies" / "pack-inventory.json"
    if canonical_package_json.exists() and inventory_path.exists():
        inventory_common = canonical_common
        if any((root / "BuildEvidence").glob("*/shared-repairs")):
            try:
                inventory_common = repair_tools().inventory_common(root)
            except (ValueError, OSError) as error:
                errors.append(str(error))
        inventory = read_json(inventory_path)
        common_inventory = inventory.get("sections", {}).get(
            "UnityProject/LocalPackages/com.emvr.lab-common", {}
        )
        expected_hash = common_inventory.get("package_json_sha256")
        if expected_hash and file_sha256(canonical_package_json) != expected_hash:
            errors.append("Canonical Common package.json differs from the frozen inventory")
        expected_digest = common_inventory.get("directory_digest_sha256")
        if expected_digest and directory_digest(inventory_common) != expected_digest:
            errors.append("Canonical Common directory differs from the frozen inventory")
        legacy_common = root / "LocalPackages" / "com.emvr.lab-common"
        if legacy_common.exists() and directory_digest(legacy_common) != directory_digest(inventory_common):
            errors.append("Duplicate Common packages have drifted")
        approved_inventory = inventory.get("sections", {}).get("ApprovedAssets", {})
        expected_approved_digest = approved_inventory.get("directory_digest_sha256")
        if expected_approved_digest and directory_digest(root / "ApprovedAssets") != expected_approved_digest:
            errors.append("ApprovedAssets differs from the frozen inventory")

    for required_asset in mandatory_approved_assets(root):
        required_path = root / required_asset
        if not required_path.exists() or not Path(str(required_path) + ".meta").exists():
            errors.append(f"Mandatory approved asset or its .meta is missing: {required_asset}")
    errors.extend(approved_room_asset_errors(root))
    errors.extend(room_lighting_profile_errors(root))
    active_states = list((root / "LabSpecs").glob("*/workflow_state.json"))
    if len(active_states) > 1:
        errors.append(
            "More than one active Lab workflow exists in this Builder Pack; use one isolated Pack per run"
        )
    return errors


def require_foundation(root: Path) -> None:
    errors = foundation_errors(root)
    if errors:
        details = "\n".join(f"- {error}" for error in errors)
        raise RuntimeError(
            "Builder foundation preflight failed. Identify the affected owner and correct "
            f"eligible run-local code through the shared repair workflow before retrying.\n{details}"
        )


def require_lab_id(lab_id: str) -> str:
    if not LAB_ID_PATTERN.fullmatch(lab_id):
        raise RuntimeError(
            "lab_id must start with a lowercase letter and contain only "
            "lowercase letters, digits, and underscores (3-64 characters)."
        )
    return lab_id


def gate5_foundation_source_errors(root: Path) -> list[str]:
    errors: list[str] = []
    foundation = root / "ReusableFoundation" / "Gate5MinimalSlice"
    source_root = foundation / "Source"
    manifest_path = foundation / "manifest.json"
    if not manifest_path.is_file():
        return ["Gate 5 reusable foundation manifest is missing."]
    try:
        manifest = read_json(manifest_path)
    except (RuntimeError, OSError, UnicodeError) as error:
        return [str(error)]
    entries = manifest.get("files") if isinstance(manifest, dict) else None
    if not isinstance(entries, list) or not entries:
        return ["Gate 5 reusable foundation manifest has no files."]
    listed_paths: set[str] = set()
    for entry in entries:
        if (not isinstance(entry, dict) or not isinstance(entry.get("path"), str)
                or not isinstance(entry.get("sha256"), str)):
            errors.append("Gate 5 reusable foundation manifest contains an invalid file entry.")
            continue
        relative = Path(entry["path"])
        normalized = relative.as_posix()
        if normalized in listed_paths:
            errors.append(f"Gate 5 foundation manifest contains a duplicate path: {normalized}")
            continue
        listed_paths.add(normalized)
        expected_hash = str(entry.get("sha256", ""))
        source = (source_root / relative).resolve()
        if source_root.resolve() not in source.parents:
            errors.append(f"Gate 5 foundation manifest path escapes Source: {relative.as_posix()}")
            continue
        if not source.is_file():
            errors.append(f"Gate 5 foundation source is missing: {relative.as_posix()}")
            continue
        if file_sha256(source) != expected_hash:
            errors.append(f"Gate 5 foundation source hash mismatch: {relative.as_posix()}")
    actual_non_meta = {
        path.relative_to(source_root).as_posix()
        for path in source_root.rglob("*")
        if path.is_file() and path.suffix.lower() != ".meta"
    } if source_root.exists() else set()
    for unlisted in sorted(actual_non_meta - listed_paths):
        errors.append(f"Gate 5 foundation source file is not listed in the manifest: {unlisted}")
    return errors


def gate5_materialization_errors(root: Path, lab_id: str) -> list[str]:
    errors = gate5_foundation_source_errors(root)
    if errors:
        return errors
    try:
        repairs = shared_changes(root, lab_id)
    except (ValueError, OSError) as error:
        return [str(error)]
    manifest_path = root / "ReusableFoundation" / "Gate5MinimalSlice" / "manifest.json"
    manifest = read_json(manifest_path)
    destination_root = (
        root / "UnityProject" / "Assets" / "Generated" / lab_id / "Gate5Foundation"
    )
    evidence_path = root / "BuildEvidence" / lab_id / "gate5-foundation-import.json"
    if not evidence_path.exists():
        errors.append(
            "Gate 5 foundation import evidence is missing; run materialize_gate5_foundation.py."
        )
        return errors
    try:
        evidence = read_json(evidence_path)
    except (RuntimeError, OSError, UnicodeError) as error:
        return [f"Cannot read Gate 5 foundation import evidence: {error}"]
    if not isinstance(evidence, dict):
        return ["Gate 5 foundation import evidence must be a JSON object."]
    if evidence.get("lab_id") != lab_id:
        errors.append("Gate 5 foundation import evidence has the wrong lab_id.")
    if evidence.get("source_manifest") != manifest_path.relative_to(root).as_posix():
        errors.append("Gate 5 foundation evidence identifies the wrong source manifest.")
    if evidence.get("source_manifest_sha256") != file_sha256(manifest_path):
        errors.append("Gate 5 foundation evidence has a stale source-manifest hash.")
    if evidence.get("copy_mode") != "byte_for_byte_read_only":
        errors.append("Gate 5 foundation evidence has the wrong copy mode.")
    records = evidence.get("files")
    if not isinstance(records, list) or not all(
        isinstance(item, dict) and isinstance(item.get("destination"), str) for item in records
    ):
        return errors + ["Gate 5 foundation import evidence contains an invalid file list."]
    recorded = {item["destination"]: item for item in records}
    if len(recorded) != len(records):
        errors.append("Gate 5 foundation import evidence contains a duplicate destination.")
    for entry in manifest.get("files", []):
        relative = Path(entry["path"])
        destination = destination_root / relative
        destination_relative = destination.relative_to(root).as_posix()
        item = recorded.pop(destination_relative, None)
        if item is None or item.get("sha256") != entry["sha256"]:
            errors.append(f"Gate 5 foundation provenance is missing/mismatched: {destination_relative}")
        if not destination.is_file():
            errors.append(f"Gate 5 foundation copy is missing: {destination_relative}")
            continue
        expected = repairs.get(destination_relative, {}).get("after_sha256", entry["sha256"]).upper()
        if file_sha256(destination) != expected:
            errors.append(f"Gate 5 foundation copy was modified: {destination_relative}")
    for extra in sorted(recorded):
        errors.append(f"Gate 5 foundation evidence contains an unlisted destination: {extra}")
    expected_non_meta = {Path(entry["path"]).as_posix() for entry in manifest.get("files", [])}
    actual_non_meta = {
        path.relative_to(destination_root).as_posix()
        for path in destination_root.rglob("*")
        if path.is_file() and path.suffix.lower() != ".meta"
    } if destination_root.exists() else set()
    for extra in sorted(actual_non_meta - expected_non_meta):
        errors.append(f"Gate 5 foundation copy contains an unlisted file: {extra}")
    return errors


def approved_asset_import_errors(root: Path, lab_id: str) -> list[str]:
    errors: list[str] = []
    manifest_root = root / "BuildEvidence" / lab_id / "approved-asset-imports"
    destination_root = (
        root / "UnityProject" / "Assets" / "Generated" / lab_id / "ApprovedDependencies"
    ).resolve()
    approved_root = (root / "ApprovedAssets").resolve()
    required_assets = set(mandatory_approved_assets(root))
    manifests = sorted(manifest_root.glob("*.json")) if manifest_root.exists() else []
    if not manifests:
        return ["Mandatory approved-asset import evidence is missing."]

    found_required_assets: set[str] = set()
    expected_destinations: set[Path] = set()
    for manifest_path in manifests:
        try:
            manifest = read_json(manifest_path)
        except RuntimeError as error:
            errors.append(str(error))
            continue
        if manifest.get("lab_id") != lab_id:
            errors.append(f"Approved-asset import has the wrong lab_id: {manifest_path.name}")
        if manifest.get("dry_run") is not False:
            errors.append(f"Approved-asset import is not a real copy: {manifest_path.name}")
        approved_source = str(manifest.get("approved_source", ""))
        if approved_source in required_assets:
            found_required_assets.add(approved_source)
        assets = manifest.get("assets", [])
        if manifest.get("asset_count") != len(assets):
            errors.append(f"Approved-asset import count is inconsistent: {manifest_path.name}")
        for record in assets:
            source = (root / record.get("source", "")).resolve()
            destination = (root / record.get("destination", "")).resolve()
            try:
                source.relative_to(approved_root)
                destination.relative_to(destination_root)
            except ValueError:
                errors.append(f"Approved-asset provenance escapes allowed roots: {manifest_path.name}")
                continue
            source_meta = Path(str(source) + ".meta")
            destination_meta = Path(str(destination) + ".meta")
            for path, expected, label in (
                (source, record.get("sha256"), "source"),
                (destination, record.get("sha256"), "copy"),
                (source_meta, record.get("meta_sha256"), "source meta"),
                (destination_meta, record.get("meta_sha256"), "copy meta"),
            ):
                if not fs_is_file(path):
                    errors.append(f"Approved-asset {label} is missing: {path}")
                elif not expected or file_sha256(path) != expected:
                    errors.append(f"Approved-asset {label} hash mismatch: {path}")
            expected_destinations.add(destination)

    for missing in sorted(required_assets - found_required_assets):
        errors.append(f"Mandatory approved asset was not imported: {missing}")
    if fs_exists(destination_root):
        for path in iter_files(destination_root):
            if path.suffix.lower() != ".meta" and Path(os.path.abspath(path)) not in expected_destinations:
                errors.append(
                    "ApprovedDependencies contains an untracked or modified extra file: "
                    + path.relative_to(destination_root).as_posix()
                )
    return errors


def room_prefab_instance_errors(scene_text: str, modules: list[dict[str, Any]]) -> list[str]:
    """Read serialized linked instances; never rewrite the Unity scene."""
    expected = Counter(module["guid"] for module in modules)
    labels = {module["guid"]: Path(module["prefab"]).name for module in modules}
    actual: Counter[str] = Counter()
    errors: list[str] = []
    for block in re.split(r"(?=^--- !u!)", scene_text, flags=re.MULTILINE):
        if not block.startswith("--- !u!1001 "):
            continue
        source = re.search(r"m_SourcePrefab:\s*\{[^}]*guid:\s*([a-f0-9]{32})", block)
        if not source or source[1] not in expected:
            continue
        guid = source[1]
        actual[guid] += 1
        # Original Part 03 lights are 1.5; the frozen scene overrides are 5.
        for setting in next(m for m in modules if m["guid"] == guid).get("overrides", []):
            if setting.get("property") != "m_Intensity":
                continue
            values = re.findall(
                rf"target:\s*\{{fileID:\s*{setting['file_id']},\s*guid:\s*{guid},[^}}]*\}}"
                r"\s*\n\s*propertyPath:\s*m_Intensity\s*\n\s*value:\s*([^\r\n]+)", block)
            try:
                valid = len(values) == 1 and abs(float(values[0]) - float(setting["value"])) <= 0.00001
            except ValueError:
                valid = False
            if not valid:
                errors.append(f"Room light {setting['file_id']} requires frozen instance intensity {setting['value']}.")
        for field in ("m_RemovedComponents", "m_RemovedGameObjects", "m_AddedComponents", "m_AddedGameObjects"):
            value = re.search(rf"^\s*{field}:\s*([^\r\n]*)", block, flags=re.MULTILINE)
            if value and value[1].strip() != "[]":
                errors.append(f"Read-only room module has altered children/components: {labels[guid]} ({field}).")
        if re.search(r"propertyPath:\s*m_(?:IsActive|Enabled)\s*\r?\n\s*value:\s*0\s*(?:\r?\n|$)", block):
            errors.append(f"A room module or its content is disabled: {labels[guid]}.")
        for scale in re.findall(r"propertyPath:\s*m_LocalScale\.[xyz]\s*\r?\n\s*value:\s*([^\r\n]+)", block):
            try:
                unit_scale = abs(float(scale) - 1.0) <= 0.00001
            except ValueError:
                unit_scale = False
            if not unit_scale:
                errors.append(f"Read-only room module has a scale override: {labels[guid]}.")
    for guid, count in expected.items():
        if actual[guid] != count:
            errors.append(f"Complete room requires {count} linked {labels[guid]} instance(s); saved scene has {actual[guid]}. Rebuild the full frozen assembly.")
    return errors


XR_DEFAULT_SOURCES = (
    ("XR Interaction Setup", "895f6f3c2d334633b5800312285058d2", 4134505312059479865, 7313654230448209575),
    ("XR Device Simulator", "18ddb545287c546e19cc77dc9fbb2189", 6598815579406187027, 6598815579406187037),
)


def xr_scene_default_errors(scene_text: str) -> list[str]:
    """Require complete linked XR defaults; only whole-setup placement may vary."""
    blocks = re.split(r"(?=^--- !u!)", scene_text, flags=re.MULTILINE)
    errors = []
    for name, guid, transform_id, object_id in XR_DEFAULT_SOURCES:
        instances = [b for b in blocks if b.startswith("--- !u!1001 ")
                     and re.search(rf"m_SourcePrefab:\s*\{{[^}}]*guid:\s*{guid}\b", b)]
        if len(instances) != 1:
            errors.append(f"Gate 5 requires exactly one linked complete {name}; found {len(instances)}.")
        for block in instances:
            for field in ("m_RemovedComponents", "m_RemovedGameObjects", "m_AddedComponents", "m_AddedGameObjects"):
                match = re.search(rf"^\s*{field}: *([^\r\n]*)", block, re.MULTILINE)
                if match and match[1].strip() != "[]":
                    errors.append(f"Read-only {name} has altered contents: {field}.")
            for modification in re.split(r"(?=^    - target:)", block, flags=re.MULTILINE)[1:]:
                target = re.search(r"target:\s*\{fileID:\s*(-?\d+),\s*guid:\s*([a-f0-9]{32})", modification)
                prop = re.search(r"propertyPath: ([^\r\n]+)", modification)
                value = re.search(r"^      value: *([^\r\n]*)", modification, re.MULTILINE)
                if not target or not prop or not value:
                    errors.append(f"Malformed {name} instance override.")
                    continue
                field, raw = prop[1].strip(), value[1].strip()
                valid = target[2] == guid and int(target[1]) == object_id and field == "m_Name" and raw == name
                if target[2] == guid and int(target[1]) == transform_id:
                    try:
                        number = float(raw)
                        valid = (math.isfinite(number) and
                                 (re.fullmatch(r"m_Local(?:Position\.[xyz]|Rotation\.[xyzw]|EulerAnglesHint\.[xyz])", field) is not None
                                  or field == "m_RootOrder" and number >= 0
                                  or field in ("m_LocalScale.x", "m_LocalScale.y", "m_LocalScale.z") and abs(number - 1) <= 0.00001))
                    except ValueError:
                        valid = False
                if not valid:
                    errors.append(f"{name} changes protected XR content: {field}; retain approved bindings, controller poses and ray origins.")
    for label, guid, defaults in (
        ("Common XR ray tuner", "e2bbcbd14c6b470187c4ca91c6d1759e",
         {"sphereCastRadius": 0.06, "minimumRayDistance": 20, "controllerRaysOnly": 1, "enableMouseLeftDebugSelect": 0}),
        ("Common desktop pointer", "89ed2d21dd9de8f40841aeb37dd363ff", {"showPointerRay": 0}),
    ):
        components = [b for b in blocks if b.startswith("--- !u!114 ") and re.search(rf"m_Script:\s*\{{[^}}]*guid:\s*{guid}\b", b)]
        if len(components) != 1:
            errors.append(f"Gate 5 requires one {label}; found {len(components)}.")
        for block in components:
            for field, expected in {"m_Enabled": 1, **defaults}.items():
                match = re.search(rf"^  {field}: ([^\r\n]+)", block, re.MULTILINE)
                try:
                    valid = match is not None and abs(float(match[1]) - expected) <= 0.00001
                except ValueError:
                    valid = False
                if not valid:
                    errors.append(f"{label} requires default {field}={expected}.")
    for block in blocks:
        if block.startswith("--- !u!114 ") and "stripped" not in block.splitlines()[0] and re.search(
                r"m_Script:\s*\{[^}]*guid:\s*(?:5b34befe5d0cbb642bb5d09104a47160|6803edce0201f574f923fd9d10e5b30a)\b", block):
            errors.append("XR simulator/ray component was added outside the complete approved Prefab; reuse the linked setup.")
    return errors


def xr_duplicate_implementation_errors(source: str) -> list[str]:
    """Mechanical guard for known duplicate patterns; semantic code review is also required."""
    code = re.sub(r'//[^\n]*|/\*.*?\*/|@?"(?:""|\\.|[^"\\])*"', ' ', source, flags=re.DOTALL)
    patterns = (
        r"\bclass\s+(?:XRDeviceSimulator|XRRayInteractor|ActionBasedController|EmVrXrRayRuntimeTuner|EmVrMousePointer)\b",
        r"\bAddComponent\s*<\s*(?:[\w.]+\.)?(?:XRDeviceSimulator|XRRayInteractor|ActionBasedController|XROrigin)\s*>",
        r"\b(?:rayOriginTransform|lineOriginTransform|lineOriginOffset|keyboardYTranslateAction)\s*=",
        r"\bInputSystem\s*\.\s*(?:AddDevice|QueueStateEvent|QueueDeltaStateEvent)\s*\(",
    )
    return ["Lab code duplicates or overrides protected XR behavior; call approved Common/XRI sources instead."
            for pattern in patterns if re.search(pattern, code)]


def xr_reuse_errors(root: Path, state: dict[str, Any]) -> list[str]:
    scene = str(state.get("scene", f"Assets/Scenes/{state['lab_id']}.unity"))
    validate_scene_path(scene)
    path = root / "UnityProject" / scene
    errors = xr_scene_default_errors(path.read_text(encoding="utf-8-sig")) if path.is_file() else ["The default XR scene has not been built and saved."]
    class_name = pascal_name(state["lab_id"])
    for directory in (root / "UnityProject/Assets/Scripts/EMVR/Labs" / class_name,
                      root / "UnityProject/Assets/Editor" / class_name):
        for source in directory.rglob("*.cs"):
            errors.extend(f"{source.relative_to(root).as_posix()}: {error}" for error in xr_duplicate_implementation_errors(source.read_text(encoding="utf-8-sig")))
    return errors


def room_environment_lighting_errors(scene_text: str) -> list[str]:
    """Check Gate 5 environment defaults without changing scene or asset bytes."""
    blocks = re.split(r"(?=^--- !u!)", scene_text, flags=re.MULTILINE)
    settings = [b for b in blocks if b.startswith("--- !u!104 ")]
    if len(settings) != 1:
        return ["Room lighting requires one saved RenderSettings block."]
    defaults = {"m_AmbientMode": 3, "m_AmbientIntensity": 1,
                "m_ReflectionIntensity": 1, "m_DefaultReflectionMode": 1, "m_Fog": 0}
    errors = []
    for field, expected in defaults.items():
        match = re.search(rf"^  {field}: ([^\r\n]+)", settings[0], re.MULTILINE)
        try:
            valid = match is not None and abs(float(match[1]) - expected) <= 0.00001
        except ValueError:
            valid = False
        if not valid:
            errors.append(f"Gate 5 room lighting requires {field}={expected}.")
    for field in ("m_SkyboxMaterial", "m_CustomReflection", "m_Sun"):
        if not re.search(rf"^  {field}: \{{fileID: 0\}}\s*$", settings[0], re.MULTILINE):
            errors.append(f"Gate 5 room lighting requires an empty {field} reference.")
    for field, rgb in {"m_AmbientSkyColor": (0.13116321, 0.15650724, 0.212264115),
                       "m_AmbientEquatorColor": (0.1400303, 0.21646784, 0.27205884),
                       "m_AmbientGroundColor": (0.048010383, 0.112683475, 0.17647058)}.items():
        match = re.search(rf"^  {field}: \{{r: ([^,]+), g: ([^,]+), b: ([^,]+), a: ([^}}]+)\}}", settings[0], re.MULTILINE)
        try:
            valid = match is not None and all(abs(float(v) - e) <= 0.00001 for v, e in zip(match.groups(), (*rgb, 1)))
        except ValueError:
            valid = False
        if not valid:
            errors.append(f"Gate 5 room lighting requires the reviewed {field}.")
    if any(b.startswith("--- !u!108 ") and re.search(r"^  m_Type: 1\s*$", b, re.MULTILINE) for b in blocks):
        errors.append("Gate 5 room lighting must not add a standalone Directional Light.")
    return errors


def execution_lighting_errors(root: Path, lab_id: str, profile: dict, reference) -> list[str]:
    """Native current-Lab execution settings preserve frozen photometric values."""
    path = root / "UnityProject/Assets/Scenes" / require_lab_id(lab_id) / "RoomLighting_Execution.lighting"
    meta = Path(str(path) + ".meta")
    provenance_path = Path(str(path) + ".provenance.json")
    if not all(p.is_file() for p in (path, meta, provenance_path)):
        return ["Use the current-Lab Generate Lighting And Save menu to create source-bound OnDemand execution settings."]
    text = re.sub(r"\r?\n {4,}(?=\S)", " ", path.read_text(encoding="utf-8-sig"))
    guid = re.search(r"^guid: ([a-f0-9]{32})$", meta.read_text(encoding="utf-8-sig"), re.MULTILINE)
    file_id = re.search(r"^--- !u!850595691 &(-?\d+)", text, re.MULTILINE)
    errors = []
    if (not reference or not guid or not file_id or reference[2] != guid[1]
            or int(reference[1]) != int(file_id[1]) or guid[1] == profile["settings_guid"]):
        errors.append("The scene must reference its own native RoomLighting_Execution asset with its correct GUID/fileID.")
    try:
        provenance = read_json(provenance_path)
        source = next(e for e in profile["source_files"] if e["path"] == profile["settings_asset"])
        expected = dict(source_path=profile["settings_asset"], source_sha256=source["sha256"],
                        source_guid=profile["settings_guid"], execution_guid=guid[1] if guid else None)
        if provenance != expected:
            errors.append("Execution lighting provenance does not match the immutable approved source and generated GUID.")
    except (OSError, ValueError, KeyError, StopIteration):
        errors.append("Execution lighting provenance is missing or invalid.")
    for field, expected in profile["lighting_settings"].items():
        if field in ("m_Name", "serializedVersion"):
            continue  # Native object identity/schema; all authored light values remain checked.
        found = re.findall(rf"^  {re.escape(field)}: ([^\r\n]*)", text, re.MULTILINE)
        valid = len(found) == 1
        if valid:
            values = dict(re.findall(r"(\w+):\s*([^,}\s]+)", found[0])) if isinstance(expected, dict) else {field: found[0]}
            for key, value in (expected.items() if isinstance(expected, dict) else [(field, expected)]):
                try:
                    valid = valid and (abs(float(values[key]) - value) <= 0.000001 if isinstance(value, (int, float))
                                       else values.get(key) == str(value))
                except (ValueError, KeyError):
                    valid = False
        if not valid:
            errors.append(f"Execution LightingSettings differs from the frozen source field {field}.")
    return errors


def full_room_lighting_scene_errors(root: Path, state: dict[str, Any], scene_text: str) -> list[str]:
    profile_path = root / "Policies/emvr-room-lighting.json"
    if not profile_path.is_file():
        return []  # Older fixture/release compatibility; foundation validates required profile presence.
    profile = read_json(profile_path)
    errors = []
    settings = re.search(r"^--- !u!104 [^\n]*\n(.*?)(?=^--- !u!|\Z)", scene_text, re.MULTILINE | re.DOTALL)
    if not settings:
        return ["Full lighting requires saved RenderSettings."]
    for field, expected in profile["render_settings"].items():
        if field in ("m_ObjectHideFlags", "m_IndirectSpecularColor"):
            continue  # Editor flags and derived native probe output are not authored defaults.
        match = re.search(rf"^  {re.escape(field)}: (\{{[^}}]*\}}|[^\r\n]+)", settings[1], re.MULTILINE)
        valid = match is not None
        if match:
            values = dict(re.findall(r"(\w+):\s*([^,}\s]+)", match[1])) if isinstance(expected, dict) else {field: match[1]}
            for key, value in (expected.items() if isinstance(expected, dict) else [(field, expected)]):
                try:
                    valid = valid and (abs(float(values[key]) - value) <= 0.00001 if isinstance(value, (int, float)) else values.get(key) == str(value))
                except (ValueError, KeyError):
                    valid = False
        if not valid:
            errors.append(f"Full room environment differs from the reviewed workflow default {field}.")
    lighting = re.search(r"m_LightingSettings:\s*\{fileID:\s*(-?\d+),\s*guid:\s*([a-f0-9]{32})", scene_text)
    if profile.get("execution_settings"):
        errors.extend(execution_lighting_errors(root, state["lab_id"], profile, lighting))
    elif not lighting or int(lighting[1]) != profile["settings_file_id"] or lighting[2] != profile["settings_guid"]:
        errors.append("Scene must reference the imported immutable original RoomLighting.lighting asset. "
                      "The Editor builder must assign the verified import automatically before saving; "
                      "do not ask the user to create settings or manually repair the reference.")
    # Save/checkout timestamps are not GI validity evidence. Check the saved
    # reference and output ownership here; native completion/visual proof is separate.
    data = re.search(r"m_LightingDataAsset:\s*\{fileID:\s*(-?\d+),\s*guid:\s*([a-f0-9]{32})", scene_text)
    if not data or int(data[1]) == 0:
        errors.append("Window > Rendering > Lighting > Generate Lighting, wait, then save.")
    elif data[2] == profile["historical_lighting_data"]["guid"]:
        errors.append("Historical scene-bound LightingData is read-only reference only; generate data for this scene.")
    else:
        directory = root / "UnityProject/Assets/Scenes" / require_lab_id(state["lab_id"])
        matches = [p for p in directory.glob("*.asset.meta") if f"guid: {data[2]}" in p.read_text(encoding="utf-8-sig") and p.with_suffix("").is_file()]
        if len(matches) != 1:
            errors.append("LightingData must resolve to this Lab's generated scene-lighting directory.")
    return errors


def room_scene_reuse_errors(root: Path, state: dict[str, Any]) -> list[str]:
    recipe_path = root / "Policies/emvr-room-assembly.json"
    if not recipe_path.is_file():
        return ["The read-only full-room assembly recipe is missing."]
    recipe = read_json(recipe_path)
    modules = recipe.get("modules", []) if isinstance(recipe, dict) else []
    if len(modules) != 5 or any(not isinstance(m, dict) or not m.get("guid") or not m.get("prefab") for m in modules):
        return ["The full-room assembly must contain all five reviewed modules."]
    scene = str(state.get("scene", f"Assets/Scenes/{state['lab_id']}.unity"))
    validate_scene_path(scene)
    path = root / "UnityProject" / scene
    if not path.is_file():
        return ["The full-room scene has not been built and saved in Unity."]
    scene_text = path.read_text(encoding="utf-8-sig")
    return (room_prefab_instance_errors(scene_text, modules) + room_environment_lighting_errors(scene_text)
            + full_room_lighting_scene_errors(root, state, scene_text))


def require_current_state_schema(state: dict[str, Any]) -> None:
    actual = state.get("schema_version", "missing")
    if actual != CURRENT_STATE_SCHEMA:
        raise RuntimeError(
            f"Workflow state schema {actual} is not current ({CURRENT_STATE_SCHEMA}). "
            "Run `labflow migrate-state --lab-id <lab_id>` and re-approve the gates; "
            "old approvals cannot satisfy new workflow checks."
        )


def gate5_lab_output_digest(root: Path, lab_id: str) -> str:
    included: list[Path] = []
    # Bind validation to each published patch. With no repairs this preserves
    # the exact historical Gate 5/6 digest for existing experiments.
    evidence = root / "BuildEvidence" / lab_id / "shared-repairs"
    if fs_exists(evidence):
        for repair in repair_tools().verified_repairs(root, lab_id, check_current=False):
            included.append(evidence / f"{repair['sequence']:04d}" / "receipt.json")
            included.extend(root / item["path"] for item in repair["files"])
    lab_spec = root / "LabSpecs" / lab_id
    if lab_spec.exists():
        included.extend(
            path for path in lab_spec.rglob("*")
            if path.name != "workflow_state.json" and not path.match(".labflow-*.tmp") and path.is_file()
        )
    contracts = root / "LabInterfaceContracts"
    if contracts.exists():
        included.extend(contracts.glob(f"{lab_id}_*.json"))
    unity_assets = root / "UnityProject" / "Assets"
    excluded_roots = (
        unity_assets / "Generated" / lab_id / "Gate5Foundation",
    )
    if fs_exists(unity_assets):
        for path in iter_files(unity_assets):
            resolved = Path(os.path.abspath(path))
            if path.suffix.lower() != ".meta" and any(Path(os.path.abspath(excluded)) in resolved.parents for excluded in excluded_roots):
                continue
            included.append(path)
    lines = [
        f"{path.relative_to(root).as_posix()}\t{file_sha256(path)}"
        for path in sorted(set(included))
    ]
    digest = hashlib.sha256()
    digest.update("\n".join(lines).encode("utf-8"))
    return digest.hexdigest().upper()


def acceptance_content_digest(root: Path, lab_id: str) -> str:
    return manual_tools().content_digest(root, lab_id, gate5_lab_output_digest(root, lab_id))


def gate6_evidence_freshness_errors(root: Path, state: dict[str, Any]) -> list[str]:
    digest = acceptance_content_digest(root, state['lab_id'])
    evidence = ensure_evidence(state)
    return [f"Gate 6 {key} evidence is missing a current content digest; rerun and record that check before acceptance."
            for key in ('compile', 'scene_built') if evidence.get(key) == 'passed'
            and evidence.get(key + '_content_digest') != digest]


def contract_inputs_digest(root: Path, lab_id: str) -> str:
    paths = [root / 'LabSpecs' / lab_id / 'brief.yaml']
    paths += [root / 'LabInterfaceContracts' / (lab_id + '_' + kind + '.json') for kind in CONTRACT_KINDS]
    lines = [p.relative_to(root).as_posix() + '\t' + (file_sha256(p) if p.is_file() else '<missing>') for p in paths]
    return hashlib.sha256('\n'.join(lines).encode('utf-8')).hexdigest().upper()


def contract_validation_freshness_errors(root: Path, state: dict[str, Any]) -> list[str]:
    record = state.get('last_contract_validation', {})
    if record.get('ok') is not True or record.get('content_digest') != contract_inputs_digest(root, state['lab_id']):
        return ['Contract validation is missing or stale; run recheck-contracts without advancing the gate.']
    return []


def input_confirmation_digest(root: Path, lab_id: str, scope: str) -> str:
    path = root / 'LabSpecs' / lab_id / ('brief.yaml' if scope == 'brief' else 'design.md')
    parts = [file_sha256(path) if path.is_file() else '<missing>']
    if scope == 'design':
        parts.append(contract_inputs_digest(root, lab_id))
    return hashlib.sha256('\n'.join(parts).encode('utf-8')).hexdigest().upper()


def input_confirmation_errors(root: Path, state: dict[str, Any]) -> list[str]:
    return [f"Current {scope} inputs lack a matching user confirmation; present changes and use reconfirm-inputs --scope {scope} with the user's actual wording."
            for scope in ('brief', 'design')
            if state.get('input_confirmations', {}).get(scope, {}).get('content_digest')
            != input_confirmation_digest(root, state['lab_id'], scope)]


def gate5_evidence_freshness_errors(root: Path, state: dict[str, Any]) -> list[str]:
    evidence = ensure_evidence(state)
    actual = gate5_lab_output_digest(root, state["lab_id"])
    errors: list[str] = []
    if evidence.get("gate5_foundation") == "passed":
        recorded = evidence.get("gate5_foundation_lab_output_digest")
        if not recorded or recorded != actual:
            errors.append(
                "Gate 5 reusable-foundation evidence is stale after current-Lab output changed; "
                "rerun the 3 foundation tests and neutral scene check, then record it again."
            )
    for key in ('domain_slice', 'domain_compile'):
        if evidence.get(key) == 'passed' and evidence.get(key + '_lab_output_digest') != actual:
            errors.append(f"Gate 5 domain evidence is stale ({key}); rerun and record that observation against current content.")
    return errors


def require_gate5_evidence_order(
    state: dict[str, Any],
    gate5_foundation: str | None,
    domain_slice: str | None,
    domain_compile: str | None,
) -> None:
    domain_requested = domain_slice is not None or domain_compile is not None
    if gate5_foundation is not None and domain_requested:
        raise RuntimeError(
            "Record Gate 5 foundation evidence separately before domain evidence."
        )
    if domain_requested and ensure_evidence(state).get("gate5_foundation") != "passed":
        raise RuntimeError(
            "Gate 5 foundation has not passed; domain evidence cannot be recorded yet."
        )


def state_path(root: Path, lab_id: str) -> Path:
    return root / "LabSpecs" / lab_id / "workflow_state.json"


def load_state(root: Path, lab_id: str) -> dict[str, Any]:
    path = state_path(root, lab_id)
    if not path.exists():
        raise RuntimeError(f"No workflow exists for {lab_id}. Run `new` first.")
    state = read_json(path)
    if state.get("lab_id") != lab_id:
        raise RuntimeError(f"Workflow state lab_id does not match its directory: {path}")
    return state


def load_current_state(root: Path, lab_id: str) -> dict[str, Any]:
    state = load_state(root, lab_id)
    require_current_state_schema(state)
    validate_workspace_mode(
        root, lab_id, str(state.get("workflow_mode", "blind-rebuild"))
    )
    return state


def save_state(root: Path, lab_id: str, state: dict[str, Any]) -> None:
    state["schema_version"] = CURRENT_STATE_SCHEMA
    state["updated_at"] = utc_now()
    write_json(state_path(root, lab_id), state, force=True)


def gate_is_approved(state: dict[str, Any], gate: int) -> bool:
    if gate not in GATE_NAMES:
        return False
    approval = state.get("gate_approvals", {}).get(str(gate), {})
    # Older Gate 6 proved scene validation, not user acceptance. Older Gate 8
    # preceded acceptance. Preserve history but require the new meaning explicitly.
    if gate == 8 and approval.get("manual_model") != "handbooks_8a_8b_v1":
        return False
    if gate in (6, 8) and approval.get("workflow_model") != WORKFLOW_MODEL:
        return False
    return bool(approval.get("approved", False))


def require_gate_approved(state: dict[str, Any], gate: int) -> None:
    if not gate_is_approved(state, gate):
        raise RuntimeError(
            f"Gate {gate} ({GATE_NAMES[gate]}) has not been approved by the user. "
            "Complete it, obtain a clear approval or progression response, and record "
            "the user's original wording before continuing."
        )


def record_gate_approval(state: dict[str, Any], gate: int, note: str) -> None:
    if gate not in GATE_NAMES:
        raise RuntimeError(f"supported gates are {GATE_SEQUENCE}")
    approvals = state.setdefault("gate_approvals", {})
    if str(gate) in approvals:
        state.setdefault("superseded_gate_approvals", []).append(
            {"gate": gate, "approval": approvals[str(gate)]})
    approvals[str(gate)] = {"approved": True, "note": note,
        "approved_at": utc_now(), "workflow_model": WORKFLOW_MODEL}
    if gate == 8:
        approvals[str(gate)]["manual_model"] = "handbooks_8a_8b_v1"
    if gate == 6:
        state["user_acceptance"] = {"confirmed": True, "note": note, "accepted_at": utc_now()}


def current_gate(state: dict[str, Any]) -> int:
    for gate in GATE_SEQUENCE:
        if not gate_is_approved(state, gate):
            return gate
    return GATE_SEQUENCE[-1]


def workflow_is_complete(state: dict[str, Any]) -> bool:
    return all(gate_is_approved(state, gate) for gate in GATE_SEQUENCE) and not state.get("blocker_recovery", {}).get("active")


def previous_gate(gate: int) -> int:
    return GATE_SEQUENCE[GATE_SEQUENCE.index(gate) - 1]


def contract_candidates(root: Path, lab_id: str, kind: str) -> tuple[Path, Path]:
    base = root / "LabInterfaceContracts"
    return base / f"{lab_id}_{kind}.json", base / f"{lab_id}_{kind}.example.json"


def find_contract(root: Path, lab_id: str, kind: str) -> Path:
    canonical, _example = contract_candidates(root, lab_id, kind)
    if canonical.exists():
        return canonical
    raise RuntimeError(f"Missing canonical {kind} contract: expected {canonical}")


def validate_text_argument(value: str, label: str) -> str:
    if not value.strip():
        raise RuntimeError(f"{label} must not be empty")
    if any(character in value for character in ("\r", "\n", "\0")):
        raise RuntimeError(f"{label} must be one line without control characters")
    return value.strip()


def validate_scene_path(scene: str) -> str:
    scene = scene.replace("\\", "/")
    if (
        not scene.startswith("Assets/Scenes/")
        or not scene.endswith(".unity")
        or ".." in Path(scene).parts
        or any(character in scene for character in ('"', "'", "\r", "\n", "\0"))
    ):
        raise RuntimeError(
            "scene must be a safe Unity asset path under Assets/Scenes/ ending in .unity"
        )
    return scene


def new_run_contamination_errors(root: Path) -> list[str]:
    errors: list[str] = []
    state_files = sorted((root / "LabSpecs").glob("*/workflow_state.json"))
    if state_files:
        errors.append(
            "An active workflow already exists: "
            + ", ".join(path.parent.name for path in state_files)
        )
    canonical_contracts = sorted(
        path for path in (root / "LabInterfaceContracts").glob("*.json")
        if not path.name.endswith(".example.json")
    )
    if canonical_contracts:
        errors.append("Canonical contracts from an earlier run remain in LabInterfaceContracts")
    lab_spec_outputs = sorted(
        path for path in (root / "LabSpecs").iterdir()
        if path.is_dir() and path.name != "templates"
    ) if (root / "LabSpecs").exists() else []
    if lab_spec_outputs:
        errors.append("LabSpecs contains an earlier run directory")
    unity_outputs = []
    for relative in (
        "UnityProject/Assets/Scripts/EMVR/Labs",
        "UnityProject/Assets/Editor",
        "UnityProject/Assets/Tests",
        "UnityProject/Assets/Scenes",
        "UnityProject/Assets/Generated",
    ):
        path = root / relative
        if path.exists() and any(child.is_file() for child in path.rglob("*")):
            unity_outputs.append(relative)
    if unity_outputs:
        errors.append("Unity output from an earlier run remains: " + ", ".join(unity_outputs))
    evidence_root = root / "BuildEvidence"
    if evidence_root.exists():
        prior_evidence = [
            path for path in evidence_root.iterdir()
            if path.name != "EvalTemplates"
        ]
        if prior_evidence:
            errors.append("BuildEvidence contains output from an earlier run")
    return errors


def default_contracts(lab_id: str, title: str, domain: str, scene: str) -> dict[str, dict[str, Any]]:
    object_id = f"{lab_id}_experiment_root"
    return {
        "lab_spec": {
            "schema_version": "0.1.0",
            "lab_id": lab_id,
            "title": title,
            "domain": domain,
            "unity_scene": scene,
            "reuse_source_reference_manifest": (
                f"LabSpecs/{lab_id}/source-references.json"
            ),
            "entry_step_id": "S1",
            "learning_goals": ["Replace with an observable learning goal before implementation."],
            "assist_contract": {
                "required_grounding_fields": [
                    "session_id", "user_id", "lab_id", "step_id", "mode",
                    "student_input_text", "selected_object_json", "objects_json",
                    "recent_actions_json", "diagnostic_hints_json",
                    "trigger_reason_json", "step_rubric_json", "session_memory_json"
                ],
                "gateway_route": "/v1/assist",
                "response_root": "unity_output"
            },
            "telemetry_profile": "research_mvp",
            "notes": "Generated by labflow. Replace placeholders before design approval."
        },
        "objects": {
            "schema_version": "0.1.0",
            "lab_id": lab_id,
            "objects": [{
                "object_id": object_id,
                "display_name": "Experiment root",
                "object_type": "ExperimentRoot",
                "unity_name_hint": "Generated",
                "domain_properties": {},
                "telemetry_roles": ["observable"]
            }]
        },
        "steps": {
            "schema_version": "0.1.0",
            "lab_id": lab_id,
            "steps": [{
                "step_id": "S1",
                "title": "Complete the core experiment task",
                "student_goal": "Replace with the first observable student task.",
                "expected_action": "observe_or_interact",
                "expected_object_ids": [object_id],
                "success_criteria": ["Replace with an observable completion condition."],
                "assist_triggers": ["idle_on_step", "repeated_invalid_action"]
            }]
        },
        "rubric": {
            "schema_version": "0.1.0",
            "lab_id": lab_id,
            "rubrics": [{
                "step_id": "S1",
                "criteria": [{
                    "criterion_id": "S1_C1",
                    "concept": "replace_with_core_concept",
                    "mastery_indicator": "Replace with observable evidence of mastery.",
                    "common_misconceptions": [],
                    "diagnostic_hint_keys": ["core_task_incomplete"]
                }]
            }]
        },
        "telemetry_map": {
            "schema_version": "0.1.0",
            "lab_id": lab_id,
            "required_context_fields": ["session_id", "user_id", "lab_id", "step_id", "timestamp_ms"],
            "event_types": [
                {"event_type": "session_start", "required_fields": ["session_id", "user_id", "lab_id"]},
                {"event_type": "step_start", "required_fields": ["session_id", "step_id"]},
                {"event_type": "object_selected", "required_fields": ["session_id", "step_id", "object_id", "object_type"]},
                {"event_type": "assist_requested", "required_fields": ["session_id", "step_id", "mode", "trigger_reason_json"]},
                {"event_type": "assist_response_shown", "required_fields": ["session_id", "step_id", "trace_id", "intervention_type"]},
                {"event_type": "outcome_recorded", "required_fields": ["session_id", "step_id", "trace_id", "resolved", "status"]}
            ],
            "export_notes": "Keep event names stable across rebuilds."
        }
    }


def brief_text(
    lab_id: str, title: str, domain: str, scene: str, workflow_mode: str = "blind-rebuild",
    manual_language: str = "",
) -> str:
    title_yaml = json.dumps(title, ensure_ascii=False)
    domain_yaml = json.dumps(domain, ensure_ascii=False)
    scene_yaml = json.dumps(scene, ensure_ascii=False)
    return f'''schema_version: "1.0.0"
lab_id: "{lab_id}"
title: {title_yaml}
domain: {domain_yaml}
workflow_mode: "{workflow_mode}"
status: "draft"

manual:
  manual_number: null
  manual_title: ""
  language: {json.dumps(manual_language, ensure_ascii=False)}
  report_submission_requirements: ""
  scoring_policy: ""
  metadata_confirmed: false

source_material:
  handbook: ""
  additional_notes: []
  reusable_source_reference_manifest: "LabSpecs/{lab_id}/source-references.json"
  reusable_source_reference_base: "builder_pack_root"
  reusable_source_access: "read_only"
  persisted_absolute_source_paths: false

learning_goals:
  - "Replace with an observable learning goal."

student_tasks:
  - step_id: "S1"
    goal: "Replace with the first student task."
    expected_action: "observe_or_interact"
    success_criteria:
      - "Replace with an observable completion condition."

physics:
  formulas: []
  units: []
  parameter_ranges: []
  assumptions: []
  expected_results: []

objects:
  - object_id: "{lab_id}_experiment_root"
    display_name: "Experiment root"
    object_type: "ExperimentRoot"
    role: "calculation-region"
    desktop_interaction: "none"
    xr_interaction: "equivalent_to_desktop_via_common_xri_mapping"
    visible_feedback: "status display shows ready"

presets: []

interaction_modes:
  desktop_mouse: true
  xr_device_simulator: true
  real_vr: true
  desktop_to_xr_mapping:
    policy: "equivalent_by_default"
    semantics: "same target, state transition, visible feedback, and success result"
    implementation: "Common desktop pointer/drag plus approved XRI Select/Trigger/Grab adapters"
    user_input_required: false
    exceptions: []

environment:
  room_shell_strategy: "mandatory_approved_prefab"
  room_shell_source: "ApprovedAssets/EMVRRoom/Prefabs/Room_Big_Part_01.prefab"
  room_assembly_recipe: "Policies/emvr-room-assembly.json"
  copy_demo_scene: false
  allow_generated_primitive_room: false
  room_placement_and_adaptation: "replace_with_confirmed_placement_and_non_destructive_adaptation"
  visual_style_reference: "replace_with_confirmed_visual_style"
  lighting_requirement: "EMVRLABS default: four room point lights at intensity 5; Flat ambient intensity 1; apply reuse-policy room lighting settings"
  camera_and_ui_safe_area: "replace_with_confirmed_game_view_layout"
  world_space_ui_front_face: "Use the actual Play Mode camera; for Unity Canvas/TextMesh require positive dot(-Transform.forward, normalized direction from surface to camera)."

initial_and_action_states:
  authored_initial_state: "replace_with_exact_visible_initial_state"
  hidden_templates_or_loaders: "replace_with_none_or_exact_hidden_items"
  first_required_action: "replace_with_first_user_action"
  expected_visible_after_action: "replace_with_exact_post_action_state"

reuse_requirements:
  mandatory_common_baseline: true
  capability_triggered_common_reuse: true
  reuse_audit_required_in_design: true

scene:
  output_scene: {scene_yaml}
  creation_mode: "new_scene"
  approved_asset_sources: []
  language: "English"
  required_visible_regions: ["instruction", "experiment", "status", "result"]

acceptance:
  core_flow:
    - "Scene is generated from an Editor menu."
    - "There are no blocking compile errors."
    - "Desktop input completes the core task."
    - "Important actions produce visible feedback."
  required_evidence: ["Game View initial state", "Game View completed state", "Console after Clear"]

workflow_limits:
  run_batchmode: false
  hand_edit_scene_yaml: false
'''


def design_text(lab_id: str, scene: str) -> str:
    return f'''# {lab_id} design review

Approval status: NOT APPROVED

## Learning flow

Describe the shortest student path from instruction to observable result.

## Mandatory Common reuse audit

List every universal and capability-triggered row from the mandatory reuse
matrix, its exact scene wiring, and planned evidence.
Canonical source: `UnityProject/LocalPackages/com.emvr.lab-common/`.

## Portable reusable source references

- Per-Lab manifest: `LabSpecs/{lab_id}/source-references.json`
- Catalog: `Policies/reuse-source-references.json`
- Resolution base: Builder Pack root (`builder_pack_root`)
- Persisted path format: repository-relative POSIX
- Persisted absolute paths: forbidden
- Reusable source access: read-only; call or copy only through the declared transfer mode
- Runtime absolute paths are diagnostic output only and must never be written into Lab artifacts

## API signature audit

For every Common, Unity, and XRI API that Lab-specific code will call, record
the exact source path or package version, type/member signature, assembly, and
the planned call site. Do not infer an API from its name or from memory.

## Prior rebuild lessons applied

List every lesson file discovered under `KnowledgeBase/rebuild-lessons/`,
including the recommended `build-experience/` files and excluding files named
`README.md`. Mark it applied or not relevant, explain why, and name the
preventive check added to this design for each applicable verified lesson.
Do not inspect `KnowledgeBase/legacy-lab-specific-summaries/`; it contains
restricted old-Lab implementation details and answers.

## Environment decision

- Output scene: `{scene}`
- Mandatory room Prefabs: `ApprovedAssets/EMVRRoom/Prefabs/Room_Big_Part_01.prefab`, Part 02 and Part 03
- Frozen room assembly: `Policies/emvr-room-assembly.json` (five linked modules and room-only overrides)
- Generated import path: `Assets/Generated/{lab_id}/ApprovedDependencies/EMVRRoom/Prefabs/Room_Big_Part_01.prefab`
- Import manifest path under `BuildEvidence/{lab_id}/approved-asset-imports/`:
- Prefab placement and non-destructive adaptation:
- Room floor/wall/roof validation before scene save:
- Confirm that `DemoScene.unity` is not copied and primitive walls are not substituted:
- Visual continuity, lighting, camera, and UI safe areas:
- Explain why `new_scene` does not imply a generated primitive room:

## Scene plan

- Approved reusable assets/components to import:
- XR rig/camera/lighting elements to instantiate or generate:
- Generated root and lab-specific objects to add:

## Initial and post-action visibility

- Authored initial visible state:
- Hidden templates/loaders and why:
- First required user action:
- Exact visible state after that action:

## Interaction plan

- Desktop mouse path:
- XR Device Simulator path:
- Desktop/XR default equivalence: same target, state transition, visible feedback, and success result through Common/XRI adapters
- Confirmed mapping exceptions: none unless Gate 1 records one
- Real VR path:
- Visible feedback after each important action:

## Domain and presets

- Formula and units:
- Valid parameter ranges:
- Presets and expected results:

## Acceptance evidence

- Initial Game View:
- Completed Game View:
- Console after Clear:
- Known risks:

## Builder failure policy

- Native-backed Unity objects initialize in `Awake`, `OnEnable`, or lazily.
- Capture exceptions/errors and abort before saving a partial scene.
- Emit success only after validation and successful save.

## Gate 5 reusable foundation plan

- Protected source: `ReusableFoundation/Gate5MinimalSlice/`
- Run-local compiled copy: `Assets/Generated/{lab_id}/Gate5Foundation/`
- Foundation test assembly: `EMVR.ReusableFoundation.Gate5.Tests` (3 EditMode tests)
- Common components called by the Lab beside this copy:
- Neutral button/spawn/visibility scene check and expected evidence:
- Keep domain code separate. Preserve original sources and record any verified shared implementation repair in the compiled copy.

## Game View layout

- Required readable regions and minimum usable control size:
- Camera framing and unobstructed experiment area:
- Runtime camera and world-space UI front-face validation:
- Initial/action/completed screenshots to review:
'''


def prior_lessons_review_relative_path(lab_id: str) -> Path:
    return Path("LabSpecs") / lab_id / "prior-lessons-review.md"


def prior_lessons_review_text(lab_id: str) -> str:
    return f'''# {lab_id} prior rebuild-lessons review

Review status: TODO

## Reviewed lesson files

TODO: List every Markdown file under `KnowledgeBase/rebuild-lessons/`, excluding
files named `README.md`. Include the recommended `build-experience/` lessons.
Do not read `KnowledgeBase/legacy-lab-specific-summaries/`. If no safe lesson
exists, write `none available`.

## Applicable safeguards

TODO: Record the verified prevention checks that apply to this Lab and the Gate
where each will be enforced. Use `none` only when justified.

## Not applicable or deferred lessons

TODO: Name the reviewed lessons that do not apply and explain why. Do not turn
another Lab's formulas, answers, object IDs, or rubric rules into requirements.

## Restricted archive declaration

Restricted archive accessed: no
'''


def prior_lessons_review_errors(root: Path, lab_id: str) -> list[str]:
    report = root / prior_lessons_review_relative_path(lab_id)
    if not report.exists():
        return [f"Prior rebuild-lessons review is missing: {report}"]
    content = report.read_text(encoding="utf-8-sig")
    lowered = content.lower()
    errors: list[str] = []
    if len(content.strip()) < 250:
        errors.append("Prior rebuild-lessons review is too short.")
    if "TODO" in content or "Review status: COMPLETE" not in content:
        errors.append("Prior rebuild-lessons review is incomplete.")
    for heading in (
        "## Reviewed lesson files",
        "## Applicable safeguards",
        "## Not applicable or deferred lessons",
        "## Restricted archive declaration",
    ):
        if heading not in content:
            errors.append(f"Prior rebuild-lessons review is missing `{heading}`.")
    if "Restricted archive accessed: no" not in content:
        errors.append("Prior rebuild-lessons review must declare that the restricted archive was not accessed.")

    lessons_root = root / "KnowledgeBase" / "rebuild-lessons"
    lesson_files = [] if not lessons_root.exists() else sorted(
        path for path in lessons_root.rglob("*.md") if path.name.lower() != "readme.md"
    )
    if lesson_files:
        for lesson in lesson_files:
            relative = lesson.relative_to(root).as_posix()
            if relative not in content:
                errors.append(f"Prior rebuild lesson was not acknowledged: {relative}")
    elif "none available" not in lowered:
        errors.append("No prior lessons exist, but the review does not state `none available`.")
    return errors





def evidence_relative_paths(lab_id: str) -> tuple[Path, Path]:
    base = Path("BuildEvidence") / lab_id
    return base / "reuse-report.md", base / "validation-report.md"


def reuse_report_text(lab_id: str) -> str:
    return f'''# Reuse report

Lab ID: `{lab_id}`

Status: initialized; update provenance during each Gate.

## Immutable source-reference binding

- Manifest: `LabSpecs/{lab_id}/source-references.json`
- Catalog: `Policies/reuse-source-references.json`
- Persisted paths: repository-relative POSIX only
- Original source access/content: read-only and unchanged

Record which declared reference and transfer mode supplied each reused item.
Never copy the runtime resolver's absolute path into this evidence file.

## Mandatory Common and room reuse

Record each mandatory responsibility, exact source, destination/wiring, changes,
and observed validation evidence.

## Approved asset imports

Record exact approved source paths, current-Lab destination paths, dependency
closure, hashes or copy evidence, and Unity import validation.

## Conditional reuse decisions

Record each Category B item inspected, the generic responsibility extracted,
decoupling performed, and why it does not contain target answers or old wiring.

## Gold boundary declaration

- [ ] No Gold scene, implementation source, GUID wiring, restricted legacy
  summary, or legacy example contract was read.
- [ ] Missing requirements came only from authorized inputs and user confirmation.
'''


def validation_report_text(lab_id: str) -> str:
    return f'''# Validation report

Lab ID: `{lab_id}`

| Gate/check | Result | Observed evidence |
|---|---|---|
| Gate 0 boundary and prior lessons | pending | |
| Gate 2 contracts | pending | |
| Gate 4 scaffold compile | pending | |
| Gate 5 domain slice and compile | pending | |
| Gate 6 scene build/Common validation/Game View | pending | |
| Gate 6 user acceptance | pending | |
| Blocker recovery | none observed | |

Gate 8 content/layout results are recorded by the handbook generation and review
files under `BuildEvidence/{lab_id}/handbooks/`, not a duplicate status row here.

Acceptance remains a user/evaluator decision. Do not mark a Unity-owned result
passed without observed Console, Game View, interaction, or hardware evidence.
'''











def command_new(args: argparse.Namespace) -> int:
    root = args.project_root.resolve()
    require_foundation(root)
    lab_id = require_lab_id(args.lab_id)
    workflow_mode = args.mode
    validate_workspace_mode(root, lab_id, workflow_mode)
    title = validate_text_argument(args.title, "title")
    domain = validate_text_argument(args.domain, "domain")
    scene = validate_scene_path(args.scene)
    contamination = new_run_contamination_errors(root)
    if contamination:
        raise RuntimeError(
            "A new workflow run requires a pristine Builder Pack. Resume the single active run "
            "or start from a clean foundation copy; do not expose one run to another.\n- "
            + "\n- ".join(contamination)
        )
    lab_dir = root / "LabSpecs" / lab_id
    files = [
        lab_dir / "brief.yaml",
        lab_dir / "design.md",
        root / source_reference_relative_path(lab_id),
        root / prior_lessons_review_relative_path(lab_id),
        state_path(root, lab_id),
    ]
    files.extend(contract_candidates(root, lab_id, kind)[0] for kind in CONTRACT_KINDS)
    files.extend(root / relative for relative in evidence_relative_paths(lab_id))
    existing = [path for path in files if path.exists()]
    if existing:
        raise RuntimeError("Workflow already contains run files; refusing to overwrite:\n" + "\n".join(map(str, existing)))

    write_text(
        lab_dir / "brief.yaml",
        brief_text(lab_id, title, domain, scene, workflow_mode, getattr(args, "manual_language", "")),
    )
    write_text(lab_dir / "design.md", design_text(lab_id, scene))
    write_text(
        root / prior_lessons_review_relative_path(lab_id),
        prior_lessons_review_text(lab_id),
    )
    for kind, payload in default_contracts(lab_id, title, domain, scene).items():
        write_json(contract_candidates(root, lab_id, kind)[0], payload)
    reuse_relative, validation_relative = evidence_relative_paths(lab_id)
    write_text(root / reuse_relative, reuse_report_text(lab_id))
    write_text(root / validation_relative, validation_report_text(lab_id))
    source_reference_metadata = ensure_source_reference_manifest(root, lab_id)

    now = utc_now()
    state = {
        "schema_version": CURRENT_STATE_SCHEMA,
        "lab_id": lab_id,
        "title": title,
        "domain": domain,
        "workflow_mode": workflow_mode,
        "stage": "gate_0_in_progress",
        "scene": scene,
        "scene_creation_mode": "new_scene",
        "brief_confirmation": {"confirmed": False, "note": "", "confirmed_at": None},
        "design_approval": {"approved": False, "note": "", "approved_at": None},
        "gate_approvals": {},
        "evidence": default_evidence(),
        "protected_baseline": None,
        "source_references": source_reference_metadata,
        "created_at": now,
        "updated_at": now,
    }
    write_json(state_path(root, lab_id), state)
    print(f"Created workflow for {lab_id}")
    print(
        "Created immutable repository-relative source references at "
        f"{source_reference_relative_path(lab_id).as_posix()}"
    )
    print(
        "Complete Gate 0 by reviewing every safe prior lesson under "
        "KnowledgeBase/rebuild-lessons, especially build-experience, without reading "
        "KnowledgeBase/legacy-lab-specific-summaries; then finish "
        f"LabSpecs/{lab_id}/prior-lessons-review.md before requesting approval."
    )
    return 0


def duplicate_values(values: list[Any]) -> set[Any]:
    seen: set[Any] = set()
    duplicates: set[Any] = set()
    for value in values:
        if value in seen:
            duplicates.add(value)
        seen.add(value)
    return duplicates


def placeholder_locations(value: Any, prefix: str = "$") -> list[str]:
    """Return JSON-style paths containing generated placeholder text."""
    locations: list[str] = []
    if isinstance(value, dict):
        for key, child in value.items():
            locations.extend(placeholder_locations(child, f"{prefix}.{key}"))
    elif isinstance(value, list):
        for index, child in enumerate(value):
            locations.extend(placeholder_locations(child, f"{prefix}[{index}]"))
    elif isinstance(value, str):
        lowered = value.lower()
        if "replace with" in lowered or "replace_with" in lowered:
            locations.append(prefix)
    return locations


def validate_contracts(root: Path, lab_id: str) -> tuple[list[str], list[str], dict[str, dict[str, Any]]]:
    errors: list[str] = []
    warnings: list[str] = []
    bundle: dict[str, dict[str, Any]] = {}
    for kind in CONTRACT_KINDS:
        try:
            path = find_contract(root, lab_id, kind)
            contract = read_json(path)
            if isinstance(contract, dict):
                bundle[kind] = contract
            else:
                errors.append(f"{kind}: contract must be a JSON object")
        except RuntimeError as error:
            errors.append(str(error))

    if len(bundle) != len(CONTRACT_KINDS):
        return errors, warnings, bundle

    for kind, contract in bundle.items():
        if contract.get("lab_id") != lab_id:
            errors.append(f"{kind}: lab_id must be {lab_id!r}")
        for location in placeholder_locations(contract):
            errors.append(f"{kind}: unresolved generated placeholder at {location}")

    brief = root / "LabSpecs" / lab_id / "brief.yaml"
    if brief.exists():
        brief_text_content = brief.read_text(encoding="utf-8-sig").lower()
        if "replace with" in brief_text_content or "replace_with" in brief_text_content:
            errors.append(f"brief: unresolved generated placeholder in {brief}")

    objects = bundle["objects"].get("objects")
    steps = bundle["steps"].get("steps")
    rubrics = bundle["rubric"].get("rubrics")
    events = bundle["telemetry_map"].get("event_types")
    for label, value, id_field in (("objects", objects, "object_id"), ("steps", steps, "step_id"),
                                   ("rubrics", rubrics, "step_id"), ("event_types", events, "event_type")):
        if not isinstance(value, list) or not value:
            errors.append(f"{label}: must be a non-empty list")
            continue
        for index, item in enumerate(value):
            if not isinstance(item, dict):
                errors.append(f"{label}[{index}]: entry must be a JSON object")
            elif not isinstance(item.get(id_field), str) or not item[id_field].strip():
                errors.append(f"{label}[{index}].{id_field}: must be a non-empty string")

    if errors:
        return errors, warnings, bundle

    object_ids = [item.get("object_id") for item in objects]
    step_ids = [item.get("step_id") for item in steps]
    for value in sorted(str(x) for x in duplicate_values(object_ids)):
        errors.append(f"objects: duplicate object_id {value}")
    for value in sorted(str(x) for x in duplicate_values(step_ids)):
        errors.append(f"steps: duplicate step_id {value}")

    object_id_set = set(object_ids)
    step_id_set = set(step_ids)
    entry_step = bundle["lab_spec"].get("entry_step_id")
    if not isinstance(entry_step, str) or entry_step not in step_id_set:
        errors.append(f"lab_spec: entry_step_id {entry_step!r} does not exist")

    rubric_steps: set[Any] = set()
    for rubric in rubrics:
        step_id = rubric.get("step_id")
        rubric_steps.add(step_id)
        if step_id not in step_id_set:
            errors.append(f"rubric: references missing step {step_id!r}")
    for step in steps:
        step_id = step.get("step_id")
        expected_ids = step.get("expected_object_ids", [])
        if not isinstance(expected_ids, list):
            errors.append(f"steps: {step_id} expected_object_ids must be a list")
            expected_ids = []
        for object_id in expected_ids:
            if not isinstance(object_id, str) or object_id not in object_id_set:
                errors.append(f"steps: {step_id} references missing object {object_id!r}")
        if step_id not in rubric_steps:
            warnings.append(f"rubric: step {step_id} has no rubric entry")

    event_names = [event.get("event_type") for event in events]
    for required in ("session_start", "step_start", "assist_requested", "outcome_recorded"):
        if required not in event_names:
            warnings.append(f"telemetry_map: recommended event {required!r} is missing")
    brief = root / "LabSpecs" / lab_id / "brief.yaml"
    if brief.exists() and re.search(r"^manual:", brief.read_text(encoding="utf-8-sig"), re.M):
        try:
            tools = manual_tools()
            tools.assessment(root, lab_id, tools.metadata(root, lab_id))
        except (ValueError, OSError, TypeError, KeyError) as error:
            errors.append("manual_assessment: " + str(error))
    return errors, warnings, bundle


def manual_tools():
    import importlib.util
    spec = importlib.util.spec_from_file_location("emvr_manual_tools", Path(__file__).with_name("manuals.py"))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def brief_readiness_errors(root: Path, lab_id: str) -> list[str]:
    errors: list[str] = []
    brief = root / "LabSpecs" / lab_id / "brief.yaml"
    if not brief.exists():
        return [f"Brief does not exist: {brief}"]
    content = brief.read_text(encoding="utf-8-sig")
    lowered = content.lower()
    if "replace with" in lowered or "replace_with" in lowered:
        errors.append("Brief still contains generated placeholders.")
    if len(content.strip()) < 200:
        errors.append("Brief is too short.")
    for required_section in (
        "source_material:",
        "interaction_modes:",
        "environment:",
        "initial_and_action_states:",
        "reuse_requirements:",
    ):
        if required_section not in lowered:
            errors.append(f"Brief is missing required section: {required_section}")
    if "desktop_to_xr_mapping:" not in lowered:
        errors.append("Brief is missing the default desktop-to-XR mapping policy.")
    if not re.search(
        r"policy:\s*[\"']?equivalent_by_default[\"']?", content, flags=re.IGNORECASE
    ):
        errors.append("Brief must preserve `equivalent_by_default` desktop-to-XR mapping.")
    if "exceptions:" not in lowered:
        errors.append("Brief must record desktop-to-XR mapping exceptions, normally an empty list.")
    expected_manifest = source_reference_relative_path(lab_id).as_posix()
    if expected_manifest not in content:
        errors.append("Brief does not identify its per-Lab reusable source-reference manifest.")
    if "reusable_source_reference_base: \"builder_pack_root\"" not in content:
        errors.append("Brief must resolve reusable sources from builder_pack_root.")
    if "reusable_source_access: \"read_only\"" not in content:
        errors.append("Brief must keep reusable sources read-only.")
    if "persisted_absolute_source_paths: false" not in content:
        errors.append("Brief must forbid persisted absolute reusable-source paths.")
    errors.extend(manual_tools().metadata_errors(root, lab_id))
    return errors


def design_readiness_errors(root: Path, lab_id: str) -> list[str]:
    errors: list[str] = []
    design = root / "LabSpecs" / lab_id / "design.md"
    if not design.exists():
        return [f"Design review does not exist: {design}"]
    content = design.read_text(encoding="utf-8")
    if len(content.strip()) < 100:
        errors.append("Design review is too short.")
    if "Approval status: READY FOR APPROVAL" not in content:
        errors.append("design.md must contain `Approval status: READY FOR APPROVAL` before submission.")
    if "TODO" in content or "replace_with" in content.lower() or "replace with" in content.lower():
        errors.append("design.md still contains unresolved placeholders.")
    for heading in (
        "## Mandatory Common reuse audit",
        "## Portable reusable source references",
        "## API signature audit",
        "## Prior rebuild lessons applied",
        "## Environment decision",
        "## Initial and post-action visibility",
        "## Builder failure policy",
        "## Game View layout",
        "## Gate 5 reusable foundation plan",
    ):
        if heading not in content:
            errors.append(f"design.md is missing required section: {heading}")
    required_room = "ApprovedAssets/EMVRRoom/Prefabs/Room_Big_Part_01.prefab"
    if required_room not in content:
        errors.append("design.md does not include the mandatory room Prefab path")
    if "UnityProject/LocalPackages/com.emvr.lab-common" not in content:
        errors.append("design.md does not identify the canonical Common package path")
    if source_reference_relative_path(lab_id).as_posix() not in content:
        errors.append("design.md does not identify its per-Lab source-reference manifest")
    for required_reference_text in (
        "Policies/reuse-source-references.json",
        "repository-relative POSIX",
        "Persisted absolute paths: forbidden",
        "Reusable source access: read-only",
    ):
        if required_reference_text not in content:
            errors.append(
                "design.md is missing reusable-source reference rule: "
                + required_reference_text
            )
    if "ReusableFoundation/Gate5MinimalSlice" not in content:
        errors.append("design.md does not identify the protected Gate 5 reusable foundation")
    if f"Assets/Generated/{lab_id}/Gate5Foundation/" not in content:
        errors.append("design.md does not identify the run-local Gate 5 foundation copy path")
    expected_import_root = f"Assets/Generated/{lab_id}/ApprovedDependencies/"
    if expected_import_root not in content:
        errors.append(f"design.md does not identify the current-Lab approved import root: {expected_import_root}")
    required_values = (
        "- Prefab placement and non-destructive adaptation:",
        "- Authored initial visible state:",
        "- First required user action:",
        "- Exact visible state after that action:",
        "- Desktop mouse path:",
        "- XR Device Simulator path:",
        "- Desktop/XR default equivalence:",
        "- Confirmed mapping exceptions:",
        "- Camera framing and unobstructed experiment area:",
        "- Room floor/wall/roof validation before scene save:",
        "- Runtime camera and world-space UI front-face validation:",
    )
    for prefix in required_values:
        matching = next((line for line in content.splitlines() if line.startswith(prefix)), None)
        if matching is None or not matching[len(prefix):].strip():
            errors.append(f"design.md requires a non-empty value for `{prefix}`")
    return errors


def gate_readiness_errors(root: Path, state: dict[str, Any], gate: int, *,
                          materialization_errors: list[str] | None = None) -> list[str]:
    lab_id = state["lab_id"]
    if gate not in GATE_NAMES:
        return [f"Unsupported gate: {gate}"]
    history_errors = blocker_history_errors(root, state)
    if history_errors:
        return history_errors
    if state.get("blocker_recovery", {}).get("active"):
        return ["Active blocker recovery must be verified and resolved before gate approval."]
    baseline_errors = protected_baseline_errors(root, state)
    reference_errors = source_reference_errors(root, state)
    if gate == 0:
        errors = foundation_errors(root)
        errors.extend(prior_lessons_review_errors(root, lab_id))
        errors.extend(reference_errors)
        if ensure_evidence(state).get("boundary_verifier") != "passed":
            errors.append("Builder Boundary verifier has not been recorded as passed.")
        errors.extend(baseline_errors)
        return errors
    if baseline_errors or reference_errors:
        return baseline_errors + reference_errors
    if gate == 1:
        return brief_readiness_errors(root, lab_id)
    if gate == 2:
        errors, _warnings, _bundle = validate_contracts(root, lab_id)
        if not state.get("last_contract_validation", {}).get("ok", False):
            errors.append("Contracts have not been recorded as validated.")
        errors.extend(contract_validation_freshness_errors(root, state))
        return errors
    if gate == 3:
        errors, _warnings, _bundle = validate_contracts(root, lab_id)
        errors.extend(design_readiness_errors(root, lab_id))
        return errors
    if gate == 4:
        generated = state.get("generated_files", [])
        missing = [relative for relative in generated if not (root / relative).exists()]
        if not generated:
            missing.append("Scaffold has not been generated.")
        evidence = ensure_evidence(state)
        if evidence.get("scaffold_compile") != "passed":
            missing.append("Unity scaffold compile smoke test has not passed with a clean Console.")
        return missing
    evidence = ensure_evidence(state)
    if gate == 5:
        missing = gate5_materialization_errors(root, lab_id)
        missing.extend(approved_asset_import_errors(root, lab_id))
        missing.extend(room_scene_reuse_errors(root, state))
        missing.extend(xr_reuse_errors(root, state))
        missing.extend(gate5_evidence_freshness_errors(root, state))
        if evidence.get("gate5_foundation") != "passed":
            missing.append(
                "Gate 5 reusable-foundation tests and neutral scene check have not passed."
            )
        if evidence.get("domain_slice") != "passed":
            missing.append("Domain-slice evidence has not passed.")
        if evidence.get("domain_compile") != "passed":
            missing.append("Unity domain-slice compile evidence has not passed with a clean Console.")
        return missing
    if gate in (6, 8):
        missing = (gate5_materialization_errors(root, lab_id) if materialization_errors is None
                   else list(materialization_errors))
    if gate == 6:
        missing.extend(gate6_evidence_freshness_errors(root, state))
        missing.extend(contract_validation_freshness_errors(root, state))
        missing.extend(input_confirmation_errors(root, state))
        if evidence.get("compile") != "passed":
            missing.append("Unity compile evidence has not passed.")
        if evidence.get("scene_built") != "passed":
            missing.append("Unity scene-build/validation evidence has not passed.")
        return missing
    if gate == 8:
        for prior in GATE_SEQUENCE[:-1]:
            if not gate_is_approved(state, prior):
                missing.append(f"Gate {prior} is not approved.")
        for relative in evidence_relative_paths(lab_id):
            path = root / relative
            if not path.exists():
                missing.append(f"Acceptance evidence is missing: {relative.as_posix()}")
                continue
            content = path.read_text(encoding="utf-8-sig")
            if lab_id not in content:
                missing.append(f"Acceptance evidence does not identify {lab_id}: {relative.as_posix()}")
            # Legacy summaries contain a Gate 8 row. Rewriting it after handbook
            # review would invalidate books that cite this report. The live 8A/8B
            # checks below are authoritative; never require or trust this row.
            experiment_content = content
            if path.name == "validation-report.md":
                experiment_content = re.sub(
                    r"(?m)^\|[ \t]*Gate 8 student manual content/layout review[ \t]*\|[^\n]*(?:\n|$)",
                    "", content)
            if "pending" in experiment_content.lower() or "TODO" in experiment_content:
                missing.append(f"Acceptance evidence is incomplete: {relative.as_posix()}")
        missing.extend(manual_tools().gate_errors(root, state, type("ManualFlow", (), {"gate_is_approved": staticmethod(gate_is_approved), "gate5_lab_output_digest": staticmethod(gate5_lab_output_digest), "pascal_name": staticmethod(pascal_name)})))
        return missing
    return [f"Unsupported gate: {gate}"]


def command_validate(args: argparse.Namespace) -> int:
    root = args.project_root.resolve()
    lab_id = require_lab_id(args.lab_id)
    state = load_current_state(root, lab_id)
    require_gate_approved(state, 1)
    recheck = getattr(args, 'recheck', False)
    if not recheck and current_gate(state) != 2:
        raise RuntimeError(f"Contract validation belongs to Gate 2, but current gate is {current_gate(state)}.")
    if recheck:
        errors = protected_baseline_errors(root, state) + source_reference_errors(root, state)
        if errors:
            raise RuntimeError('; '.join(errors))
        if current_gate(state) < 2:
            raise RuntimeError('Contract recheck requires confirmed Gate 1 inputs.')
    errors, warnings, _bundle = validate_contracts(root, lab_id)
    for warning in warnings:
        print(f"WARNING: {warning}")
    for error in errors:
        print(f"ERROR: {error}")
    if errors:
        state['last_contract_validation'] = {'ok': False, 'validated_at': utc_now(),
            'content_digest': contract_inputs_digest(root, lab_id)}
        if workflow_is_complete(state):
            print('Completed run: reopen-acceptance before repairing or recovering changed Lab inputs. No gate advanced.')
        else:
            begin_blocker(root, state, "logic", "Contract validation failed: " + "; ".join(errors), ["contracts"])
        save_state(root, lab_id, state)
        print(f"Contract validation FAILED for {lab_id}: {len(errors)} error(s), {len(warnings)} warning(s).")
        return 1
    path = state_path(root, lab_id)
    if path.exists():
        if not state.get("brief_confirmation", {}).get("confirmed", False):
            print("ERROR: Brief has not been confirmed or semantically approved by the user.")
            print(f"Run: python Tools/labflow/labflow.py approve-gate --lab-id {lab_id} --gate 1 --note \"<user confirmation>\"")
            return 1
        if not recheck:
            state["stage"] = "contracts_ready"
        active = state.get('blocker_recovery', {}).get('active') or {}
        state["last_contract_validation"] = {"ok": True, "warnings": warnings, "validated_at": utc_now(),
            'content_digest': contract_inputs_digest(root, lab_id), 'incident_id': active.get('id')}
        save_state(root, lab_id, state)
    print(f"Contract validation PASSED for {lab_id}: 0 errors, {len(warnings)} warning(s).")
    return 0


def command_reconfirm_inputs(args: argparse.Namespace) -> int:
    root = args.project_root.resolve()
    state = load_current_state(root, require_lab_id(args.lab_id))
    note = validate_text_argument(args.note, 'actual user confirmation')
    if state.get('blocker_recovery', {}).get('active'):
        raise RuntimeError('Resolve the blocker before recording user confirmation; repairs and checks remain available.')
    required = 1 if args.scope == 'brief' else 3
    require_gate_approved(state, required)
    errors = protected_baseline_errors(root, state) + source_reference_errors(root, state)
    errors.extend(brief_readiness_errors(root, state['lab_id']) if args.scope == 'brief'
                  else design_readiness_errors(root, state['lab_id']))
    if args.scope == 'design':
        errors.extend(contract_validation_freshness_errors(root, state))
    if errors:
        raise RuntimeError('; '.join(errors))
    old = state.setdefault('input_confirmations', {}).get(args.scope)
    if old:
        state.setdefault('input_confirmation_history', []).append(dict(scope=args.scope, **old))
    state['input_confirmations'][args.scope] = {'content_digest': input_confirmation_digest(root, state['lab_id'], args.scope),
        'note': note, 'confirmed_at': utc_now()}
    save_state(root, state['lab_id'], state)
    print('Revised inputs confirmed. No gate advanced and no compile, scene or acceptance evidence was refreshed.')
    return 0


def pascal_name(lab_id: str) -> str:
    return "".join(part[:1].upper() + part[1:] for part in lab_id.split("_") if part)


def runtime_source(namespace_name: str, class_name: str, lab_id: str) -> str:
    return f'''using UnityEngine;

namespace EMVR.Labs.{namespace_name}
{{
    /// <summary>Compile-safe entry point. Add domain behaviour behind this boundary.</summary>
    [DisallowMultipleComponent]
    public sealed class {class_name}Controller : MonoBehaviour
    {{
        public const string LabId = "{lab_id}";

        // Gate 4 intentionally contains no Common or domain API calls. Add only
        // signatures verified in the approved design during Gate 5.
    }}
}}
'''


def editor_source(namespace_name: str, class_name: str, lab_id: str, scene: str) -> str:
    menu_label = " ".join(part.capitalize() for part in lab_id.split("_"))
    return f'''using System;
using System.Collections.Generic;
using EMVR.Labs.{namespace_name};
using UnityEditor;
using UnityEditor.SceneManagement;
using UnityEngine;
using UnityEngine.SceneManagement;

namespace EMVR.Labs.{namespace_name}.Editor
{{
    public static class {class_name}SceneBuilder
    {{
        const string OutputScenePath = "{scene}";
        const string GeneratedRootName = "{class_name}_Generated";

        [MenuItem("Tools/EMVR/Labs/Build {menu_label}")]
        public static void BuildScene()
        {{
            if (EditorApplication.isPlayingOrWillChangePlaymode)
            {{
                EditorUtility.DisplayDialog("EMVR Lab Builder", "Exit Play Mode before building the lab scene.", "OK");
                return;
            }}

            if (!EditorSceneManager.SaveCurrentModifiedScenesIfUserWantsTo())
            {{
                return;
            }}

            bool outputExisted = AssetDatabase.LoadAssetAtPath<SceneAsset>(OutputScenePath) != null;
            Scene scene = default(Scene);
            List<string> capturedErrors = new List<string>();
            Application.LogCallback capture = delegate(string condition, string stackTrace, LogType type)
            {{
                if (type == LogType.Error || type == LogType.Exception || type == LogType.Assert)
                {{
                    capturedErrors.Add(condition);
                }}
            }};

            Application.logMessageReceived += capture;
            try
            {{
                if (!outputExisted)
                {{
                    EnsureAssetFolder(OutputScenePath);
                    scene = EditorSceneManager.NewScene(NewSceneSetup.EmptyScene, NewSceneMode.Single);
                }}
                else
                {{
                    scene = EditorSceneManager.OpenScene(OutputScenePath, OpenSceneMode.Single);
                }}

                GameObject root = GameObject.Find(GeneratedRootName);
                if (outputExisted && root == null)
                {{
                    throw new InvalidOperationException(
                        "Refusing to adopt an existing scene without the current-run marker root: "
                        + GeneratedRootName);
                }}
                if (root == null)
                {{
                    root = new GameObject(GeneratedRootName);
                }}

                if (root.GetComponent<{class_name}Controller>() == null)
                {{
                    root.AddComponent<{class_name}Controller>();
                }}

                if (capturedErrors.Count > 0)
                {{
                    throw new InvalidOperationException(
                        "Build emitted " + capturedErrors.Count + " error(s): "
                        + string.Join(" | ", capturedErrors.ToArray()));
                }}

                EditorSceneManager.MarkSceneDirty(scene);
                if (!EditorSceneManager.SaveScene(scene, OutputScenePath))
                {{
                    throw new InvalidOperationException("Unity could not save " + OutputScenePath);
                }}

                AssetDatabase.SaveAssets();
                Selection.activeGameObject = root;
            }}
            catch (Exception exception)
            {{
                if (outputExisted && AssetDatabase.LoadAssetAtPath<SceneAsset>(OutputScenePath) != null)
                {{
                    EditorSceneManager.OpenScene(OutputScenePath, OpenSceneMode.Single);
                }}
                else
                {{
                    EditorSceneManager.NewScene(NewSceneSetup.EmptyScene, NewSceneMode.Single);
                }}

                Debug.LogError("[{lab_id}] Build failed; no partial scene was accepted: " + exception);
                return;
            }}
            finally
            {{
                Application.logMessageReceived -= capture;
            }}

            Debug.Log("[{lab_id}] Blind scaffold scene built: " + OutputScenePath);
        }}

        static void EnsureAssetFolder(string assetPath)
        {{
            string folder = System.IO.Path.GetDirectoryName(assetPath).Replace('\\\\', '/');
            string current = "Assets";
            string[] parts = folder.Split('/');
            for (int i = 1; i < parts.Length; i++)
            {{
                string next = current + "/" + parts[i];
                if (!AssetDatabase.IsValidFolder(next))
                {{
                    AssetDatabase.CreateFolder(current, parts[i]);
                }}
                current = next;
            }}
        }}
    }}
}}
'''


def command_scaffold(args: argparse.Namespace) -> int:
    root = args.project_root.resolve()
    require_foundation(root)
    lab_id = require_lab_id(args.lab_id)
    state = load_current_state(root, lab_id)
    require_gate_approved(state, 3)
    if current_gate(state) != 4:
        raise RuntimeError(f"Scaffolding belongs to Gate 4, but current gate is {current_gate(state)}.")
    integrity_errors = protected_baseline_errors(root, state) + source_reference_errors(root, state)
    if integrity_errors:
        raise RuntimeError(
            "Scaffold blocked by protected run integrity:\n- "
            + "\n- ".join(integrity_errors)
        )
    errors, _warnings, _bundle = validate_contracts(root, lab_id)
    if errors:
        raise RuntimeError("Contracts are invalid. Run validate before scaffold.")
    if not state.get("design_approval", {}).get("approved"):
        raise RuntimeError("Design is not approved. Review design.md and run approve first.")

    class_name = pascal_name(lab_id)
    runtime = root / "UnityProject" / "Assets" / "Scripts" / "EMVR" / "Labs" / class_name / f"{class_name}Controller.cs"
    editor = root / "UnityProject" / "Assets" / "Editor" / class_name / f"{class_name}SceneBuilder.cs"
    guide = root / "LabSpecs" / lab_id / "implementation.md"
    output_scene = root / "UnityProject" / state["scene"]
    if output_scene.exists():
        raise RuntimeError(
            f"Output scene already exists before the current scaffold owns it: {output_scene}. "
            "Do not adopt or overwrite a donor/previous-run scene."
        )
    write_text(runtime, runtime_source(class_name, class_name, lab_id))
    write_text(editor, editor_source(class_name, class_name, lab_id, state["scene"]))
    write_text(guide, f'''# {lab_id} implementation handoff

Generated files:

- `{runtime.relative_to(root).as_posix()}`
- `{editor.relative_to(root).as_posix()}`

Reusable source references:

- Manifest: `{source_reference_relative_path(lab_id).as_posix()}`
- Resolve it at runtime with `python Tools/labflow/labflow.py source-references --lab-id {lab_id}`.
- The displayed absolute paths are temporary diagnostics. Never save them in source,
  contracts, evidence, or scene-building code. Reusable sources remain read-only.

Unity beginner handoff requirements:

1. Assume the user has never used Unity. Before every Unity-owned check, send a
   numbered click-by-click procedure; never send only `run Test Runner`, `Clear
   Console`, `run the Builder`, or `enter Play Mode`.
2. For compilation, first confirm the triangular Play button centered in the
   top toolbar is gray (Edit Mode), wait for the lower-right progress spinner to
   disappear, open `Window > General > Console`, click **Clear** at the Console
   toolbar's upper-left, run `Assets > Refresh`, and wait again. Success requires
   zero red compiler errors; on failure request a screenshot with the first red
   entry selected and its full details visible.
3. After Gate 5 test code exists, inspect its `.asmdef` and `[Test]` methods.
   Before asking the user to test, state the exact assembly, exact test names,
   and expected count. Direct the user to `Window > General > Test Runner`, note
   that the tab normally docks in the lower panel, click **EditMode**, search the
   exact assembly, expand it, select it, and click **Run Selected**. Success is
   every requested test green with the exact passed count and zero failures.
   If it fails, request Test Runner and Console screenshots. Do not enter Play
   Mode or run the scene Builder during EditMode tests.
4. During Gate 5, run the exact top-menu command
   `Tools > EMVR > Labs > Build {' '.join(part.capitalize() for part in lab_id.split('_'))}`
   only after it has been reduced to the neutral/minimal Gate 5 validation unit.
   Use it to obtain the button/spawn/visibility evidence. After Gate 5 approval,
   Gate 6 expands the same Builder to the complete integrated scene and runs it
   again, followed by `Tools > EMVR > Common > Validate Active Scene`.
5. Open Game view by clicking the **Game** tab beside **Scene** in the central
   editor area; fallback path: `Window > General > Game`. Enter Play Mode with
   the top-center triangular button and state that it should become blue. Test
   the desktop core flow before XR, then exit Play Mode so the button is gray.
6. Tell the user exactly which initial/completed Game View screenshots and
   Console counts/log lines to return. Follow the Skill reference
   `references/unity-beginner-handoff.md` for every Unity instruction.

    Record Gate 4 with `labflow record --scaffold-compile passed --note
    "<observed evidence>"`. At Gate 5, first run
    the mandatory-room importer, then
    `python .agents/skills/build-unity-vr-lab-blind/scripts/materialize_gate5_foundation.py
    --lab-id {lab_id}`. Preserve the original source. If an implementation defect
    affects this run, register, fix and retest the eligible compiled copy using the
    shared repair workflow. Run the exact three `EMVR.ReusableFoundation.Gate5.Tests`
    EditMode tests and a neutral button/spawn/visibility scene check, then record
    `--gate5-foundation passed`. Only after that foundation checkpoint passes,
    implement and record the smallest domain slice and its clean compile. Then
    rerun and re-record both evidence sets without another file change so their
    stored content digests describe the same final Gate 5 output.

The scaffold creates a new scene and adds only a generated root/controller. It
does not call Common or domain APIs before the Gate 3 signature audit is applied.
Import approved assets with `scripts/import_approved_asset_closure.py` into
`UnityProject/Assets/Generated/{lab_id}/ApprovedDependencies/`, record their
provenance, then implement every mandatory Common reuse row plus approved domain
objects and interactions. Keep fail-closed error capture around all generated
content: any build Error/Exception/Assert must abort before save and must not
print success. Never adopt an existing scene that lacks the generated marker
root. Do not declare the lab complete yet.
''')
    state["stage"] = "scaffold_ready"
    state["generated_files"] = [
        path.relative_to(root).as_posix() for path in (runtime, editor, guide)
    ]
    ensure_evidence(state)["scaffold_compile"] = "pending"
    save_state(root, lab_id, state)
    print(f"Scaffold generated for {lab_id}.")
    print(f"Unity menu: Tools > EMVR > Labs > Build {' '.join(part.capitalize() for part in lab_id.split('_'))}")
    return 0


def derived_stage(state: dict[str, Any]) -> str:
    if state.get("blocker_recovery", {}).get("active"):
        return "blocker_recovery"
    if workflow_is_complete(state):
        return "complete"
    if gate_is_approved(state, 6):
        return "accepted"
    evidence = ensure_evidence(state)
    if evidence.get("compile") == "passed" and evidence.get("scene_built") == "passed":
        return "scene_built"
    if evidence.get("compile") == "passed":
        return "unity_compiled"
    if (evidence.get("gate5_foundation") == "passed" and
            evidence.get("domain_slice") == "passed" and
            evidence.get("domain_compile") == "passed"):
        return "domain_slice_validated"
    if evidence.get("gate5_foundation") == "passed":
        return "gate5_foundation_validated"
    if evidence.get("domain_compile") == "passed":
        return "domain_compiled"
    if evidence.get("scaffold_compile") == "passed":
        return "scaffold_compiled"
    return state.get("stage", "unknown")


def next_action(root: Path, state: dict[str, Any]) -> str:
    if state.get("blocker_recovery", {}).get("active"):
        return "Diagnose and retest the current lab output or an eligible run-local shared implementation, record the repair, then verify the blocker at the same gate."
    if workflow_is_complete(state):
        if gate_readiness_errors(root, state, 8):
            return "Previously accepted content or handbooks changed. Reopen acceptance for Lab changes, or reopen-handbooks for document changes; revalidate and obtain renewed user confirmation."
        return "Workflow complete: Gate 6 user acceptance and Gate 8 handbook validation are recorded."
    gate = current_gate(state)
    readiness = gate_readiness_errors(root, state, gate)
    if not readiness:
        return (
            f"Gate {gate} ({GATE_NAMES[gate]}) is complete. Request approval; a clear "
            "progression response such as `继续`, `可以`, or `下一步` is sufficient. "
            "Make no next-gate changes while waiting."
        )
    if gate == 0:
        if ensure_evidence(state).get("boundary_verifier") != "passed":
            return "Run the release-level Builder Boundary and record the observed PASS."
        if not isinstance(state.get("protected_baseline"), dict):
            return (
                "Run `python Tools/labflow/labflow.py capture-gate0-baseline "
                f"--lab-id {state['lab_id']}` once."
            )
        return "Complete the safe prior-lessons review, or report any protected-baseline blocker shown above."
    if protected_baseline_errors(root, state) or source_reference_errors(root, state):
        return "Stop gate progression and inspect the reported integrity errors. Finish any pending run-local repair and retest it. Escalate changes to frozen originals and preserve the Gate 0 baseline."
    return {
        1: "Complete the Brief interview and Brief file in one work package, then submit it once for approval.",
        2: "Complete and validate all five contracts in one work package, then submit Gate 2 once for approval.",
        3: "Complete the full design/reuse/environment review in one work package, then submit it once for approval.",
        4: "Generate only the scaffold, run a clean Unity compile smoke test, and record scaffold-compile evidence before approval.",
        5: "Materialize and validate the immutable Gate 5 foundation first; only then implement the smallest domain closure and record foundation, domain-slice, and clean-compile evidence.",
        6: "Complete Unity compile/build, Common validation and Game View checks, present the result and deferrals for user acceptance. A clear progression reply such as 继续 accepts the ready Gate 6.",
        8: "Complete original Gate 8 in order: 8A verify independent student and developer manuals, then 8B increment the existing project handbook and review the entire PDF. Submit one Gate 8 confirmation after both pass.",
    }[gate]


def command_status(args: argparse.Namespace) -> int:
    root = args.project_root.resolve()
    lab_id = require_lab_id(args.lab_id)
    state = load_state(root, lab_id)
    workflow_mode = str(state.get("workflow_mode", "blind-rebuild"))
    try:
        validate_workspace_mode(root, lab_id, workflow_mode)
    except RuntimeError as error:
        payload = {
            "lab_id": lab_id,
            "workflow_mode": workflow_mode,
            "state_schema": state.get("schema_version", "missing"),
            "current_schema": CURRENT_STATE_SCHEMA,
            "current_gate": None,
            "gate_ready_for_approval": False,
            "gate_blockers": [str(error)],
            "next_action": "Create/open the prescribed workspace, then start or resume there.",
        }
        print(json.dumps(payload, ensure_ascii=False, indent=2))
        return 0
    if state.get("schema_version") != CURRENT_STATE_SCHEMA:
        payload = {
            "lab_id": lab_id,
            "state_schema": state.get("schema_version", "missing"),
            "current_schema": CURRENT_STATE_SCHEMA,
            "migration_required": True,
            "current_gate": None,
            "gate_ready_for_approval": False,
            "gate_blockers": [
                "Legacy workflow approvals cannot satisfy the current gate definitions."
            ],
            "next_action": (
                f"Run `python Tools/labflow/labflow.py migrate-state --lab-id {lab_id}`; "
                "then resume from the first invalidated gate."
            ),
        }
        print(json.dumps(payload, ensure_ascii=False, indent=2))
        return 0
    errors, warnings, _bundle = validate_contracts(root, lab_id)
    gate = current_gate(state)
    acceptance_recorded = gate_is_approved(state, 6)
    acceptance_errors = []
    materialization_errors = None
    if acceptance_recorded:
        materialization_errors = gate5_materialization_errors(root, lab_id)
        acceptance_errors.extend(materialization_errors)
        try:
            manual_tools().accepted_digest(root, state, type("ManualFlow", (), {
                "gate_is_approved": staticmethod(gate_is_approved),
                "gate5_lab_output_digest": staticmethod(gate5_lab_output_digest)}))
        except (OSError, ValueError, TypeError, KeyError, AttributeError) as error:
            acceptance_errors.append(str(error))
    accepted = acceptance_recorded and not acceptance_errors
    workflow_complete = workflow_is_complete(state)
    readiness = gate_readiness_errors(root, state, gate, materialization_errors=materialization_errors)
    workflow_complete = workflow_complete and accepted and not readiness
    stage = derived_stage(state)
    if not state.get("blocker_recovery", {}).get("active"):
        if acceptance_recorded and not accepted:
            stage = "acceptance_revalidation"
        elif stage == "complete" and not workflow_complete:
            stage = "handbooks_revalidation"
    payload = {
        "lab_id": lab_id,
        "workflow_mode": workflow_mode,
        "state_schema": state.get("schema_version", "missing"),
        "current_schema": CURRENT_STATE_SCHEMA,
        "legacy_state_requires_gate_reapproval": state.get("schema_version") != CURRENT_STATE_SCHEMA,
        "stage": stage,
        "accepted": accepted,
        "acceptance_recorded": acceptance_recorded,
        "acceptance_errors": acceptance_errors,
        "gate_sequence": list(GATE_SEQUENCE),
        "approved_gates": [n for n in GATE_SEQUENCE if gate_is_approved(state, n)],
        "blocker_recovery": state.get("blocker_recovery", {"active": None, "history": []}),
        "workflow_complete": workflow_complete,
        "current_gate": None if workflow_complete else gate,
        "current_gate_name": None if workflow_complete else GATE_NAMES[gate],
        "gate8_step": manual_tools().gate_step(root, state, type("ManualFlow", (), {"gate_is_approved": staticmethod(gate_is_approved), "gate5_lab_output_digest": staticmethod(gate5_lab_output_digest), "pascal_name": staticmethod(pascal_name)})) if gate == 8 and not workflow_complete else None,
        "gate_ready_for_approval": False if workflow_complete else not readiness,
        "gate_blockers": readiness,
        "gate_approvals": state.get("gate_approvals", {}),
        "contracts": {"ok": not errors, "errors": len(errors), "warnings": len(warnings)},
        "brief_confirmed": state.get("brief_confirmation", {}).get("confirmed", False),
        "design_approved": state.get("design_approval", {}).get("approved", False),
        "protected_baseline": state.get("protected_baseline"),
        "protected_maintenance": state.get("protected_maintenance", []),
        "source_references": state.get("source_references"),
        "evidence": state.get("evidence", {}),
        "next_action": next_action(root, state),
    }
    print(json.dumps(payload, ensure_ascii=False, indent=2))
    return 0


def command_record(args: argparse.Namespace) -> int:
    root = args.project_root.resolve()
    lab_id = require_lab_id(args.lab_id)
    state = load_current_state(root, lab_id)
    require_gate5_evidence_order(
        state,
        args.gate5_foundation,
        args.domain_slice,
        args.domain_compile,
    )
    groups: list[int] = []
    if args.boundary_verifier is not None:
        groups.append(0)
    if args.scaffold_compile is not None:
        groups.append(4)
    if args.gate5_foundation is not None or args.domain_slice is not None or args.domain_compile is not None:
        groups.append(5)
    if args.compile is not None or args.scene_built is not None:
        groups.append(6)
    if args.playtest is not None:
        groups.append(6)
    groups = sorted(set(groups))
    if len(groups) > 1:
        raise RuntimeError("One record command may contain evidence for only one gate.")
    if groups and not (args.note or "").strip():
        raise RuntimeError("Observed evidence requires a non-empty --note identifying the Unity check/result.")
    if groups:
        gate = groups[0]
        if gate > 0:
            require_gate_approved(state, previous_gate(gate))
        if current_gate(state) != gate:
            raise RuntimeError(f"Evidence belongs to Gate {gate}, but current gate is {current_gate(state)}.")

    evidence = ensure_evidence(state)
    for key in ("boundary_verifier", "scaffold_compile", "gate5_foundation", "domain_slice", "domain_compile", "compile", "scene_built", "playtest"):
        value = getattr(args, key)
        if value is not None:
            evidence[key] = value
    # Bind each observation separately. Recording a new scene check must never
    # refresh the digest of an earlier compile observation (or vice versa).
    for key in ('compile', 'scene_built'):
        value = getattr(args, key)
        if value is not None:
            if value == 'passed':
                evidence[key + '_content_digest'] = acceptance_content_digest(root, lab_id)
            else:
                evidence.pop(key + '_content_digest', None)
    if args.gate5_foundation == "passed":
        materialization_errors = gate5_materialization_errors(root, lab_id)
        materialization_errors.extend(approved_asset_import_errors(root, lab_id))
        materialization_errors.extend(room_scene_reuse_errors(root, state))
        materialization_errors.extend(xr_reuse_errors(root, state))
        if materialization_errors:
            raise RuntimeError(
                "Cannot record Gate 5 foundation as passed:\n- "
                + "\n- ".join(materialization_errors)
            )
        evidence["gate5_foundation_lab_output_digest"] = gate5_lab_output_digest(
            root, lab_id
        )
    elif args.gate5_foundation is not None:
        evidence.pop("gate5_foundation_lab_output_digest", None)
    for key in ('domain_slice', 'domain_compile'):
        value = getattr(args, key)
        if value is not None:
            if value == 'passed':
                evidence[key + '_lab_output_digest'] = gate5_lab_output_digest(root, lab_id)
            else:
                evidence.pop(key + '_lab_output_digest', None)
    # Retain a combined summary only when BOTH independently observed versions agree.
    if (all(evidence.get(k) == 'passed' for k in ('domain_slice', 'domain_compile'))
            and evidence.get('domain_slice_lab_output_digest')
            == evidence.get('domain_compile_lab_output_digest')
            == gate5_lab_output_digest(root, lab_id)):
        evidence['gate5_domain_lab_output_digest'] = evidence['domain_slice_lab_output_digest']
    else:
        evidence.pop('gate5_domain_lab_output_digest', None)
    if args.note:
        evidence.setdefault("notes", []).append({
            "recorded_at": utc_now(),
            "gate": groups[0] if groups else current_gate(state),
            "text": args.note.strip(),
        })
    failed_keys = [key for key in ("boundary_verifier", "scaffold_compile", "gate5_foundation", "domain_slice", "domain_compile", "compile", "scene_built", "playtest") if getattr(args, key) == "failed"]
    if failed_keys:
        kind = "code" if any("compile" in key for key in failed_keys) else "logic"
        begin_blocker(root, state, kind, args.note, failed_keys)
    state["stage"] = derived_stage(state)
    save_state(root, lab_id, state)
    print(f"Evidence recorded for {lab_id}; stage is now {state['stage']}.")
    print(f"Next: {next_action(root, state)}")
    return 0


def command_capture_gate0_baseline(args: argparse.Namespace) -> int:
    root = args.project_root.resolve()
    lab_id = require_lab_id(args.lab_id)
    state = load_current_state(root, lab_id)
    path = capture_gate0_protected_baseline(root, lab_id, state)
    print(f"Captured immutable Gate 0 run baseline: {path}")
    print("All later gates and blocker recovery preserve and check this original snapshot.")
    return 0


BLOCKER_KINDS = ("code", "logic", "protected-foundation")


def blocker_history_errors(root: Path, state: dict[str, Any]) -> list[str]:
    recovery = state.get("blocker_recovery", {})
    errors = []
    for index, item in enumerate(recovery.get("history", []), 1):
        expected = f"BuildEvidence/{state['lab_id']}/blocker-retrospectives/{index:04d}.json"
        if item.get("path") != expected or not (root / expected).is_file():
            errors.append("Blocker retrospective history is missing or has an invalid path.")
        elif file_sha256(root / expected) != item.get("sha256"):
            errors.append("Completed blocker retrospective history was modified.")
    lesson = recovery.get("lesson")
    if lesson:
        expected = f"KnowledgeBase/rebuild-lessons/{state['lab_id']}.md"
        if lesson.get("path") != expected or not (root / expected).is_file():
            errors.append("Current-run blocker lesson is missing or has an invalid path.")
        elif file_sha256(root / expected) != lesson.get("sha256"):
            errors.append("Previously recorded blocker lessons were modified.")
    return errors


def begin_blocker(root: Path, state: dict[str, Any], kind: str, note: str,
                  required_rechecks: list[str] | None = None) -> dict[str, Any]:
    """Record an observed blocker without approval, repair, or advancing its gate."""
    if kind not in BLOCKER_KINDS:
        raise RuntimeError("Unknown blocker kind.")
    note = validate_text_argument(note, "observed blocker note")
    if workflow_is_complete(state):
        raise RuntimeError("Completed runs cannot open new blocker recovery.")
    errors = blocker_history_errors(root, state)
    if errors:
        raise RuntimeError("\n".join(errors))
    recovery = state.setdefault("blocker_recovery", {"active": None, "history": []})
    active = recovery.get("active")
    gate = current_gate(state)
    if active:
        if active.get("gate") != gate:
            raise RuntimeError("Active blocker belongs to a different gate.")
        path = blocker_active_path(root, state)
        report = read_json(path)
        report.setdefault("observations", []).append({"at": utc_now(), "kind": kind, "note": note})
        active["required_rechecks"] = sorted(set(active.get("required_rechecks", [])) | set(required_rechecks or []))
        report["required_rechecks"] = active["required_rechecks"]
        write_json(path, report, force=True)
        return active
    if gate == 8 and 'contracts' not in (required_rechecks or []):
        scope = manual_tools().gate_step(root, state, handbook_flow_api())
        required_rechecks = sorted(set(required_rechecks or []) | {'handbooks_8a' if scope == '8A' else 'handbooks'})
    sequence = len(recovery.get("history", [])) + 1
    relative = f"BuildEvidence/{state['lab_id']}/blocker-retrospectives/{sequence:04d}.json"
    active = {"id": sequence, "gate": gate, "kind": kind, "path": relative,
              "required_rechecks": sorted(set(required_rechecks or [])),
              "resume_stage": state.get("stage", "boundary_review")}
    report = dict(active, lab_id=state["lab_id"], status="open", opened_at=utc_now(),
                  observations=[{"at": utc_now(), "kind": kind, "note": note}])
    write_json(root / relative, report)
    recovery["active"] = active
    return active


def blocker_active_path(root: Path, state: dict[str, Any]) -> Path:
    recovery = state.get("blocker_recovery", {})
    active = recovery.get("active")
    if not isinstance(active, dict):
        raise RuntimeError("There is no active blocker recovery.")
    sequence = len(recovery.get("history", [])) + 1
    expected = f"BuildEvidence/{state['lab_id']}/blocker-retrospectives/{sequence:04d}.json"
    if active.get("id") != sequence or active.get("path") != expected:
        raise RuntimeError("Active blocker path/sequence is invalid.")
    path = root / expected
    report = read_json(path)
    if any(report.get(k) != active.get(k) for k in ("id", "gate", "path", "required_rechecks")) or report.get("lab_id") != state["lab_id"] or report.get("status") != "open":
        raise RuntimeError("Active blocker report does not match its state registration.")
    return path


def handbook_flow_api():
    # Also works for maintainer importlib loaders that do not register sys.modules.
    return type('HandbookFlow', (), {'gate_is_approved': staticmethod(gate_is_approved),
        'gate5_lab_output_digest': staticmethod(gate5_lab_output_digest), 'pascal_name': staticmethod(pascal_name)})


def require_handbook_operation(root: Path, state: dict[str, Any]) -> None:
    if current_gate(state) != 8:
        raise RuntimeError('Handbook operations belong to original Gate 8 after Gate 6 acceptance.')
    active = state.get('blocker_recovery', {}).get('active')
    if active:
        blocker_active_path(root, state)
        if active.get('gate') != 8:
            raise RuntimeError('Recovery may only repair and verify its originating gate.')


def handbook_check_binding(root: Path, state: dict[str, Any], key: str) -> str:
    books = manual_tools().handbook_tools()
    errors = books.eight_a_errors(root, state, handbook_flow_api()) if key == 'handbooks_8a' else books.gate_errors(root, state, handbook_flow_api())
    if errors:
        raise RuntimeError('Handbook recheck failed: ' + '; '.join(errors))
    return books.require_a(root, state, handbook_flow_api()) if key == 'handbooks_8a' else books.approval_binding(root, state)


def record_handbook_recheck(root: Path, state: dict[str, Any], key: str) -> None:
    require_handbook_operation(root, state)
    digest = handbook_check_binding(root, state, key)
    active = state.get('blocker_recovery', {}).get('active')
    if active:
        state.setdefault('verification_rechecks', {})[key] = {'content_digest': digest,
            'incident_id': active['id'], 'checked_at': utc_now()}
        save_state(root, state['lab_id'], state)


def command_retrospective(args: argparse.Namespace) -> int:
    root = args.project_root.resolve()
    lab_id = require_lab_id(args.lab_id)
    state = load_current_state(root, lab_id)
    if not args.resolve:
        active = begin_blocker(root, state, args.kind, args.note or "")
        save_state(root, lab_id, state)
        print(f"Blocker recovery {active['id']:04d} opened at Gate {active['gate']}; remain at this gate.")
        print("Diagnose ownership, repair only authorized output, verify, then resolve the retrospective.")
        return 0
    path = blocker_active_path(root, state)
    recovery = state["blocker_recovery"]
    active = recovery["active"]
    if active["gate"] != current_gate(state):
        raise RuntimeError("Recovery must return to its originating gate.")
    errors = blocker_history_errors(root, state) + source_reference_errors(root, state)
    # Gate 0 may not have captured its baseline yet; resolving a Boundary failure
    # still requires a fresh foundation validation. Never suppress existing drift.
    if active["gate"] == 0 and not state.get("protected_baseline"):
        errors.extend(foundation_errors(root))
    else:
        errors.extend(protected_baseline_errors(root, state))
    if errors:
        raise RuntimeError("Cannot resolve recovery while integrity fails:\n- " + "\n- ".join(errors))
    required = set(active.get("required_rechecks", []))
    # Legacy incidents without a scope must pass the full Gate 8 check.
    if active['gate'] == 8 and not required:
        required.add('handbooks')
    for key in sorted(required):
        if key == "contracts":
            contract_errors, _warnings, _bundle = validate_contracts(root, lab_id)
            validation = state.get('last_contract_validation', {})
            if contract_errors or contract_validation_freshness_errors(root, state) or validation.get('incident_id') != active['id']:
                raise RuntimeError("Required contract recheck has not passed.")
            continue
        if key in ('handbooks_8a', 'handbooks'):
            digest = handbook_check_binding(root, state, key)
            proof = state.get('verification_rechecks', {}).get(key, {})
            if proof.get('incident_id') != active['id'] or proof.get('content_digest') != digest:
                raise RuntimeError('Run the handbook check command successfully for this incident and current content before resolving.')
            continue
        if ensure_evidence(state).get(key) != "passed":
            raise RuntimeError(f"Required recheck has not passed: {key}")
    if active["gate"] == 5 and required != {"contracts"}:
        errors = gate5_evidence_freshness_errors(root, state)
        if errors:
            raise RuntimeError("Cannot resolve with stale verification:\n- " + "\n- ".join(errors))
    if active['gate'] == 6 and required != {'contracts'}:
        errors = gate6_evidence_freshness_errors(root, state)
        if errors:
            raise RuntimeError('Cannot resolve with stale Gate 6 evidence: ' + '; '.join(errors))
    fields = {key: validate_text_argument(getattr(args, key) or "", key)
              for key in ("root_cause", "fix", "verification", "prevention", "lesson")}
    if any(re.search(r"\bTODO\b|replace_with", text, flags=re.I) for text in fields.values()):
        raise RuntimeError("Blocker resolution still contains placeholders.")
    for key in ("lesson", "prevention"):
        if re.search(r"[A-Za-z]:[\\/]|\\\\|/(?:Users|home)/", fields[key]):
            raise RuntimeError("Reusable lessons must not contain personal absolute paths.")
    lesson_relative = f"KnowledgeBase/rebuild-lessons/{lab_id}.md"
    lesson_path = root / lesson_relative
    old_lesson = lesson_path.read_text(encoding="utf-8") if lesson_path.exists() else ""
    if lesson_path.exists() and not recovery.get("lesson"):
        raise RuntimeError("Refusing to overwrite or append to an unowned existing lesson.")
    if not old_lesson:
        old_lesson = f"---\nlab_id: {lab_id}\nknowledge_kind: rebuild_lessons\nverified: true\n---\n\n# Verified blocker lessons\n"
    section = (f"\n## Blocker {active['id']:04d} — Gate {active['gate']}\n\n"
               f"{fields['lesson']}\n\nPrevention: {fields['prevention']}\n\n"
               f"Verified evidence: `{active['path']}`\n")
    report = read_json(path)
    report.update(fields, status="resolved", resolved_at=utc_now())
    # Keep earlier lesson bytes verbatim and roll back this transaction on an I/O
    # failure. A failed resolve never leaves half-written history or a closed gate.
    state_file = state_path(root, lab_id)
    originals = {p: p.read_bytes() if p.exists() else None for p in (lesson_path, path, state_file)}
    try:
        prefix = originals[lesson_path] if originals[lesson_path] is not None else old_lesson.encode("utf-8")
        lesson_path.parent.mkdir(parents=True, exist_ok=True)
        lesson_path.write_bytes(prefix + section.encode("utf-8"))
        write_json(path, report, force=True)
        recovery.setdefault("history", []).append({"id": active["id"], "gate": active["gate"],
            "path": active["path"], "sha256": file_sha256(path)})
        recovery["lesson"] = {"path": lesson_relative, "sha256": file_sha256(lesson_path)}
        recovery["active"] = None
        state["stage"] = active.get("resume_stage", "boundary_review")
        state["stage"] = derived_stage(state)
        save_state(root, lab_id, state)
    except Exception:
        for target, original in originals.items():
            if original is None:
                target.unlink(missing_ok=True)
            else:
                target.write_bytes(original)
        raise
    print(f"Blocker resolved and lesson appended; resume Gate {active['gate']}. No gate was approved.")
    return 0


def command_approve_gate(args: argparse.Namespace) -> int:
    root = args.project_root.resolve()
    lab_id = require_lab_id(args.lab_id)
    gate = args.gate
    note = validate_text_argument(args.note, "approval note")
    state = load_current_state(root, lab_id)
    if gate not in GATE_NAMES:
        raise RuntimeError(f"supported gates are {GATE_SEQUENCE}")
    if gate_is_approved(state, gate):
        raise RuntimeError(f"Gate {gate} is already approved.")
    if current_gate(state) != gate:
        raise RuntimeError(f"Current gate is {current_gate(state)}; cannot approve Gate {gate}.")
    if gate > 0:
        require_gate_approved(state, previous_gate(gate))
    readiness = gate_readiness_errors(root, state, gate)
    if readiness:
        raise RuntimeError(
            f"Gate {gate} ({GATE_NAMES[gate]}) is not ready for approval:\n- "
            + "\n- ".join(readiness)
        )

    if gate == 1:
        state["brief_confirmation"] = {
            "confirmed": True,
            "note": note,
            "confirmed_at": utc_now(),
        }
    elif gate == 3:
        state["design_approval"] = {
            "approved": True,
            "note": note,
            "approved_at": utc_now(),
        }
        state["stage"] = "design_approved"
    elif gate == 6:
        state["stage"] = "accepted"
    elif gate == 8:
        state["stage"] = "complete"

    if gate in (0, 1, 2, 3, 4, 5, 6):
        # Accumulate observed development facts before recording acceptance.
        manual_tools().handbook_tools().collect(root, state, type("MaterialFlow", (), {
            "current_gate": staticmethod(current_gate), "pascal_name": staticmethod(pascal_name)}))
    if gate == 6 and gate6_evidence_freshness_errors(root, state):
        raise RuntimeError('Lab content changed while preparing approval; revalidate before acceptance.')
    record_gate_approval(state, gate, note)
    if gate in (1, 3):
        scope = 'brief' if gate == 1 else 'design'
        state.setdefault('input_confirmations', {})[scope] = {'content_digest': input_confirmation_digest(root, lab_id, scope),
            'note': note, 'confirmed_at': utc_now()}
    if gate == 6:
        state["user_acceptance"]["content_digest"] = state['evidence']['compile_content_digest']
    if gate == 8:
        state["gate_approvals"]["8"]["handbooks_digest"] = manual_tools().approval_binding(root, state)
    save_state(root, lab_id, state)
    if gate == 8:
        print("Gate 8 handbooks approved. Workflow complete.")
    else:
        following = GATE_SEQUENCE[GATE_SEQUENCE.index(gate) + 1]
        if gate == 6:
            print("Gate 6 user acceptance recorded from the user's approval/progression response.")
            print("Next: Gate 8 generates and verifies the student Lab Manual from this accepted version, alongside the independent developer handbook; then increment the project handbook. Read confirmed Brief/contract metadata; never infer the course number from lab_id.")
        print(f"Gate {gate} approval recorded. Next response may execute Gate {following} only.")
    return 0


def command_reopen_handbooks(args: argparse.Namespace) -> int:
    root = args.project_root.resolve()
    lab_id = require_lab_id(args.lab_id)
    state = load_current_state(root, lab_id)
    note = validate_text_argument(args.note, "handbook revalidation reason")
    errors = protected_baseline_errors(root, state) + source_reference_errors(root, state)
    if errors:
        raise RuntimeError("; ".join(errors))
    if not gate_is_approved(state, 6) or state.get("blocker_recovery", {}).get("active"):
        raise RuntimeError("Handbook revalidation requires accepted Gate 6 and no active blocker.")
    old = state.get("gate_approvals", {}).pop("8", None)
    if old:
        state.setdefault("superseded_gate_approvals", []).append({"gate": 8, "approval": old, "reason": note})
    state["stage"] = "handbooks_revalidation"
    save_state(root, lab_id, state)
    print("Gate 8 reopened. Retain Gate 6 acceptance; revalidate both handbook steps and request joint confirmation.")
    return 0


def command_reopen_acceptance(args: argparse.Namespace) -> int:
    root = args.project_root.resolve()
    lab_id = require_lab_id(args.lab_id)
    state = load_current_state(root, lab_id)
    note = validate_text_argument(args.note, "revalidation reason")
    errors = protected_baseline_errors(root, state) + source_reference_errors(root, state)
    if errors:
        raise RuntimeError("; ".join(errors))
    if not gate_is_approved(state, 6):
        raise RuntimeError("Reopening acceptance requires prior Gate 6 acceptance.")
    report_path = None
    report = None
    originals = {state_path(root, lab_id): state_path(root, lab_id).read_bytes() if state_path(root, lab_id).exists() else None}
    recovery = state.get('blocker_recovery', {})
    active = recovery.get('active')
    if active:
        # An invalidated accepted version cannot satisfy handbook checks. Explicitly
        # backtrack, preserving the unverified incident instead of claiming it passed.
        old_digest = state.get('user_acceptance', {}).get('content_digest')
        if (active.get('gate') != 8 or current_gate(state) != 8 or not old_digest
                or old_digest == acceptance_content_digest(root, lab_id)):
            raise RuntimeError('An active blocker can be superseded only when Gate 8 accepted Lab content changed.')
        history_errors = blocker_history_errors(root, state)
        if history_errors:
            raise RuntimeError('; '.join(history_errors))
        report_path = blocker_active_path(root, state)
        originals[report_path] = report_path.read_bytes()
        report = read_json(report_path)
        report.update(status='superseded_by_reacceptance', superseded_at=utc_now(),
            supersession_reason=note, next_gate=6, verified=False,
            accepted_content_digest=old_digest, current_content_digest=acceptance_content_digest(root, lab_id))
        recovery['active'] = None
    for gate in (6, 8):
        old = state.get("gate_approvals", {}).pop(str(gate), None)
        if old:
            state.setdefault("superseded_gate_approvals", []).append({"gate": gate, "approval": old, "reason": note})
    state.setdefault("superseded_user_acceptance", []).append(state.pop("user_acceptance", {}))
    state.setdefault("superseded_scene_evidence", []).append({"evidence": dict(ensure_evidence(state)), "reason": note})
    ensure_evidence(state).update(compile="pending", scene_built="pending")
    for key in ("compile_content_digest", "scene_built_content_digest"):
        ensure_evidence(state).pop(key, None)
    state["stage"] = "acceptance_revalidation"
    try:
        if report_path:
            write_json(report_path, report, force=True)
            recovery.setdefault('history', []).append({'id': active['id'], 'gate': 8,
                'path': active['path'], 'sha256': file_sha256(report_path), 'status': 'superseded_by_reacceptance'})
        save_state(root, lab_id, state)
    except Exception:
        for path, content in originals.items():
            if content is None:
                path.unlink(missing_ok=True)
            else:
                path.write_bytes(content)
        raise
    print("Gate 6 reopened: revalidate changed content, then obtain user acceptance. Existing manuals require renewed checks.")
    return 0


def command_migrate_state(args: argparse.Namespace) -> int:
    root = args.project_root.resolve()
    lab_id = require_lab_id(args.lab_id)
    state = load_state(root, lab_id)
    old_schema = state.get("schema_version", "missing")
    if old_schema == CURRENT_STATE_SCHEMA:
        raise RuntimeError("Workflow state is already current; no migration is needed.")

    workflow_mode = str(state.get("workflow_mode", "blind-rebuild"))
    validate_workspace_mode(root, lab_id, workflow_mode)
    state["workflow_mode"] = workflow_mode
    state["source_references"] = ensure_source_reference_manifest(root, lab_id)

    evidence = ensure_evidence(state)
    state.setdefault("migration_history", []).append(
        {
            "from_schema": old_schema,
            "to_schema": CURRENT_STATE_SCHEMA,
            "migrated_at": utc_now(),
            "invalidated_gates": list(range(11)),
            "reason": (
                "Gate 0 now binds immutable repository-relative reusable-source references "
                "and captures a one-time protected run baseline; all gates require fresh review."
            ),
        }
    )
    state["gate_approvals"] = {}
    state["brief_confirmation"] = {
        "confirmed": False,
        "note": "",
        "confirmed_at": None,
    }
    state["design_approval"] = {
        "approved": False,
        "note": "",
        "approved_at": None,
    }
    state["protected_baseline"] = None
    for key in default_evidence():
        evidence[key] = "pending"
    evidence.pop("gate5_foundation_lab_output_digest", None)
    evidence.pop("gate5_domain_lab_output_digest", None)
    evidence.pop("notes", None)
    state.pop("last_contract_validation", None)
    state["stage"] = "boundary_review"
    save_state(root, lab_id, state)
    print(
        f"Migrated {lab_id} from schema {old_schema} to {CURRENT_STATE_SCHEMA}. "
        "All previous approvals/evidence were invalidated; resume at Gate 0."
    )
    return 0


def command_source_references(args: argparse.Namespace) -> int:
    root = args.project_root.resolve()
    lab_id = require_lab_id(args.lab_id)
    state = load_current_state(root, lab_id)
    validate_workspace_mode(root, lab_id, str(state.get("workflow_mode", "blind-rebuild")))
    print(json.dumps(resolved_source_references(root, state), ensure_ascii=False, indent=2))
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Contract-first workflow for Summer26 Unity VR labs.")
    parser.add_argument("--project-root", type=Path, default=Path(__file__).resolve().parents[2], help="Builder Pack root (defaults to this repository).")
    subparsers = parser.add_subparsers(dest="command", required=True)

    new = subparsers.add_parser(
        "new",
        help="Create a brief, portable read-only source references, design review, state, and five contracts.",
    )
    new.add_argument("--lab-id", required=True)
    new.add_argument("--title", required=True)
    new.add_argument("--manual-language", choices=["English", "简体中文"], default="", help="Draft language for exported handbooks")
    new.add_argument("--domain", required=True)
    new.add_argument("--scene", required=True)
    new.add_argument(
        "--mode",
        choices=WORKFLOW_MODES,
        default="blind-rebuild",
        help=(
            "blind-rebuild requires the fixed internal RebuildWorkspaces directory; "
            "integrated-development is for a Builder Pack embedded in a host project"
        ),
    )
    new.set_defaults(func=command_new)

    validate = subparsers.add_parser("validate", help="Validate all five contracts and cross-references.")
    validate.add_argument("--lab-id", required=True)
    validate.set_defaults(func=command_validate, recheck=False)
    recheck = subparsers.add_parser('recheck-contracts', help='Revalidate current contracts without advancing the gate; allowed during recovery.')
    recheck.add_argument('--lab-id', required=True)
    recheck.set_defaults(func=command_validate, recheck=True)
    reconfirm = subparsers.add_parser('reconfirm-inputs', help='Record actual renewed Brief/design confirmation without advancing or refreshing evidence.')
    reconfirm.add_argument('--lab-id', required=True)
    reconfirm.add_argument('--scope', choices=('brief', 'design'), required=True)
    reconfirm.add_argument('--note', required=True)
    reconfirm.set_defaults(func=command_reconfirm_inputs)

    scaffold = subparsers.add_parser("scaffold", help="Generate runtime and clean-scene builder C# skeletons.")
    scaffold.add_argument("--lab-id", required=True)
    scaffold.set_defaults(func=command_scaffold)

    status = subparsers.add_parser("status", help="Show workflow gates, evidence, and next action.")
    status.add_argument("--lab-id", required=True)
    status.set_defaults(func=command_status)

    source_references = subparsers.add_parser(
        "source-references",
        help=(
            "Validate the immutable per-Lab reference manifest and print runtime-only "
            "absolute paths resolved from the current Builder Pack root."
        ),
    )
    source_references.add_argument("--lab-id", required=True)
    source_references.set_defaults(func=command_source_references)

    migrate_state = subparsers.add_parser(
        "migrate-state",
        help="Migrate a legacy run and invalidate approvals affected by newer gate rules.",
    )
    migrate_state.add_argument("--lab-id", required=True)
    migrate_state.set_defaults(func=command_migrate_state)

    record = subparsers.add_parser("record", help="Record evidence from user-owned Unity checks.")
    record.add_argument("--lab-id", required=True)
    record.add_argument("--boundary-verifier", dest="boundary_verifier", choices=RESULT_VALUES)
    record.add_argument("--scaffold-compile", dest="scaffold_compile", choices=RESULT_VALUES)
    record.add_argument("--gate5-foundation", dest="gate5_foundation", choices=RESULT_VALUES)
    record.add_argument("--domain-slice", dest="domain_slice", choices=RESULT_VALUES)
    record.add_argument("--domain-compile", dest="domain_compile", choices=RESULT_VALUES)
    record.add_argument("--compile", choices=RESULT_VALUES)
    record.add_argument("--scene-built", dest="scene_built", choices=RESULT_VALUES)
    record.add_argument("--playtest", choices=RESULT_VALUES, help="Optional Gate 6 observation; no separate Gate 7.")
    record.add_argument("--note")
    record.set_defaults(func=command_record)

    capture_baseline = subparsers.add_parser(
        "capture-gate0-baseline",
        help="Freeze the per-run protected-file snapshot once during Gate 0 after Builder Boundary passes.",
    )
    capture_baseline.add_argument("--lab-id", required=True)
    capture_baseline.set_defaults(func=command_capture_gate0_baseline)

    retrospective = subparsers.add_parser(
        "retrospective",
        help="Open/resolve automatic code or logic blocker recovery at the current gate.",
    )
    retrospective.add_argument("--lab-id", required=True)
    retrospective.add_argument("--kind", choices=BLOCKER_KINDS, default="logic")
    retrospective.add_argument("--note")
    retrospective.add_argument("--resolve", action="store_true")
    for field in ("root-cause", "fix", "verification", "prevention", "lesson"):
        retrospective.add_argument("--" + field)
    retrospective.set_defaults(func=command_retrospective)

    approve_gate = subparsers.add_parser(
        "approve-gate",
        help="Record direct or semantic user approval for exactly the current completed gate.",
    )
    approve_gate.add_argument("--lab-id", required=True)
    approve_gate.add_argument("--gate", required=True, type=int, choices=GATE_SEQUENCE)
    approve_gate.add_argument("--note", required=True)
    approve_gate.set_defaults(func=command_approve_gate)
    reopen = subparsers.add_parser("reopen-acceptance", help="Invalidate old acceptance after a teaching/operation change; no automatic approval.")
    reopen.add_argument("--lab-id", required=True)
    reopen.add_argument("--note", required=True)
    reopen.set_defaults(func=command_reopen_acceptance)
    handbooks_reopen = subparsers.add_parser("reopen-handbooks", help="Revalidate revised documents without inventing a new Lab acceptance.")
    handbooks_reopen.add_argument("--lab-id", required=True)
    handbooks_reopen.add_argument("--note", required=True)
    handbooks_reopen.set_defaults(func=command_reopen_handbooks)
    return parser


def main() -> int:
    parser = build_parser()
    args = parser.parse_args()
    try:
        return args.func(args)
    except RuntimeError as error:
        print(f"ERROR: {error}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
