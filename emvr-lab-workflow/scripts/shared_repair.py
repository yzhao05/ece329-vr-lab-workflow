"""Record edits to the shared Unity sources compiled in one Builder run."""
import argparse
import hashlib
import json
from pathlib import Path
import stat
import tempfile
import uuid

from workspace import (BASE, builder_command, labflow, lock, native_path, native_shared_repairs,
                       publish_directory, valid_id, write_bytes, write_json)


def digest(data):
    return hashlib.sha256(data).hexdigest()


def read_record(path):
    return json.loads(path.read_text(encoding="utf-8"))


def evidence_path(path):
    if path.resolve() != path or (path.is_file() and path.stat().st_nlink != 1):
        raise ValueError(f"Unexpected link in shared repair evidence: {path}")
    return path


def allow_workspace_edits(pack, entries, writable):
    for entry in entries:
        if entry.get("read_only"):
            target = pack / entry["path"]
            mode = target.stat().st_mode
            target.chmod(mode | stat.S_IWUSR if writable else mode & ~stat.S_IWUSR)


def read_draft(pending, pack, lab, gate):
    record = read_record(evidence_path(pending / "draft.json"))
    if (not isinstance(record, dict) or type(record.get("schema")) is not int or record["schema"] != 1
            or record.get("lab_id") != lab or type(record.get("gate")) is not int or record["gate"] != gate
            or type(record.get("sequence")) is not int or record["sequence"] < 1
            or not isinstance(record.get("problem"), str) or not record["problem"].strip()
            or not isinstance(record.get("files"), list) or not record["files"]):
        raise ValueError("Invalid pending shared repair for this run and gate.")
    seen = set()
    for entry in record["files"]:
        if not isinstance(entry, dict) or type(entry.get("read_only")) is not bool:
            raise ValueError("Invalid pending shared source metadata.")
        name = entry.get("path")
        native_shared_repairs().original_source(pack, lab, name)
        if name.casefold() in seen:
            raise ValueError(f"Duplicate pending shared source: {name}")
        seen.add(name.casefold())
    return record


def begin(pack, lab, gate, baseline, folder, files, problem):
    rules = native_shared_repairs()
    pending = folder / ".pending"
    names = sorted({name.replace("\\", "/") for name in files})
    for name in names:
        rules.original_source(pack, lab, name)
    if len({str(Path(name)).casefold() for name in names}) != len(names):
        raise ValueError("Select each shared source only once.")
    if pending.exists():
        draft = read_draft(pending, pack, lab, gate)
        if (draft["problem"] == problem
                and [entry["path"] for entry in draft["files"]] == names):
            allow_workspace_edits(pack, draft["files"], True)
            return {"pending": True, "sequence": draft["sequence"], "files": names}
        raise ValueError("Another shared repair is pending. Finish it or restore and cancel it first.")
    history = rules.verified_repairs(pack, lab)
    previous = {f["path"]: f["after_sha256"] for item in history for f in item["files"]}
    folder.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=folder) as temporary:
        draft_dir = Path(temporary) / "draft"
        entries = []
        for name in names:
            source = rules.original_source(pack, lab, name)
            original = digest(source.read_bytes())
            frozen = baseline.get(source.relative_to(pack).as_posix(), {})
            if frozen.get("sha256", "").lower() != original:
                raise ValueError(f"Shared original differs from the Gate 0 baseline: {source}")
            target = pack / name
            if target.stat().st_nlink > 1 or target.samefile(source):
                raise ValueError(f"Make an independent workspace copy before editing: {name}")
            data = target.read_bytes()
            before = digest(data)
            if before != previous.get(name, original):
                raise ValueError(f"Restore the last verified bytes before starting the repair: {name}")
            write_bytes(draft_dir / "before" / name, data)
            entries.append({"path": name, "before_sha256": before,
                            "read_only": not bool(target.stat().st_mode & stat.S_IWUSR)})
        number = len(history) + 1
        write_json(draft_dir / "draft.json", {"schema": 1, "lab_id": lab, "gate": gate,
                   "sequence": number, "problem": problem, "files": entries})
        publish_directory(draft_dir, pending)
    allow_workspace_edits(pack, entries, True)
    return {"pending": True, "sequence": number, "files": names}


def close_repair(pack, lab, gate, baseline, folder, retest):
    rules = native_shared_repairs()
    pending = folder / ".pending"
    if not pending.is_dir():
        history = rules.verified_repairs(pack, lab)
        if retest and history and history[-1]["gate"] == gate and history[-1]["retest"] == retest:
            return {"pending": False, "sequence": history[-1]["sequence"]}
        raise ValueError("No pending shared repair for this lab.")
    record = read_draft(pending, pack, lab, gate)
    history = rules.verified_repairs(pack, lab, check_current=False)
    if record["sequence"] != len(history) + 1:
        raise ValueError("Pending shared repair does not match this run and gate.")
    previous = {f["path"]: f["after_sha256"] for item in history for f in item["files"]}
    changed = []
    for entry in record["files"]:
        name = entry["path"]
        original = rules.original_source(pack, lab, name)
        before = digest(evidence_path(pending / "before" / name).read_bytes())
        original_sha = digest(original.read_bytes())
        if baseline.get(original.relative_to(pack).as_posix(), {}).get("sha256") != original_sha.upper():
            raise ValueError(f"Shared original differs from the Gate 0 baseline: {name}")
        if before != entry.get("before_sha256") or before != previous.get(name, original_sha):
            raise ValueError(f"Shared repair before-image no longer matches the run history: {name}")
        data = (pack / name).read_bytes()
        after = digest(data)
        if before != after:
            if retest is None:
                raise ValueError(f"Restore these workspace bytes from the before snapshot before cancelling: {name}")
            write_bytes(evidence_path(pending / "after" / name), data)
            changed.append({**entry, "after_sha256": after})
    if retest is not None and not changed:
        raise ValueError("No shared source changed. Restore and cancel this repair if it is no longer needed.")
    # A crash leaves either the original editable draft or a complete receipt.
    selected = {entry["path"] for entry in record["files"]}
    for name, expected in previous.items():
        if name not in selected and digest((pack / name).read_bytes()) != expected:
            raise ValueError(f"Previously verified shared source changed outside this repair: {name}")
    if retest is None:
        destination = folder / (".cancelled-" + uuid.uuid4().hex)
    else:
        write_json(evidence_path(pending / "receipt.json"), {**record, "retest": retest, "files": changed})
        destination = folder / f"{record['sequence']:04d}"
    try:
        allow_workspace_edits(pack, record["files"], False)
        publish_directory(pending, destination)
    except OSError:
        if pending.is_dir():
            allow_workspace_edits(pack, record["files"], True)
        raise
    if retest is None:
        return {"pending": False, "cancelled": True}
    rules.verified_repairs(pack, lab)
    return {"pending": False, "sequence": record["sequence"], "files": [item["path"] for item in changed]}


def run_shared_repair(pack, action, arguments):
    parser = argparse.ArgumentParser(prog=f"builder.py PACK {action}")
    parser.add_argument("--lab-id", type=valid_id, required=True)
    if action == "begin-shared-repair":
        parser.add_argument("--file", action="append", required=True)
        parser.add_argument("--problem", required=True)
    if action == "finish-shared-repair":
        parser.add_argument("--retest", required=True)
    args = parser.parse_args(arguments)
    pack = native_path(pack.resolve())
    lab = args.lab_id
    base = native_path(BASE.resolve())
    if pack.is_relative_to(base):
        marker = pack / ".emvr-workspace.json"
        if (pack != base / "RebuildWorkspaces" / ("EMVR_Blind_Rebuild_" + lab)
                or not marker.is_file() or read_record(marker).get("lab_id") != lab):
            raise ValueError("Use the isolated Builder workspace for this experiment.")
    evidence = pack / "BuildEvidence" / lab
    if not (pack / "LabSpecs" / lab / "workflow_state.json").is_file():
        raise ValueError("Builder run not found.")
    if not Path(builder_command(pack)[1]).with_name("shared_repairs.py").is_file():
        raise ValueError("This workspace's Builder verifier needs the shared repair update.")
    folder = evidence / "shared-repairs"
    mutex = evidence / "approval-turns/approve.lock"
    if folder.resolve() != folder or mutex.resolve() != mutex:
        raise ValueError("Unexpected redirected shared repair workspace.")
    with lock(mutex):
        status = json.loads(labflow(pack, "status", "--lab-id", lab))
        gate = status.get("current_gate")
        if gate not in range(7) or status.get("gate_approvals", {}).get("6", {}).get("approved"):
            raise ValueError("Record shared repairs before Gate 6 acceptance.")
        baseline = native_shared_repairs().baseline_files(pack, lab)
        if action == "begin-shared-repair":
            if not args.problem.strip():
                raise ValueError("Describe the observed shared-code problem.")
            result = begin(pack, lab, gate, baseline, folder, args.file, args.problem.strip())
        else:
            retest = args.retest.strip() if action == "finish-shared-repair" else None
            if retest == "":
                raise ValueError("Provide the actual successful retest steps and observed results.")
            result = close_repair(pack, lab, gate, baseline, folder, retest)
        return {**result, "lab_id": lab, "gate": gate, "workspace": str(pack)}
