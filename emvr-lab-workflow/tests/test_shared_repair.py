import hashlib
import json
from pathlib import Path
import stat
import sys

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import shared_repair
import workspace


def test_run_shared_repair_tracks_bytes_retests_and_restores_readonly(tmp_path, monkeypatch):
    pack = workspace.native_path(tmp_path.resolve())
    lab = "repair_test"
    rel = "UnityProject/LocalPackages/com.emvr.lab-common/Runtime/Interaction/Beam.cs"
    mirror = rel.removeprefix("UnityProject/")
    before = b"// first version\r\n"
    after = b"// verified version\r\n"
    for path in (mirror, rel):
        workspace.write_bytes(pack / path, before)
    target = pack / rel
    target.chmod(target.stat().st_mode & ~stat.S_IWUSR)
    hash_before = hashlib.sha256(before).hexdigest().upper()
    evidence = pack / "BuildEvidence" / lab
    baseline = evidence / "gate0-protected-baseline.json"
    workspace.write_json(baseline, {"lab_id": lab, "files": {mirror: {"sha256": hash_before}}})
    stamp = {"path": baseline.relative_to(pack).as_posix(),
             "sha256": hashlib.sha256(baseline.read_bytes()).hexdigest().upper()}
    state = pack / "LabSpecs" / lab / "workflow_state.json"
    monkeypatch.setattr(shared_repair, "labflow", lambda *args: json.dumps({"current_gate": 5, "protected_baseline": stamp}))
    monkeypatch.setattr(shared_repair, "builder_command", lambda *args: ["python", str(workspace.BASE / "Tools/labflow/labflow.py")])

    def run(action, *args):
        return shared_repair.run_shared_repair(pack, action + "-shared-repair", ["--lab-id", lab, *args])

    start = ("--file", rel, "--problem", "Shared beam did not move.")
    workspace.write_json(state, {"protected_baseline": {**stamp, "path": "previous-baseline.json"}})
    with pytest.raises(ValueError, match="registered Gate 0 baseline"):
        run("begin", *start)
    assert not target.stat().st_mode & stat.S_IWUSR
    workspace.write_json(state, {"protected_baseline": stamp})
    assert run("begin", *start)["pending"]
    assert run("begin", *start)["sequence"] == 1
    target.write_bytes(after)
    with pytest.raises(ValueError, match="Restore"):
        run("cancel")
    with pytest.raises(ValueError, match="retest"):
        run("finish", "--retest", " ")
    retest = ("--retest", "Compiled and repeated the beam movement in the test scene.")
    pending = evidence / "shared-repairs/.pending"
    draft = json.loads((pending / "draft.json").read_bytes())
    workspace.write_json(pending / "draft.json", {**draft, "problem": ""})
    with pytest.raises(ValueError, match="Invalid pending"):
        run("finish", *retest)
    assert pending.is_dir() and not (evidence / "shared-repairs/0001").exists()
    workspace.write_json(pending / "draft.json", draft)

    def locked_destination(*args):
        raise PermissionError("receipt temporarily in use")

    with monkeypatch.context() as patch:
        patch.setattr(shared_repair, "publish_directory", locked_destination)
        with pytest.raises(PermissionError, match="temporarily in use"):
            run("finish", *retest)
    assert pending.is_dir() and target.stat().st_mode & stat.S_IWUSR
    assert run("finish", *retest)["sequence"] == run("finish", *retest)["sequence"] == 1
    assert not target.stat().st_mode & stat.S_IWUSR
    first = evidence / "shared-repairs/0001"
    assert (first / "before" / rel).read_bytes() == before
    assert (first / "after" / rel).read_bytes() == after
    assert json.loads((first / "receipt.json").read_bytes())["retest"] == retest[1]
    assert (pack / mirror).read_bytes() == before

    assert run("begin", *start)["sequence"] == 2
    assert run("cancel")["cancelled"]
    assert not (evidence / "shared-repairs/0002").exists()
    assert len(workspace.native_shared_repairs().verified_repairs(pack, lab)) == 1
    target.chmod(target.stat().st_mode | stat.S_IWUSR)
