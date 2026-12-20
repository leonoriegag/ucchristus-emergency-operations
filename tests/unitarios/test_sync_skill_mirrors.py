"""Tests for the LIDR skill-mirror sync tool."""

from __future__ import annotations

import importlib.util
import os
import sys
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[2]
SCRIPT_PATH = REPO_ROOT / "ai-specs" / "scripts" / "sync-skill-mirrors.py"


def _load_module() -> object:
    spec = importlib.util.spec_from_file_location("sync_skill_mirrors", SCRIPT_PATH)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules["sync_skill_mirrors"] = module
    spec.loader.exec_module(module)
    return module


@pytest.fixture(scope="module")
def mirrors() -> object:
    return _load_module()


@pytest.fixture
def repo(tmp_path: Path, mirrors: object) -> Path:
    root = tmp_path / "repo"
    skills = root / "ai-specs" / "skills"
    (skills / "alpha").mkdir(parents=True)
    (skills / "alpha" / "SKILL.md").write_text("# alpha\n", encoding="utf-8")
    (skills / "beta").mkdir()
    (skills / "beta" / "SKILL.md").write_text("# beta\n", encoding="utf-8")
    (skills / "beta" / "references").mkdir()
    (skills / "beta" / "references" / "guide.md").write_text("guide\n", encoding="utf-8")
    (skills / "beta" / ".hidden.txt").write_text("secret\n", encoding="utf-8")
    (root / ".cursor" / "skills").mkdir(parents=True)
    (root / ".claude" / "skills").mkdir(parents=True)
    for name in ("alpha", "beta"):
        (root / ".cursor" / "skills" / name).write_text(
            f"../../ai-specs/skills/{name}\n", encoding="utf-8"
        )
        (root / ".claude" / "skills" / name).write_text(
            f"../../ai-specs/skills/{name}\n", encoding="utf-8"
        )
    return root


def test_discover_repo_root_from_script_location(mirrors: object) -> None:
    assert mirrors.discover_repo_root() == REPO_ROOT


def test_check_fails_on_pointer_files(repo: Path, mirrors: object) -> None:
    result = mirrors.check_mirrors(repo)
    assert result.exit_code == 1
    assert result.divergent_files


def test_sync_replaces_pointer_files_and_is_idempotent(repo: Path, mirrors: object) -> None:
    first = mirrors.sync_mirrors(repo)
    assert first.exit_code == 0
    assert (repo / ".cursor" / "skills" / "beta" / "references" / "guide.md").read_text(
        encoding="utf-8"
    ) == "guide\n"
    assert (repo / ".claude" / "skills" / "beta" / ".hidden.txt").read_text(
        encoding="utf-8"
    ) == "secret\n"
    second = mirrors.sync_mirrors(repo)
    assert second.exit_code == 0
    check = mirrors.check_mirrors(repo)
    assert check.exit_code == 0
    assert check.canonical_skill_count == 2
    assert check.identical_files >= 8


def test_sync_aborts_on_local_mirror_edit(repo: Path, mirrors: object) -> None:
    assert mirrors.sync_mirrors(repo).exit_code == 0
    edited = repo / ".cursor" / "skills" / "alpha" / "SKILL.md"
    edited.write_text("# local edit\n", encoding="utf-8")
    result = mirrors.sync_mirrors(repo)
    assert result.exit_code == 1
    assert edited.read_text(encoding="utf-8") == "# local edit\n"
    assert (repo / "ai-specs" / "skills" / "alpha" / "SKILL.md").read_text(
        encoding="utf-8"
    ) == "# alpha\n"


def test_check_detects_extra_and_missing_files(repo: Path, mirrors: object) -> None:
    assert mirrors.sync_mirrors(repo).exit_code == 0
    extra = repo / ".claude" / "skills" / "alpha" / "extra.md"
    extra.write_text("nope\n", encoding="utf-8")
    (repo / ".cursor" / "skills" / "beta" / "references" / "guide.md").unlink()
    result = mirrors.check_mirrors(repo)
    assert result.exit_code == 1
    extra_paths = {item.path for item in result.extra_files}
    missing_paths = {item.path for item in result.missing_files}
    assert any(path.endswith("alpha/extra.md") for path in extra_paths)
    assert any(path.endswith("beta/references/guide.md") for path in missing_paths)


def test_cli_independent_of_cwd(
    repo: Path, mirrors: object, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.chdir(repo / "ai-specs")
    code = mirrors.run_cli(["--repo", str(repo), "sync"])
    assert code == 0
    code = mirrors.run_cli(["--repo", str(repo), "check"])
    assert code == 0


def test_rejects_symlink_in_canonical(tmp_path: Path, mirrors: object) -> None:
    root = tmp_path / "linked"
    skill = root / "ai-specs" / "skills" / "alpha"
    skill.mkdir(parents=True)
    target = skill / "real.md"
    target.write_text("real\n", encoding="utf-8")
    (skill / "SKILL.md").write_text("# alpha\n", encoding="utf-8")
    link = skill / "link.md"
    try:
        os.symlink(target, link)
    except OSError:
        pytest.skip("symlinks are not available in this environment")
    if not link.is_symlink():
        pytest.skip("symlink creation produced a regular file")
    (root / ".cursor" / "skills").mkdir(parents=True)
    (root / ".claude" / "skills").mkdir(parents=True)
    result = mirrors.sync_mirrors(root)
    assert result.exit_code == 2
