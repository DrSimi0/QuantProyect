"""Valida los encabezados YAML de todos los agentes y skills (las dos familias).
Un ': ' sin comillas en la descripcion hace que Claude Code ignore el agente en silencio."""
import re
import subprocess
import sys
from pathlib import Path

import pytest
import yaml

LAB = Path(__file__).resolve().parents[1]
CLAUDE_MODELS = {"haiku", "sonnet", "opus", "inherit"}
AG_MODELS = {"flash", "pro", "inherit"}


def front(f: Path) -> dict:
    m = re.match(r"^---\n(.*?)\n---\n", f.read_text(encoding="utf-8"), re.S)
    assert m, f"{f} sin frontmatter"
    return yaml.safe_load(m.group(1))


@pytest.mark.parametrize("f", sorted((LAB / "claude" / "agents").glob("*.md")), ids=lambda p: p.stem)
def test_claude_agent(f):
    d = front(f)
    assert d["name"] == f.stem and d["description"]
    assert d["model"] in CLAUDE_MODELS


@pytest.mark.parametrize("f", sorted((LAB / "claude" / "skills").glob("*/SKILL.md")), ids=lambda p: p.parent.name)
def test_claude_skill(f):
    d = front(f)
    assert d["name"] == f.parent.name and d["description"]
    if d.get("context") == "fork":
        assert (LAB / "claude" / "agents" / f"{d['agent']}.md").is_file()


def test_antigravity_plugin_builds_and_parses():
    subprocess.run([sys.executable, str(LAB / "antigravity" / "build_antigravity.py")], check=True, capture_output=True)
    agents = sorted((LAB / "antigravity" / "plugin" / "ai-quants-lab" / "agents").glob("*.md"))
    assert len(agents) == 11
    for f in agents:
        d = front(f)
        assert d["name"] == f.stem and d["description"] and d["model"] in AG_MODELS
        assert isinstance(d["tools"], list) and d["tools"]
        assert d["mainAgent"] is (f.stem == "qlab-orquestador")
