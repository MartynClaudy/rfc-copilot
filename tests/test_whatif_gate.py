"""RG-08 what-if 판정기 시험 — 삭제 변경 0건이어야 통과, 삭제 허용은 명시적으로(A6)."""
import json
import subprocess
import sys

from _helpers import AUTOMATION, load

gate = load(AUTOMATION / "whatif_gate.py", "whatif_gate")

DOC = {"status": "Succeeded", "changes": [
    {"changeType": "Create", "resourceId": "/subscriptions/x/resourceGroups/rg/providers/Microsoft.Web/sites/app"},
    {"changeType": "NoChange", "resourceId": "/subscriptions/x/resourceGroups/rg/providers/Microsoft.Network/virtualNetworks/vnet"},
    {"changeType": "Modify", "resourceId": "/subscriptions/x/resourceGroups/rg/providers/Microsoft.KeyVault/vaults/kv"},
]}


def test_no_delete_passes():
    r = gate.judge(DOC)
    assert r["status"] == "PASS" and r["counts"] == {"Create": 1, "Modify": 1, "NoChange": 1}


def test_delete_fails_unless_explicitly_allowed(tmp_path):
    doc = {"changes": DOC["changes"] + [{"changeType": "Delete",
                                          "resourceId": "/subscriptions/x/resourceGroups/rg/providers/Microsoft.Cache/redis/old"}]}
    assert gate.judge(doc)["status"] == "FAIL"
    assert gate.judge(doc, allow_delete=["Microsoft.Cache/redis/old"])["status"] == "PASS"
    f = tmp_path / "whatif.json"
    f.write_text(json.dumps(doc), encoding="utf-8")
    proc = subprocess.run([sys.executable, str(AUTOMATION / "whatif_gate.py"), str(f)], capture_output=True)
    assert proc.returncode == 1 and "A6" in proc.stdout.decode("utf-8")


def test_unreadable_input_is_error_exit_2(tmp_path):
    f = tmp_path / "bad.json"
    f.write_text("not json", encoding="utf-8")
    proc = subprocess.run([sys.executable, str(AUTOMATION / "whatif_gate.py"), str(f)], capture_output=True)
    assert proc.returncode == 2
