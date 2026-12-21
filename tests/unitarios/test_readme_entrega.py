"""Smoke test that the delivery README documents required headings and commands."""

import importlib.util
import zipfile
from pathlib import Path

README_PATH = Path(__file__).resolve().parents[2] / "README.md"
_SPEC = importlib.util.spec_from_file_location(
    "empaquetar_entrega",
    README_PATH.parent / "scripts" / "empaquetar_entrega.py",
)
assert _SPEC is not None and _SPEC.loader is not None
_EMPAQUETAR = importlib.util.module_from_spec(_SPEC)
_SPEC.loader.exec_module(_EMPAQUETAR)
empaquetar = _EMPAQUETAR.empaquetar

REQUIRED_HEADINGS = (
    "Install",
    "Run",
    "Replay",
    "Tests",
    "States",
    "Decisions",
    "AI",
    "Limits",
)
HU_08_03_COMMAND = (
    "pytest tests/extremo_a_extremo/ tests/integracion/test_asignar_box_sqlite.py"
)


def _replay_and_tests_sections(text: str) -> str:
    """Return README text from ## Replay through the start of ## States."""
    start = text.index("## Replay")
    end = text.index("## States")
    return text[start:end]


def test_should_contain_required_headings_and_hu_08_03_command() -> None:
    """Root README.md must exist with RT-07 headings and the HU-08-03 pytest command."""
    text = README_PATH.read_text(encoding="utf-8")
    for heading in REQUIRED_HEADINGS:
        assert f"## {heading}" in text, f"missing heading ## {heading}"
    assert HU_08_03_COMMAND in text
    for snippet in (
        "python -m urgencia cargar",
        "--referencia",
        "python scripts/empaquetar_entrega.py",
        "code-audit-report.md",
        "lifespan",
        "Cursor",
        "LIDR Specboot",
    ):
        assert snippet in text, f"missing substring {snippet!r}"
    replay = _replay_and_tests_sections(text)
    assert "GET /cola" in replay
    assert "POST /asignaciones-box" in replay
    assert "GET /cola" in text
    assert "later `POST /asignaciones-box`" in text or "later POST /asignaciones-box" in text
    _assert_dataset_replay_commands(replay)


def test_should_document_real_dataset_replay_commands() -> None:
    """Replay must name eventos.jsonl and the 12:00 corte, not the invented path/date."""
    text = README_PATH.read_text(encoding="utf-8")
    _assert_dataset_replay_commands(_replay_and_tests_sections(text))


def _assert_dataset_replay_commands(replay: str) -> None:
    """Guard essential replay facts without pinning README prose."""
    assert "05_urgencia/eventos.jsonl" in replay
    assert "2026-12-16T12:00" in replay
    assert "python -m urgencia cargar" in replay
    assert "--corte" in replay
    assert "python -m urgencia evaluar --referencia" in replay
    assert "python scripts/verificar_ejemplos.py" in replay
    assert "05_urgencia/ejemplos/dia_completo.jsonl" not in replay
    assert "2026-01-15" not in replay


def test_should_omit_forbidden_members_when_delivery_zip_is_built(tmp_path: Path) -> None:
    """Miniature tree: secrets, git, DBs, lidr-specboot, and .cursor stay out of the zip."""
    (tmp_path / "src").mkdir()
    (tmp_path / "src" / "ok.txt").write_text("keep", encoding="utf-8")
    (tmp_path / ".env").write_text("secret=1", encoding="utf-8")
    (tmp_path / "code-audit-report.md").write_text("audit", encoding="utf-8")
    (tmp_path / ".git").mkdir()
    (tmp_path / ".git" / "config").write_text("[core]\n", encoding="utf-8")
    (tmp_path / "data").mkdir()
    (tmp_path / "data" / "urgencia.db").write_bytes(b"sqlite")
    (tmp_path / "lidr-specboot").mkdir()
    (tmp_path / "lidr-specboot" / "x.md").write_text("boot", encoding="utf-8")
    (tmp_path / ".cursor").mkdir()
    (tmp_path / ".cursor" / "rules.md").write_text("rules", encoding="utf-8")
    (tmp_path / ".venv").mkdir()
    (tmp_path / ".venv" / "pyvenv.cfg").write_text("home = x", encoding="utf-8")

    destino = tmp_path / "entrega-uc-christus-urgencia.zip"
    empaquetar(tmp_path, destino)
    with zipfile.ZipFile(destino) as archivo:
        nombres = archivo.namelist()

    assert "src/ok.txt" in nombres
    for prohibido in (
        ".env",
        "code-audit-report.md",
        ".git/config",
        "data/urgencia.db",
        "lidr-specboot/x.md",
        ".cursor/rules.md",
        ".venv/pyvenv.cfg",
    ):
        assert prohibido not in nombres, prohibido
