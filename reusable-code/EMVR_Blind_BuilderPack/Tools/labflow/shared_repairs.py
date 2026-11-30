"""Verify reviewable edits to a lab's compiled copies of shared Unity code."""
import hashlib
import json
import os
from pathlib import Path, PurePosixPath
import re
import sys


COMMON = "UnityProject/LocalPackages/com.emvr.lab-common"
MIRROR = "LocalPackages/com.emvr.lab-common"
FOUNDATION = "ReusableFoundation/Gate5MinimalSlice/Source"


def _root(path):
    path = Path(path).resolve()
    if os.name == "nt" and not str(path).startswith("\\\\?\\"):
        raw = str(path)
        return Path("\\\\?\\UNC\\" + raw[2:] if raw.startswith("\\\\") else "\\\\?\\" + raw)
    return path


def _checked(path):
    if path.resolve() != path:
        raise ValueError(f"Unexpected linked shared repair path: {path}")
    return path


def _file(path):
    if not _checked(path).is_file() or path.stat().st_nlink != 1:
        raise ValueError(f"Expected an existing, unlinked file: {path}")
    return path


def _sha(path):
    return hashlib.sha256(_file(path).read_bytes()).hexdigest()


def _lab(lab_id):
    if not isinstance(lab_id, str) or not re.fullmatch(r"[a-z][a-z0-9_]{2,63}", lab_id):
        raise ValueError("Invalid shared repair lab ID.")
    return lab_id


def original_source(root, lab_id, relative):
    """Resolve the read-only original for an existing run-local implementation."""
    root = _root(root)
    _lab(lab_id)
    if (not isinstance(relative, str) or not relative.endswith(".cs") or ":" in relative
            or "\\" in relative or ".." in PurePosixPath(relative).parts or PurePosixPath(relative).as_posix() != relative):
        raise ValueError(f"Invalid shared implementation path: {relative}")
    prefixes = ((COMMON, MIRROR), (f"UnityProject/Assets/Generated/{lab_id}/Gate5Foundation", FOUNDATION))
    for target, source in prefixes:
        if not relative.startswith(target + "/"):
            continue
        sub = PurePosixPath(relative[len(target) + 1:])
        if (sub.parts[0] not in ("Runtime", "Editor")
                or any(part.casefold() in {"validation", "tests"} for part in sub.parts)
                or (target == COMMON and sub.parts[:2] == ("Editor", "Samples")
                    and sub.name.endswith("ValidationSceneBuilder.cs"))):
            break
        _file(root / relative)
        return _file(root / source / sub)
    raise ValueError(f"Outside this run's shared Runtime/Editor C# implementations: {relative}")


def baseline_files(root, lab):
    state = json.loads(_file(root / "LabSpecs" / lab / "workflow_state.json").read_text("utf-8-sig"))
    baseline = (state.get("protected_baseline") or {}) if isinstance(state, dict) else {}
    relative = f"BuildEvidence/{lab}/gate0-protected-baseline.json"
    if not isinstance(baseline, dict) or baseline.get("path") != relative:
        raise ValueError("Shared repair requires the original registered Gate 0 baseline.")
    content = _file(root / relative).read_bytes()
    if baseline.get("sha256") != hashlib.sha256(content).hexdigest().upper():
        raise ValueError("Shared repair requires the original registered Gate 0 baseline.")
    data = json.loads(content.decode("utf-8-sig"))
    if not isinstance(data, dict) or data.get("lab_id") != lab or not isinstance(data.get("files"), dict):
        raise ValueError("Shared repair baseline does not identify this lab's files.")
    return data["files"]


def verified_repairs(root, lab_id, *, check_current=True):
    root = _root(root)
    archive = _checked(root / "BuildEvidence" / _lab(lab_id) / "shared-repairs")
    if not archive.exists():
        return []
    folders = sorted((p for p in archive.iterdir() if p.name.isascii() and p.name.isdecimal()),
                     key=lambda p: int(p.name))
    if not folders:
        return []
    baseline = baseline_files(root, lab_id)
    receipts, latest = [], {}
    for sequence, folder in enumerate(folders, 1):
        if folder.name != f"{sequence:04d}" or not _checked(folder).is_dir():
            raise ValueError("Shared repair receipt sequence is incomplete.")
        record = json.loads(_file(folder / "receipt.json").read_text("utf-8-sig"))
        if (not isinstance(record, dict) or type(record.get("schema")) is not int or record["schema"] != 1
                or record.get("lab_id") != lab_id or type(record.get("sequence")) is not int or record["sequence"] != sequence
                or type(record.get("gate")) is not int or record["gate"] not in range(7)
                or not all(isinstance(record.get(k), str) and record[k].strip() for k in ("problem", "retest"))
                or not isinstance(record.get("files"), list) or not record["files"]):
            raise ValueError(f"Invalid shared repair receipt: {folder.name}")
        seen = set()
        for change in record["files"]:
            path = change.get("path") if isinstance(change, dict) else None
            original = original_source(root, lab_id, path)
            frozen = baseline.get(original.relative_to(root).as_posix())
            first = _sha(original)
            if not isinstance(frozen, dict) or frozen.get("sha256") != first.upper():
                raise ValueError(f"Shared repair original differs from the Gate 0 baseline: {path}")
            before, after = _sha(folder / "before" / path), _sha(folder / "after" / path)
            if (path in seen or before == after or change.get("before_sha256") != before
                    or change.get("after_sha256") != after or before != latest.get(path, first)):
                raise ValueError(f"Shared repair snapshots or chain do not match: {path}")
            seen.add(path)
            latest[path] = after
        receipts.append(record)
    if check_current:
        for path, after in latest.items():
            if _sha(root / path) != after:
                raise ValueError(f"Shared implementation changed since its last verified repair: {path}")
    return receipts


def inventory_common(root):
    """Use the original for release inventory only after checking every working copy."""
    root = _root(root)
    common = root / COMMON
    states = list((root / "LabSpecs").glob("*/workflow_state.json"))
    if len(states) != 1:
        return common
    lab = states[0].parent.name
    repairs = root / "BuildEvidence" / lab / "shared-repairs"
    if (repairs / ".pending").exists():
        raise ValueError("Finish the pending shared implementation repair and its retest.")
    verified = {c["path"] for r in verified_repairs(root, lab) for c in r["files"] if c["path"].startswith(COMMON + "/")}
    if not verified:
        return common
    mirror = root / MIRROR
    paths = {p.relative_to(common) for p in common.rglob("*") if p.is_file()}
    if paths != {p.relative_to(mirror) for p in mirror.rglob("*") if p.is_file()}:
        raise ValueError("Shared repair changed the Common package file inventory.")
    for sub in paths:
        if f"{COMMON}/{sub.as_posix()}" not in verified and _sha(common / sub) != _sha(mirror / sub):
            raise ValueError(f"Unregistered Common change: {sub}")
    return mirror


if __name__ == "__main__":
    try:
        selected = inventory_common(Path(sys.argv[1]))
        print(selected.relative_to(_root(Path(sys.argv[1]))).as_posix())
    except (OSError, ValueError) as error:
        sys.exit(str(error))
