"""Contrato entre a CI e as dependências que ela instala.

A CI já quebrou duas vezes por *drift* de dependência, e não por bug de
produto:

* o job `guard` nunca instalou `gradio`, então `tests/test_yue_music_model.py`
  falhou na coleta com ``No module named 'gradio'``;
* nenhum job instalou `soundfile`, então `import launch` — que o job
  `smoke-import` afirma importar em subprocesso novo — morreu com
  ``No module named 'soundfile'``.

Os três jobs da CI carregavam três listas de `pip install` copiadas à mão.
Este teste trava os invariantes que impedem a reincidência:

1. toda job Python da CI instala a partir de ``app/requirements-ci.txt``
   (fonte única), e nenhuma job mantém uma lista inline de pacotes;
2. os pacotes que o caminho de import do runtime exige estão declarados
   nesse arquivo;
3. o plugin ``pytest-asyncio`` está declarado — sem ele o pytest 9 recusa
   as suítes assíncronas (``@pytest.mark.asyncio``) e o job inteiro fica
   vermelho;
4. os pinos do arquivo de CI não contradizem ``app/requirements.txt``
   quando o mesmo pacote aparece nos dois.
"""

from __future__ import annotations

import re
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[1]
CI_WORKFLOW = REPO_ROOT / ".github" / "workflows" / "ci.yml"
CI_REQUIREMENTS = REPO_ROOT / "app" / "requirements-ci.txt"
RUNTIME_REQUIREMENTS = REPO_ROOT / "app" / "requirements.txt"

# Pacotes que o caminho de import do runtime precisa. Cada um foi uma
# falha real de CI: ausente, o `import launch` (e portanto o job
# smoke-import) quebrava em subprocesso limpo.
RUNTIME_IMPORT_REQUIREMENTS = (
    "gradio",
    "soundfile",
    "easydict",
    "omegaconf",
    "hydra-core",
    "argbind",
    "loguru",
    "json_repair",
    "munch",
    "gitpython",
    "peft",
    "torchdiffeq",
    "tensordict",
    "matplotlib",
    "librosa",
    "moviepy",
    "chumpy",
    "smplfitter",
)

# Pacotes que o pytest precisa e que não vêm do requirements de runtime.
TEST_RUNNER_REQUIREMENTS = ("pytest", "pytest-asyncio")

# Única exceção ao "sem pinos inline": o trio de torch precisa de um
# `--index-url` próprio para receber a wheel CPU em vez da build CUDA
# do PyPI (que pesa ~2.5 GB e não cabe no runner), e o Playwright só faz
# sentido no job de navegador — colocá-lo no arquivo comum obrigaria os
# outros jobs a baixar um browser que não usam.
INLINE_PIN_ALLOWANCE = {"torch", "torchvision", "torchaudio", "playwright"}

# PacotesHeavy que existem nos dois arquivos mas com pinos diferentes por
# decisão deliberada (a CI roda em CPU-only e usa wheels headless).
ALLOWED_PIN_DIVERGENCE = {
    "numpy",
    "opencv-python",
    "opencv-python-headless",
    "onnxruntime",
    "onnxruntime-gpu",
    "pydantic",
    "iopath",
    "pycocotools",
    "rembg",
    "matplotlib",
    "loguru",
}


def _requirement_lines(path: Path) -> list[str]:
    return [
        line.strip()
        for line in path.read_text(encoding="utf-8").splitlines()
        if line.strip() and not line.strip().startswith("#")
    ]


def _package_name(requirement: str) -> str:
    """Nome do pacote a partir de uma linha de requirement."""
    # Remove marcadores de ambiente e opções inline.
    base = requirement.split(";")[0].strip()
    for separator in (" @ ", "==", ">=", "<=", "~=", ">", "<", "["):
        base = base.split(separator)[0]
    return base.strip().lower().replace("_", "-")


def _pin(requirement: str) -> str | None:
    """Versão fixada de uma linha de requirement, se houver."""
    match = re.search(r"==\s*([^\s;\[]+)", requirement)
    return match.group(1) if match else None


def _declared_packages() -> dict[str, str]:
    """Nome canônico do pacote -> linha de requirement que o declara."""
    declared: dict[str, str] = {}
    for requirement in _requirement_lines(CI_REQUIREMENTS):
        declared[_package_name(requirement)] = requirement
    return declared


def _ci_pins() -> dict[str, str]:
    pins: dict[str, str] = {}
    for requirement in _requirement_lines(CI_REQUIREMENTS):
        pin = _pin(requirement)
        if pin:
            pins[_package_name(requirement)] = pin
    return pins


def test_ci_requirements_file_exists():
    assert CI_REQUIREMENTS.is_file(), (
        f"{CI_REQUIREMENTS} is missing — the CI dependency surface must live "
        "in a single file, not in hand-copied per-job lists."
    )


@pytest.mark.parametrize("package", RUNTIME_IMPORT_REQUIREMENTS)
def test_runtime_import_requirements_are_declared(package: str):
    declared = _declared_packages()
    canonical = package.replace("_", "-").lower()
    assert canonical in declared, (
        f"'{package}' is required by the runtime import chain but is not "
        f"declared in {CI_REQUIREMENTS.name}. Without it `import launch` "
        "fails in a fresh subprocess and the smoke-import job goes red."
    )


@pytest.mark.parametrize("package", TEST_RUNNER_REQUIREMENTS)
def test_test_runner_requirements_are_declared(package: str):
    declared = _declared_packages()
    canonical = package.replace("_", "-").lower()
    assert canonical in declared, (
        f"'{package}' must be declared in {CI_REQUIREMENTS.name}. "
        "Without pytest-asyncio the async suites cannot run under pytest 9."
    )


def test_every_python_job_installs_from_the_canonical_requirements_file():
    workflow = CI_WORKFLOW.read_text(encoding="utf-8")
    assert "app/requirements-ci.txt" in workflow, (
        "The CI workflow must install from app/requirements-ci.txt."
    )

    # Nenhum job pode manter uma lista inline de pacotes — é exatamente
    # esse padrão que deixou os jobs divergirem. A única exceção é o trio
    # de torch, que precisa de um `--index-url` próprio para a wheel CPU.
    inline_package_pins = re.findall(
        r'^\s+"([A-Za-z0-9_.\-]+)==[^"]+"\s*$', workflow, re.M
    )
    unexpected = sorted(set(inline_package_pins) - set(INLINE_PIN_ALLOWANCE))
    assert not unexpected, (
        "The CI workflow still pins packages inline "
        f"({unexpected}). Pin them in app/requirements-ci.txt instead so "
        "the jobs cannot drift apart."
    )


def test_ci_pins_do_not_contradict_runtime_requirements():
    runtime_pins: dict[str, str] = {}
    for requirement in _requirement_lines(RUNTIME_REQUIREMENTS):
        name = _package_name(requirement)
        pin = _pin(requirement)
        if pin:
            runtime_pins[name] = pin

    conflicts = []
    for name, ci_pin in _ci_pins().items():
        runtime_pin = runtime_pins.get(name)
        if runtime_pin and runtime_pin != ci_pin:
            if name not in ALLOWED_PIN_DIVERGENCE:
                conflicts.append(f"{name}: CI={ci_pin} runtime={runtime_pin}")

    assert not conflicts, (
        "CI and runtime requirements pin the same package to different "
        f"versions: {conflicts}. Either align the pins or add the package "
        "to ALLOWED_PIN_DIVERGENCE with a reason."
    )


def test_ci_requirements_has_no_unpinned_packages():
    unpinned = [
        requirement
        for requirement in _requirement_lines(CI_REQUIREMENTS)
        if _pin(requirement) is None and " @ " not in requirement
    ]
    assert not unpinned, (
        f"Every CI dependency must be pinned, found unpinned: {unpinned}. "
        "Unpinned CI dependencies are how drift sneaks back in."
    )
