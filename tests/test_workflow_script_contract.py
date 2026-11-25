"""Contrato entre os workflows da CI e os scripts que eles executam.

O workflow `h3-turbo-upstream.yml` falhou 14 vezes seguidas (uma por dia,
de 05/11 a 18/11) com ``No such file or directory:
scripts/check_h3_turbo_upstream.py``. O script havia sido removido em
setembro/2026 por uma limpeza em massa de arquivos legados, mas o
workflow que o executava continuou no repositório — sem nenhum teste que
percebesse a referência quebrada.

Este teste varre todos os workflows e garante que cada script local
mencionado exista de fato. É a rede de segurança que impede que uma
referência pendurada volte a ficar vermelha por semanas.
"""

from __future__ import annotations

import re
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[1]
WORKFLOWS_DIR = REPO_ROOT / ".github" / "workflows"

# Comandos de workflow que executam um caminho do repositório. A regex
# exige o prefixo `scripts/` para não capturar URLs nem caminhos de
# sistema.
LOCAL_SCRIPT_PATTERN = re.compile(
    r"(?:python3?\s+|bash\s+|sh\s+)(?P<path>[\w./-]*scripts/[\w./-]+\.(?:py|sh))"
)


def _workflow_files() -> list[Path]:
    return sorted(WORKFLOWS_DIR.glob("*.yml")) + sorted(WORKFLOWS_DIR.glob("*.yaml"))


def _referenced_scripts(workflow: Path) -> set[str]:
    references: set[str] = set()
    for raw_line in workflow.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#"):
            continue
        for match in LOCAL_SCRIPT_PATTERN.finditer(line):
            references.add(match.group("path"))
    return references


@pytest.mark.parametrize("workflow", _workflow_files(), ids=lambda p: p.name)
def test_workflow_references_only_existing_scripts(workflow: Path):
    missing = []
    for reference in sorted(_referenced_scripts(workflow)):
        if not (REPO_ROOT / reference).is_file():
            missing.append(reference)

    assert not missing, (
        f"{workflow.name} references scripts that do not exist: {missing}. "
        "The workflow will fail on every run until the script is restored or "
        "the reference is removed."
    )


def test_h3_turbo_upstream_monitor_script_exists():
    """O monitor de upstream do H3 Turbo é diário — ele precisa existir."""
    script = REPO_ROOT / "scripts" / "check_h3_turbo_upstream.py"
    assert script.is_file(), (
        "scripts/check_h3_turbo_upstream.py is missing — the daily "
        "h3-turbo-upstream workflow cannot run without it."
    )


def test_h3_turbo_upstream_manifest_is_present():
    """O manifest observado é a entrada do monitor."""
    manifest = REPO_ROOT / "app" / "models" / "minimax_h3" / "turbo_presets.json"
    assert manifest.is_file(), (
        "app/models/minimax_h3/turbo_presets.json is missing — the monitor "
        "reads the observed upstream revision from it."
    )
