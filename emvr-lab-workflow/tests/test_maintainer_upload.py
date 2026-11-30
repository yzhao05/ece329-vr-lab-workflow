import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import sys
import zipfile

import pytest


def recorded_shared_repair(package, pack, lab):
    helper = Path("reusable-code/EMVR_Blind_BuilderPack/Tools/labflow/shared_repairs.py")
    (package / helper).parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(Path(__file__).resolve().parents[2] / helper, package / helper)
    sub = "LocalPackages/com.emvr.lab-common/Runtime/Reader.cs"
    relative = "UnityProject/" + sub
    evidence = pack / "BuildEvidence" / lab
    sequence = evidence / "shared-repairs/0001"
    before = b"class Reader {}\r\n"
    after = b"// repaired\r\nclass Reader {}\r\n"
    for path, data in ((pack / sub, before), (pack / relative, after),
                       (sequence / "before" / relative, before), (sequence / "after" / relative, after)):
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)
    receipt = {"schema": 1, "sequence": 1, "lab_id": lab, "gate": 5,
               "problem": "Shared reader used the wrong default.", "retest": "Reader EditMode test passed.",
               "files": [{"path": relative, "before_sha256": hashlib.sha256(before).hexdigest(),
                          "after_sha256": hashlib.sha256(after).hexdigest()}]}
    (sequence / "receipt.json").write_text(json.dumps(receipt))
    baseline = evidence / "gate0-protected-baseline.json"
    baseline.write_text(json.dumps({"lab_id": lab, "files": {sub: {"sha256": hashlib.sha256(before).hexdigest().upper()}}}))
    (pack / "LabSpecs" / lab / "workflow_state.json").write_text(json.dumps({"protected_baseline": {
        "path": baseline.relative_to(pack).as_posix(), "sha256": hashlib.sha256(baseline.read_bytes()).hexdigest().upper()}}))
    return receipt, before, after


@pytest.mark.parametrize(("linked", "manual_notes"), [(False, False), (True, True), (True, False)])
def test_gate8_cli_creates_both_uploads_and_retries_without_approval(tmp_path, linked, manual_notes):
    scripts = tmp_path / "emvr-lab-workflow/scripts"
    shutil.copytree(Path(__file__).resolve().parents[1] / "scripts", scripts,
                    ignore=shutil.ignore_patterns("__pycache__"))
    pack = tmp_path / "pack"
    lab = "test_lab"
    digest = "a" * 64
    version = Path(lab) / digest
    spec = pack / "LabSpecs" / lab

    def write(path, value):
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(value, encoding="utf-8")

    write(spec / "workflow_state.json", "{}")
    recap = Path("builder") / lab / (digest + ".md")
    if linked:
        recap = Path("design_123") / ("b" * 64 + ".md")
        write(spec / "design-input/builder-gate1-input.json", json.dumps({"document": {
            "source_design_id": "design_123", "source_design": {"fingerprint": "b" * 64}}}))
    status = {"lab_id": lab, "workflow_complete": False, "current_gate": 8,
              "accepted": True, "approved_gates": [0, 1, 2, 3, 4, 5, 6],
              "gate_ready_for_approval": True, "evidence": {"compile_content_digest": digest}}
    write(pack / "status.json", json.dumps(status))
    write(pack / "Tools/labflow/labflow.py", """
import json,sys
from pathlib import Path
p = Path('status.json')
s = json.loads(p.read_text())
if 'approve-gate' in sys.argv:
    assert not s['workflow_complete']
    s.update(workflow_complete=True, current_gate=None)
    p.write_text(json.dumps(s))
print(json.dumps(s))
""")
    notes = tmp_path / "notes.md"
    write(notes, "Lab retrospective")
    project = pack / "UnityProject"
    write(project / "Assets/Scripts/Lab.cs", "archived")
    write(pack / "BuildEvidence" / lab / "gate5b-archive/selection.json", '["Scripts/Lab.cs"]')
    write(tmp_path / "web/stages.json", '{"builder":[{"gate":8,"title":"Handbooks"}]}')
    write(project / "Assets/Editor/Build.cs", "editor script")
    write(project / "Assets/Editor/Build.cs.meta", "editor guid")
    write(project / "Assets/Editor.meta", "directory guid")
    write(project / "Assets/main.unity", "large scene")
    write(project / "LocalPackages/pkg/Runtime.cs", "local package")
    write(project / "Packages/manifest.json", '{"dependencies":{"pkg":"file:../LocalPackages/pkg"}}')
    write(project / "ProjectSettings/ProjectVersion.txt", "2022")
    write(tmp_path / "knowledge/newknowledge/other-run.md", "unrelated")
    repairs_draft = pack / "BuildEvidence" / lab / "approval-turns/self-repairs.md"
    if linked:
        write(tmp_path / "knowledge/newknowledge" / recap, "Earlier build of this design")
        receipt, before, after = recorded_shared_repair(tmp_path, pack, lab)
        if manual_notes:
            write(repairs_draft, "Gate 4: corrected the lab script and verified compilation.\n")
        write(tmp_path / "knowledge/newknowledge/self-repairs" / lab / "other-run.md", "Older repair")
    state = tmp_path / "private"
    prefix = [sys.executable, str(scripts / "builder.py"), "--state-dir", str(state), str(pack)]
    retry = ["prepare-upload", "--lab-id", lab, "--knowledge-file", "supplement.md"]
    approve = ["approve-gate", "--lab-id", lab, "--gate", "8", "--turn-id", "u8",
               "--note", "accepted", "--notes", str(notes), "--knowledge-file", "supplement.md"]
    if linked:
        for args in (retry, approve):
            args.extend(["--submitter", "张三"])
    def run(args):
        return subprocess.run(prefix + args, capture_output=True, encoding="utf-8")

    # Retry publication for the already accepted Gate 6. The agent reads one JSON result.
    gate6 = run(["approve-gate", "--lab-id", lab, "--gate", "6",
                 "--turn-id", "u6", "--note", "accepted"])
    assert gate6.returncode == 0, gate6.stderr
    published = json.loads(gate6.stdout)
    assert (Path(published["archive"]) / "Scripts/Lab.cs").read_text() == "archived"
    assert "Gate 8" in published["status_line"]
    assert run(retry).returncode != 0
    assert run(approve).returncode != 0  # Acceptance succeeds, missing supplement prevents publication.
    assert json.loads((pack / "status.json").read_text())["workflow_complete"]
    query = ["status", "--lab-id", lab]
    pending = json.loads(run(query).stdout)
    assert pending["upload_pending"] and not pending["workflow_complete"]
    assert pending["current_gate"] == 8 and "上传副本待整理" in pending["status_line"]
    assert not list((state / "uploads" / lab).iterdir())
    if linked:
        # A later upload retry reads this run's accepted archive.
        repairs_draft.unlink(missing_ok=True)
    write(tmp_path / "knowledge/newknowledge/supplement.md", "this run")
    if linked and manual_notes:
        selected = Path(published["archive"]) / "Scripts/Lab.cs"
        original = selected.read_bytes()
        write(selected, "older archive")
        failed = run(retry)
        assert failed.returncode and "Gate 6 archive differs" in failed.stderr
        selected.write_bytes(original)
        report = tmp_path / pending["repair_updates"][0]
        original = report.read_bytes()
        write(report, "Updated after publication")
        failed = run(retry)
        assert failed.returncode and "Archived self-repair report changed" in failed.stderr
        assert not list((state / "uploads" / lab).iterdir())
        report.write_bytes(original.replace(b"\n", b"\r\n"))
    result = run(["prepare-upload", "--lab-id", lab] if linked else approve)
    assert result.returncode == 0, result.stderr
    delivery = json.loads(result.stdout)
    assert json.loads(run(query).stdout)["workflow_complete"]
    code, knowledge = map(Path, (delivery["newcode"], delivery["newknowledge"]))
    name = "张三" if linked else lab
    assert (code.name, knowledge.name) == (name + "_newcode", name + "_newknowledge")
    assert (code / version / "Scripts/Lab.cs").read_text() == "archived"
    unity = code / version / "UnityProject"
    for relative in ["Assets/Editor/Build.cs", "Assets/Editor/Build.cs.meta", "Assets/Editor.meta",
                     "LocalPackages/pkg/Runtime.cs", "Packages/manifest.json", "ProjectSettings/ProjectVersion.txt"]:
        assert (unity / relative).read_bytes() == (project / relative).read_bytes()
    assert not (unity / "Assets/main.unity").exists()
    if linked:
        assert (tmp_path / "knowledge/newknowledge" / recap).read_text() == "Earlier build of this design"
        variant = Path(delivery["knowledge_update"]).relative_to("knowledge/newknowledge")
        assert variant.parent == recap.parent and variant.name.startswith("run-")
        recap = variant
    assert (knowledge / recap).read_text().strip() == "Lab retrospective"
    expected_knowledge = {recap, Path("supplement.md")}
    if linked:
        [archived] = map(Path, delivery["repair_updates"])
        relative = archived.relative_to("knowledge/newknowledge")
        assert relative.parent == Path("self-repairs") / lab
        assert hashlib.sha256((knowledge / relative).read_bytes()).hexdigest() == archived.stem
        expected_knowledge.add(relative)
        [bundle] = map(Path, delivery["shared_repair_files"])
        payload = bundle.relative_to("knowledge/newknowledge")
        assert payload.parent == relative.parent
        report = (knowledge / relative).read_text(encoding="utf-8")
        assert ("corrected the lab script" in report) == manual_notes
        assert all(value in report for value in (receipt["problem"], receipt["retest"], payload.name))
        path = receipt["files"][0]["path"]
        assert (code / version / path).read_bytes() == after
        with zipfile.ZipFile(knowledge / payload) as archive:
            assert json.loads(archive.read("0001/receipt.json")) == receipt
            assert archive.read("0001/before/" + path) == before
            assert archive.read("0001/after/" + path) == after
        assert (knowledge / payload).read_bytes() == (tmp_path / bundle).read_bytes()
        expected_knowledge.add(payload)
    else:
        assert delivery["repair_updates"] == []
        assert delivery["shared_repair_files"] == []
    assert {p.relative_to(knowledge) for p in knowledge.rglob("*") if p.is_file()} == expected_knowledge
    assert (knowledge / recap).read_bytes() == (tmp_path / delivery["knowledge_update"]).read_bytes()
