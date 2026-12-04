import json
import os
import subprocess
import sys
from pathlib import Path

HOOK = Path(__file__).with_name("guard_hook.py")


def run(payload, family):
    p = subprocess.run([sys.executable, str(HOOK), "--family", family], input=json.dumps(payload).encode(),
                       capture_output=True)
    return p.returncode, p.stdout.decode(), p.stderr.decode()


def make_project(tmp_path):
    (tmp_path / ".quantlab").mkdir()
    (tmp_path / ".quantlab" / "project.yaml").write_text(
        "sealed_paths:\n  - data/oos/**\n  - data/val/**\nsealed_by_partition:\n  oos: ['data/oos/**']\n"
        "  val: ['data/val/**']\nforbidden_commands:\n  - --approve-oos\n  - live_runner\n", encoding="utf-8")
    return tmp_path


def test_claude_blocks_sealed_read(tmp_path):
    root = make_project(tmp_path)
    code, _, err = run({"tool_name": "Read", "tool_input": {"file_path": str(root / "data/oos/es.parquet")},
                        "cwd": str(root)}, "claude")
    assert code == 2 and "sellada" in err
    assert (root / ".quantlab" / "guard.log").is_file()


def test_claude_blocks_sealed_in_bash_code(tmp_path):
    root = make_project(tmp_path)
    cmd = "python -c \"import pandas as pd; pd.read_parquet('data/oos/es.parquet')\""
    code, _, _ = run({"tool_name": "Bash", "tool_input": {"command": cmd}, "cwd": str(root)}, "claude")
    assert code == 2


def test_claude_allows_is(tmp_path):
    root = make_project(tmp_path)
    code, _, _ = run({"tool_name": "Read", "tool_input": {"file_path": str(root / "data/is/es.parquet")},
                      "cwd": str(root)}, "claude")
    assert code == 0


def test_forbidden_command(tmp_path):
    root = make_project(tmp_path)
    code, _, err = run({"tool_name": "Bash", "tool_input": {"command": "python run.py --approve-oos"},
                        "cwd": str(root)}, "claude")
    assert code == 2 and "prohibido" in err


def test_agent_cannot_unlock(tmp_path):
    root = make_project(tmp_path)
    code, _, _ = run({"tool_name": "Write", "tool_input": {"file_path": str(root / ".quantlab/UNLOCK_OOS"),
                                                          "content": "x"}, "cwd": str(root)}, "claude")
    assert code == 2


def test_user_unlock_allows(tmp_path):
    root = make_project(tmp_path)
    (root / ".quantlab" / "UNLOCK_OOS").write_text("ok")
    code, _, _ = run({"tool_name": "Read", "tool_input": {"file_path": str(root / "data/oos/es.parquet")},
                      "cwd": str(root)}, "claude")
    assert code == 0
    code, _, _ = run({"tool_name": "Read", "tool_input": {"file_path": str(root / "data/val/es.parquet")},
                      "cwd": str(root)}, "claude")
    assert code == 2  # desbloquear OOS no desbloquea VAL


def test_antigravity_format(tmp_path):
    root = make_project(tmp_path)
    _, out, _ = run({"toolCall": {"name": "view_file", "args": {"AbsolutePath": str(root / "data/oos/x.csv")}},
                     "cwd": str(root)}, "antigravity")
    assert json.loads(out)["decision"] == "deny"
    _, out, _ = run({"toolCall": {"name": "view_file", "args": {"AbsolutePath": str(root / "src/x.py")}},
                     "cwd": str(root)}, "antigravity")
    assert out == ""  # vacio = sin opinion ("{}" bloquea en Antigravity)


def test_docs_and_config_mentioning_sealed_are_allowed(tmp_path):
    root = make_project(tmp_path)
    doc = "Para usar OOS el usuario crea .quantlab/UNLOCK_OOS; datos en data/oos/**"
    code, _, _ = run({"tool_name": "Write", "tool_input": {"file_path": str(root / "GUIA.md"), "content": doc},
                      "cwd": str(root)}, "claude")
    assert code == 0
    code, _, _ = run({"tool_name": "Edit", "tool_input": {"file_path": str(root / ".quantlab/project.yaml"),
                                                         "old_string": "x", "new_string": "- data/oos/**"},
                      "cwd": str(root)}, "claude")
    assert code == 0


def test_code_reading_sealed_is_blocked(tmp_path):
    root = make_project(tmp_path)
    src = "import pandas as pd\ndf = pd.read_csv('data/oos/es.csv')\n"
    code, _, _ = run({"tool_name": "Write", "tool_input": {"file_path": str(root / "opt.py"), "content": src},
                      "cwd": str(root)}, "claude")
    assert code == 2


def test_unlock_via_shell_blocked_but_mention_allowed(tmp_path):
    root = make_project(tmp_path)
    code, _, _ = run({"tool_name": "Bash", "tool_input": {"command": "echo ok > .quantlab/UNLOCK_OOS"},
                      "cwd": str(root)}, "claude")
    assert code == 2
    code, _, _ = run({"tool_name": "Bash", "tool_input": {"command": "ls .quantlab"}, "cwd": str(root)}, "claude")
    assert code == 0


def test_no_project_noop(tmp_path):
    code, _, _ = run({"tool_name": "Read", "tool_input": {"file_path": str(tmp_path / "a.txt")},
                      "cwd": str(tmp_path)}, "claude")
    assert code == 0
