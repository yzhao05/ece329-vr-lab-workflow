"""Shared package locations, atomic file writes and native Builder commands."""
import base64
import hashlib
from contextlib import contextmanager
from functools import lru_cache
import importlib.util
import io
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import time
import zipfile

SKILL = Path(__file__).resolve().parents[1]
ROOT = SKILL.parent
SNAPSHOT_VERSION = 2
DEFAULT_STATE = ROOT / "state" if (ROOT / "state").is_dir() else SKILL / "state"
BASE = ROOT / "reusable-code/EMVR_Blind_BuilderPack"


def dump(data):
    return json.dumps(data, ensure_ascii=False, indent=2)


def write_json(path, data):
    write_text(path, dump(data))


def write_text(path, content):
    write_bytes(path, content.encode("utf-8"))


def write_bytes(path, content):
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = None
    try:
        with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as stream:
            tmp = Path(stream.name)
            stream.write(content)
        os.replace(tmp, path)
    finally:
        if tmp is not None:
            tmp.unlink(missing_ok=True)



@contextmanager
def lock(path):
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a+b") as handle:
        handle.seek(0)
        if os.name == "nt":
            import msvcrt
            msvcrt.locking(handle.fileno(), msvcrt.LK_LOCK, 1)
        else:
            import fcntl
            fcntl.flock(handle.fileno(), fcntl.LOCK_EX)
        yield  # Closing the file releases the process lock, including on failure.


def valid_id(value):
    if not re.fullmatch(r"[A-Za-z0-9_-]{1,80}", value):
        raise ValueError("Invalid design ID")
    return value


def native_path(path):
    """Preserve deep Unity asset paths on Windows installations using MAX_PATH."""
    raw = str(path.absolute())
    if os.name != "nt" or raw.startswith("\\\\?\\"):
        return path
    if raw.startswith("\\\\"):
        return Path("\\\\?\\UNC\\" + raw[2:])
    return Path("\\\\?\\" + raw)


def publish_directory(staged, target):
    """Atomically publish after Windows releases transient staging-file handles."""
    for attempt in range(6):
        try:
            staged.rename(target)
            return
        except PermissionError as error:
            if getattr(error, "winerror", None) not in (5, 32, 33) or attempt == 5:
                raise
            time.sleep(0.1 * 2**attempt)


@lru_cache(maxsize=1)
def native_shared_repairs():
    path = BASE / "Tools/labflow/shared_repairs.py"
    spec = importlib.util.spec_from_file_location("emvr_shared_repairs", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def builder_command(pack, *args):
    pack = native_path(pack)
    script = pack / "Tools/labflow/labflow.py"
    # Previously published runs freeze their own tools at Gate 0. Use the
    # compatible reader for that exact release without rewriting frozen bytes.
    if hashlib.sha256(script.read_bytes()).hexdigest() in {
        "d86e54ca5488871ac79a6921c17efcd751d6c086fdcf8d86e5e6980a174c19f6",
        "1a35f936eebcba80e68d9e82da4ef3fbe3765ccb8f20510547dc7ec81c1cfbaa",
        "8fcef33934a3b7435d73292900bfe2480f45d562d024cc9605c2881d1a7a2c2b",
        "791c6930f3b54b88618a974a42752bfd206cad51d2dadfaacc543a418b3ca55a",
    }:
        script = BASE / "Tools/labflow/labflow.py"
    return [sys.executable, str(script), "--project-root", str(pack), *args]


def labflow(pack, *args):
    pack = native_path(pack)
    command = builder_command(pack, *args)
    proc = subprocess.run(command, cwd=pack, encoding="utf-8", capture_output=True,
                          env={**os.environ, "PYTHONUTF8": "1", "PYTHONDONTWRITEBYTECODE": "1"})
    if proc.returncode:
        raise ValueError((proc.stderr or proc.stdout).strip())
    return proc.stdout


def run_directory(state, key, fingerprint):
    digest = hashlib.sha256((key + ":" + fingerprint).encode("utf-8")).digest()
    name = base64.b32encode(digest).decode("ascii").rstrip("=").lower()
    return state / "builds" / name / BASE.name


def recap_path(pack, lab_id, status, *, canonical=False):
    contract = pack / "LabSpecs" / valid_id(lab_id) / "design-input/builder-gate1-input.json"
    document = json.loads(contract.read_text(encoding="utf-8-sig")).get("document", {}) if contract.is_file() else {}
    if document.get("source_design_id"):
        folder = Path(valid_id(document["source_design_id"]))
        fingerprint = (document.get("source_design") or {}).get("fingerprint")
    else:
        folder = Path("builder") / lab_id
        fingerprint = (status.get("evidence") or {}).get("compile_content_digest")
    if not isinstance(fingerprint, str) or not re.fullmatch(r"[0-9a-fA-F]{64}", fingerprint):
        raise ValueError("Cannot locate the accepted revision for the Gate 8 retrospective.")
    base = Path("knowledge/newknowledge") / folder / (fingerprint + ".md")
    if not canonical:
        record = recap_location(pack, lab_id, status, base)
        if "variant" in record:
            return base.with_name("run-" + record["variant"] + ".md")
    return base


def recap_location(pack, lab_id, status, base):
    marker = upload_marker(pack, lab_id).with_name("gate8-retrospective.location.json")
    try:
        record = json.loads(marker.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return {}
    if not isinstance(record, dict):
        raise ValueError("Invalid Gate 8 retrospective location record.")
    if record.get("base") != base.as_posix() or record.get("build") != status["evidence"]["compile_content_digest"]:
        return {}
    for key in ("variant", "repair_digest", "shared_digest"):
        if key in record and (not isinstance(record[key], str) or not re.fullmatch(r"[0-9a-f]{64}", record[key])):
            raise ValueError("Invalid Gate 8 retrospective location record.")
    return record


def repair_path(lab_id, digest):
    return Path("knowledge/newknowledge/self-repairs") / valid_id(lab_id) / (digest + ".md")


def recap_repairs(pack, lab_id, status):
    base = recap_path(pack, lab_id, status, canonical=True)
    digest = recap_location(pack, lab_id, status, base).get("repair_digest")
    return [repair_path(lab_id, digest)] if digest else []


def shared_bundle_path(lab_id, digest):
    return repair_path(lab_id, digest).with_name("shared-" + digest + ".zip")


def shared_repair_files(pack, lab_id, status):
    base = recap_path(pack, lab_id, status, canonical=True)
    digest = recap_location(pack, lab_id, status, base).get("shared_digest")
    return [shared_bundle_path(lab_id, digest)] if digest else []


def shared_archive_ready(pack, lab_id, files, reports):
    evidence = pack / "BuildEvidence" / valid_id(lab_id) / "shared-repairs"
    if (evidence / ".pending").exists():
        return False
    if not all(knowledge_target(path).is_file() for path in reports):
        return False
    if files:
        return all(knowledge_target(path).is_file() for path in files)
    # A native-only Gate 8 acceptance still needs the unified delivery step.
    return not (evidence / "0001").is_dir()


def shared_repair_bundle(pack, lab_id):
    folder = pack / "BuildEvidence" / valid_id(lab_id) / "shared-repairs"
    if not folder.exists():
        return b"", ""
    if (folder / ".pending").exists():
        raise ValueError("Finish the pending shared repair and record its retest before Gate 8.")
    records = native_shared_repairs().verified_repairs(pack, lab_id)
    if not records:
        return b"", ""
    summary = []
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as bundle:
        def add(entry, data):
            # Stable timestamps, permissions and member order make retries reproducible.
            info = zipfile.ZipInfo(entry)
            info.create_system = 3
            info.external_attr = 0o100644 << 16
            bundle.writestr(info, data, compress_type=zipfile.ZIP_DEFLATED)

        for record in records:
            sequence = f"{record['sequence']:04d}"
            archived = folder / sequence
            receipt = (archived / "receipt.json").read_bytes()
            if json.loads(receipt.decode("utf-8-sig")) != record:
                raise ValueError(f"Shared repair receipt changed while packaging: {sequence}")
            add(sequence + "/receipt.json", receipt)
            summary.extend([f"### Gate {record['gate']} · {sequence}", "", record["problem"], "",
                            record["retest"], ""])
            for item in sorted(record["files"], key=lambda f: f["path"]):
                path = item["path"]
                summary.append(f"- `{path}`")
                for side in ("before", "after"):
                    member = archived / side / path
                    if member.resolve() != member:
                        raise ValueError(f"Unexpected redirected shared repair source: {member}")
                    data = member.read_bytes()
                    if hashlib.sha256(data).hexdigest() != item[side + "_sha256"]:
                        raise ValueError(f"Shared repair source changed while packaging: {member}")
                    add(f"{sequence}/{side}/{path}", data)
            summary.append("")
    return buffer.getvalue(), "\n".join(summary).strip()


def upload_marker(pack, lab_id):
    return pack / "BuildEvidence" / valid_id(lab_id) / "approval-turns/gate8-upload.pending.json"


def remember_upload(pack, lab_id, digest, request):
    path = upload_marker(pack, lab_id)
    saved = json.loads(path.read_text(encoding="utf-8")) if path.is_file() else {}
    if saved.get("digest") != digest:
        saved = {"digest": digest}
    saved.update({key: value for key, value in request.items() if value is not None})
    write_json(path, saved)
    return saved


def knowledge_target(relative):
    target = ROOT / relative
    if not target.resolve().is_relative_to((ROOT / "knowledge/newknowledge").resolve()):
        raise ValueError(f"Unexpected redirected knowledge archive: {target}")
    return target


def publish_recap(pack, lab_id, status, base, content, repairs, shared_bundle):
    # Separate workspaces can finish the same design revision concurrently.
    # Keep this lock in the shared package state, outside the knowledge library.
    base_key = hashlib.sha256(base.as_posix().encode("utf-8")).hexdigest()
    marker = upload_marker(pack, lab_id).with_name("gate8-retrospective.location.json")
    with lock(SKILL / "state/locks/knowledge" / (base_key + ".lock")):
        rel = base
        target = knowledge_target(rel)
        variant = None
        if target.exists() and target.read_text(encoding="utf-8-sig") != content:
            variant = hashlib.sha256((base_key + content).encode("utf-8")).hexdigest()
            rel = base.with_name("run-" + variant + ".md")
            target = knowledge_target(rel)
        if not target.exists():
            write_text(target, content)
        elif variant and target.read_text(encoding="utf-8-sig") != content:
            raise ValueError(f"Conflicting archived retrospective. Check the existing file: {target}")
        build = status["evidence"]["compile_content_digest"]
        record = {}
        if variant:
            record["variant"] = variant
        if shared_bundle:
            digest = hashlib.sha256(shared_bundle).hexdigest()
            path = knowledge_target(shared_bundle_path(lab_id, digest))
            if not path.exists():
                write_bytes(path, shared_bundle)
            elif path.read_bytes() != shared_bundle:
                raise ValueError(f"Conflicting archived shared repairs: {path}")
            record["shared_digest"] = digest
            repairs += f"\n\nshared_repair_files: [{path.name}]({path.name})"
        if repairs:
            article = (f"lab_id: `{lab_id}`  \ncompile_content_digest: `{build}`  \n"
                       f"knowledge_update: `{rel.as_posix()}`\n\n{repairs}\n")
            digest = hashlib.sha256(article.encode("utf-8")).hexdigest()
            path = knowledge_target(repair_path(lab_id, digest))
            if not path.exists():
                write_text(path, article)
            elif path.read_text(encoding="utf-8-sig") != article:
                raise ValueError(f"Conflicting archived self-repair report: {path}")
            record["repair_digest"] = digest
        if record:
            write_json(marker, {"base": base.as_posix(), "build": build, **record})
        else:
            marker.unlink(missing_ok=True)
        return rel


def finish_gate8(pack, lab_id, note, receipt, notes, upload_request):
    # Called under the approval lock. Keep a recoverable draft until publication
    # succeeds, including across a crash just after the native gate is approved.
    status = json.loads(labflow(pack, "status", "--lab-id", lab_id))
    base = recap_path(pack, lab_id, status, canonical=True)
    pending = receipt.parent / "gate8-retrospective.pending.json"
    prior = json.loads(receipt.read_text(encoding="utf-8")) if receipt.exists() else None
    if prior is not None and prior != {"gate": 8, "note": note}:
        raise ValueError("This user message is already bound to a different approval.")
    rel = recap_path(pack, lab_id, status)
    target = knowledge_target(rel)
    if status["workflow_complete"] and not pending.exists():
        reports = recap_repairs(pack, lab_id, status)
        files = shared_repair_files(pack, lab_id, status)
        # Once published, a vanished archive must not be replaced with an empty
        # report when the working draft has already been removed.
        published = [*reports, *files]
        if published or rel != base:
            published.append(rel)
        for archived in published:
            if not knowledge_target(archived).is_file():
                raise ValueError(f"Restore the accepted Gate 8 file from this run's upload copy: {archived}")
        if target.is_file() and target.stat().st_size and shared_archive_ready(pack, lab_id, files, reports):
            if upload_request is not None:
                remember_upload(pack, lab_id, status["evidence"]["compile_content_digest"], upload_request)
            return f"Gate 8 completed. knowledge_update: {rel.as_posix()}"
    complete = status["workflow_complete"]
    draft = json.loads(pending.read_text(encoding="utf-8")) if pending.exists() else {}
    if not complete and (status.get("current_gate") != 8 or not status.get("gate_ready_for_approval")):
        raise ValueError("Gate 8 is not ready for approval: " + "; ".join(status.get("gate_blockers", [])))
    # Freeze accepted source bytes with the recovery draft. A pre-approval retry
    # must still match the current working copy and all verified repair receipts.
    shared_bundle, shared_summary = (b"", "") if complete and draft else shared_repair_bundle(pack, lab_id)
    state_hash = hashlib.sha256((pack / "LabSpecs" / lab_id / "workflow_state.json").read_bytes())
    if shared_bundle:
        state_hash.update(b"shared-repairs\0" + hashlib.sha256(shared_bundle).digest())
    for record in sorted((receipt.parent.parent / "handbooks").glob("*.json")):
        state_hash.update(record.name.encode("utf-8") + b"\0" + hashlib.sha256(record.read_bytes()).digest())
    state_digest = state_hash.hexdigest()
    retry = (draft.get("receipt") == receipt.name and draft.get("state_digest") == state_digest)
    if not complete and prior is not None and not retry:
        raise ValueError("Gate 8 requires a fresh user approval for its current state.")
    if draft and (complete or retry):
        if (draft["path"] != base.as_posix() or
                draft.get("build", status["evidence"]["compile_content_digest"]) != status["evidence"]["compile_content_digest"]):
            raise ValueError("Pending retrospective does not match the accepted revision.")
        content = draft["notes"]
        repairs = draft.get("repairs", "")
        shared_bundle = base64.b64decode(draft.get("shared_bundle", ""), validate=True)
    else:
        content = notes.read_text(encoding="utf-8-sig").strip() if notes else ""
        if not content:
            raise ValueError("Gate 8 needs the agent's nonempty UTF-8 retrospective via --notes FILE.")
        repair_notes = receipt.parent / "self-repairs.md"
        if repair_notes.resolve() != repair_notes:
            raise ValueError(f"Unexpected redirected self-repair draft: {repair_notes}")
        try:
            repairs = repair_notes.read_text(encoding="utf-8-sig").strip()
        except FileNotFoundError:
            repairs = ""
        if shared_summary:
            repairs = "\n\n".join(filter(None, [repairs, shared_summary]))
        write_json(pending, {"path": base.as_posix(), "notes": content, "repairs": repairs,
                             "shared_bundle": base64.b64encode(shared_bundle).decode("ascii"),
                             "build": status["evidence"]["compile_content_digest"],
                             "receipt": receipt.name, "state_digest": state_digest})
    if upload_request is not None:
        remember_upload(pack, lab_id, status["evidence"]["compile_content_digest"], upload_request)
    if not complete:
        write_json(receipt, {"gate": 8, "note": note})
        labflow(pack, "approve-gate", "--lab-id", lab_id, "--gate", "8", "--note", note)
        accepted = json.loads(labflow(pack, "status", "--lab-id", lab_id))
        if (not accepted.get("workflow_complete") or recap_path(pack, lab_id, accepted, canonical=True) != base
                or accepted["evidence"]["compile_content_digest"] != status["evidence"]["compile_content_digest"]):
            raise ValueError("Gate 8 acceptance changed. Revalidate the current revision before publishing the retrospective.")
    rel = publish_recap(pack, lab_id, status, base, content + "\n", repairs, shared_bundle)
    pending.unlink()
    return f"Gate 8 completed. knowledge_update: {rel.as_posix()}"


def approve_user_gate(pack, lab_id, gate, note, turn_id, notes=None, upload_request=None):
    """Bind a real user message to one gate, including across CLI restarts."""
    if not turn_id or not turn_id.strip() or len(turn_id) > 256:
        raise ValueError("Provide the same --turn-id for every action from this user message.")
    pack = native_path(pack)
    if not (pack / "LabSpecs" / valid_id(lab_id) / "workflow_state.json").is_file():
        raise ValueError("Builder run not found.")
    receipts = pack / "BuildEvidence" / lab_id / "approval-turns"
    receipt = receipts / (hashlib.sha256(turn_id.encode()).hexdigest() + ".json")
    with lock(receipts / "approve.lock"):
        if gate == 8:
            return finish_gate8(pack, lab_id, note, receipt, notes, upload_request)
        if receipt.exists():
            previous = json.loads(receipt.read_text(encoding="utf-8"))
            if previous != {"gate": gate, "note": note}:
                raise ValueError("This user message is already bound to a different approval.")
            status = read_builder_status(pack, lab_id)
            if gate in status["approved_gates"]:
                return f"Gate {gate} approval already recorded."
            # A revision may have invalidated the approval, or a previous
            # attempt may have stopped before committing. Both need a new turn.
            raise ValueError(f"Gate {gate} requires a fresh user approval for its current state.")
        write_json(receipt, {"gate": gate, "note": note})
        return labflow(pack, "approve-gate", "--lab-id", lab_id, "--gate", str(gate), "--note", note)


def builder_progress(data):
    gate = data.get("current_gate")
    if data.get("stage") == "acceptance_revalidation":
        return "Builder · Gate 6 · 场景需要重新验收"
    if data.get("stage") == "handbooks_revalidation":
        return "Builder · Gate 8 · 手册需要重新验证"
    if data.get("retrospective_pending"):
        return "Builder · Gate 8 · 验收通过，待归档复盘"
    if data.get("upload_pending"):
        return "Builder · Gate 8 · 验收通过，上传副本待整理"
    if data.get("workflow_complete"):
        return "Builder · Gate 8 · 已完成"
    if data.get("migration_required") or gate is None:
        return "Builder · 待核对工作区状态"
    blocked = (data.get("blocker_recovery") or {}).get("active")
    status = "受阻" if blocked else "待用户批准" if data.get("gate_ready_for_approval") else "进行中"
    catalog = json.loads((ROOT / "web/stages.json").read_text(encoding="utf-8"))
    name = next((item["title"] for item in catalog["builder"] if item["gate"] == gate),
                data.get("current_gate_name") or "")
    return f"Builder · Gate {gate} · {name} · {status}"


def unified_builder_status(pack, data):
    # Native status is also used by standalone packs. In a unified run its
    # recovery instructions must go through the compatibility dispatcher.
    native_cli = "python Tools/labflow/labflow.py "
    host_cli = 'python emvr-lab-workflow/scripts/builder.py "PACK" '
    if "next_action" in data:
        data["next_action"] = data["next_action"].replace(native_cli, host_cli)
    if "gate_blockers" in data:
        data["gate_blockers"] = [item.replace(native_cli, host_cli) for item in data["gate_blockers"]]
    if data.get("workflow_complete"):
        lab_id = data["lab_id"]
        rel = recap_path(pack, lab_id, data)
        target = knowledge_target(rel)
        pending = pack / "BuildEvidence" / lab_id / "approval-turns/gate8-retrospective.pending.json"
        shared_files = shared_repair_files(pack, lab_id, data)
        reports = recap_repairs(pack, lab_id, data)
        if (pending.exists() or not target.is_file() or not target.stat().st_size
                or not shared_archive_ready(pack, lab_id, shared_files, reports)):
            data.setdefault("approved_gates", data.get("gate_sequence", []))
            data.update(workflow_complete=False, retrospective_pending=True, stage="retrospective_pending",
                        current_gate=8, next_action="Archive the Gate 8 retrospective using the recorded approval.")
        else:
            data["knowledge_update"] = rel.as_posix()
            data["repair_updates"] = [p.as_posix() for p in reports]
            data["shared_repair_files"] = [p.as_posix() for p in shared_files]
            marker = upload_marker(pack, lab_id)
            try:
                saved = json.loads(marker.read_text(encoding="utf-8"))
            except FileNotFoundError:
                saved = None
            if saved and saved["digest"] == data["evidence"]["compile_content_digest"]:
                data.setdefault("approved_gates", data.get("gate_sequence", []))
                data.update(workflow_complete=False, upload_pending=True, stage="upload_pending",
                            current_gate=8, next_action="Retry prepare-upload for the accepted build.")
    return data


def read_builder_status(pack, lab_id, fingerprint=None):
    data = unified_builder_status(pack, json.loads(labflow(pack, "status", "--lab-id", lab_id)))
    fields = ("lab_id", "current_gate", "current_gate_name", "workflow_complete", "accepted",
              "gate_ready_for_approval", "gate8_step", "migration_required", "stage")
    summary = {key: data.get(key) for key in fields}
    for key in ("retrospective_pending", "upload_pending", "knowledge_update", "repair_updates", "shared_repair_files"):
        if key in data:
            summary[key] = data[key]
    summary["status_line"] = builder_progress(data)
    # Older run packs predate the normalized approval list. current_gate is
    # the first gate their own validator considers unapproved.
    sequence = data.get("gate_sequence", [])
    current = data.get("current_gate")
    if "approved_gates" in data:
        summary["approved_gates"] = data["approved_gates"]
    elif data.get("workflow_complete"):
        summary["approved_gates"] = sequence
    else:
        summary["approved_gates"] = sequence[:sequence.index(current)] if current in sequence else []
    if fingerprint:
        summary["source_fingerprint"] = fingerprint
    return summary


def missing_workspace_status(lab_id):
    return {"stage": "workspace_missing", "lab_id": lab_id, "current_gate": None,
            "workflow_complete": False, "approved_gates": [], "status_line": "Builder · 原工作区缺失，待恢复"}


def active_builder(state, key, fingerprint):
    if not fingerprint:
        return None
    try:
        marker = json.loads((state / "runs" / key / "active.json").read_text(encoding="utf-8"))
    except FileNotFoundError:
        return None
    if marker["fingerprint"] != fingerprint:
        return None
    pack = run_directory(state, key, fingerprint)
    if not (native_path(pack) / "LabSpecs" / valid_id(marker["lab_id"]) / "workflow_state.json").is_file():
        return {**missing_workspace_status(marker["lab_id"]), "source_fingerprint": fingerprint}
    return read_builder_status(pack, marker["lab_id"], fingerprint)
