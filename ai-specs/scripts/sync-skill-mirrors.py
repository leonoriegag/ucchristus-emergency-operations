"""Synchronize Cursor and Claude skill mirrors from canonical LIDR skills.

Canonical source: ``ai-specs/skills/``.
Generated mirrors: ``.cursor/skills/`` and ``.claude/skills/``.

This tool copies regular files only. It never creates symbolic links or
junctions. Mirror trees are byte-identical copies so Cursor can discover
``.cursor/skills/<name>/SKILL.md`` on Windows without symlink privileges.

Commands:
    python ai-specs/scripts/sync-skill-mirrors.py sync
    python ai-specs/scripts/sync-skill-mirrors.py check
    python ai-specs/scripts/sync-skill-mirrors.py report

Exit codes: 0 success, 1 validation/divergence, 2 execution or configuration error.
"""

from __future__ import annotations

import argparse
import hashlib
import os
import shutil
import sys
from dataclasses import dataclass, field
from pathlib import Path, PurePosixPath

CANONICAL_REL = Path("ai-specs") / "skills"
MIRROR_RELS = (Path(".cursor") / "skills", Path(".claude") / "skills")
POINTER_PREFIX = "../../ai-specs/skills/"
CHUNK_SIZE = 1024 * 1024
EXIT_OK = 0
EXIT_DIVERGENCE = 1
EXIT_ERROR = 2


@dataclass(frozen=True)
class FileIssue:
    """A single path-level mismatch between canonical skills and a mirror."""

    path: str
    detail: str


@dataclass
class MirrorReport:
    """Aggregate result of comparing or synchronizing skill mirrors."""

    exit_code: int
    canonical_skill_count: int = 0
    mirror_skill_counts: dict[str, int] = field(default_factory=dict)
    compared_files: int = 0
    identical_files: int = 0
    missing_files: list[FileIssue] = field(default_factory=list)
    extra_files: list[FileIssue] = field(default_factory=list)
    divergent_files: list[FileIssue] = field(default_factory=list)
    messages: list[str] = field(default_factory=list)


class MirrorError(Exception):
    """Unrecoverable configuration or filesystem error."""


def discover_repo_root() -> Path:
    """Return the repository root derived from this script's location."""

    return Path(__file__).resolve().parents[2]


def _contained_in(path: Path, parent: Path) -> bool:
    try:
        path.resolve().relative_to(parent.resolve())
        return True
    except ValueError:
        return False


def _sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        while True:
            chunk = handle.read(CHUNK_SIZE)
            if not chunk:
                break
            digest.update(chunk)
    return digest.hexdigest()


def _iter_regular_files(root: Path) -> dict[str, Path]:
    """Map posix-relative paths to files under *root*, without following links."""

    if not root.exists():
        return {}
    if root.is_symlink():
        raise MirrorError(f"Refusing to follow symlink: {root}")
    files: dict[str, Path] = {}
    for dirpath, dirnames, filenames in os.walk(root, topdown=True, followlinks=False):
        current = Path(dirpath)
        if current.is_symlink() and current != root:
            dirnames[:] = []
            continue
        dirnames[:] = sorted(name for name in dirnames if not (current / name).is_symlink())
        for name in sorted(filenames):
            path = current / name
            if path.is_symlink():
                raise MirrorError(f"Refusing to follow symlink: {path}")
            if not path.is_file():
                continue
            relative = path.relative_to(root).as_posix()
            if ".." in PurePosixPath(relative).parts:
                raise MirrorError(f"Path escapes managed directory: {path}")
            if not _contained_in(path, root):
                raise MirrorError(f"Path escapes managed directory: {path}")
            files[relative] = path
    return files


def _list_skill_dirs(skills_root: Path) -> list[Path]:
    if not skills_root.is_dir() or skills_root.is_symlink():
        raise MirrorError(
            f"Canonical skills directory is missing or not a directory: {skills_root}"
        )
    skills: list[Path] = []
    for entry in sorted(skills_root.iterdir(), key=lambda item: item.name):
        if entry.name.startswith("."):
            continue
        if entry.is_symlink():
            raise MirrorError(f"Refusing to follow symlink: {entry}")
        if entry.is_dir():
            skills.append(entry)
    return skills


def _validate_canonical_skills(skills: list[Path]) -> None:
    missing = [skill.name for skill in skills if not (skill / "SKILL.md").is_file()]
    if missing:
        raise MirrorError("Canonical skill(s) missing SKILL.md: " + ", ".join(missing))


def _is_safe_pointer(path: Path, skill_name: str) -> bool:
    if not path.is_file() or path.is_symlink() or path.is_dir():
        return False
    expected = f"{POINTER_PREFIX}{skill_name}"
    try:
        text = path.read_text(encoding="utf-8").strip().replace("\\", "/")
    except OSError:
        return False
    return text == expected


def _mirror_skill_count(mirror_root: Path, canonical_names: set[str]) -> int:
    if not mirror_root.exists():
        return 0
    count = 0
    for entry in mirror_root.iterdir():
        if entry.name not in canonical_names:
            continue
        if entry.is_dir() and not entry.is_symlink() and (entry / "SKILL.md").is_file():
            count += 1
    return count


def _compare_skill(
    canonical: Path,
    dest: Path,
    mirror_label: str,
) -> tuple[list[FileIssue], list[FileIssue], list[FileIssue], int, int]:
    missing: list[FileIssue] = []
    extra: list[FileIssue] = []
    divergent: list[FileIssue] = []
    identical = 0
    compared = 0
    dest_label = f"{mirror_label}/{canonical.name}"

    if not dest.exists():
        for relative in _iter_regular_files(canonical):
            missing.append(FileIssue(f"{dest_label}/{relative}", "missing from mirror"))
            compared += 1
        return missing, extra, divergent, identical, compared

    if dest.is_symlink():
        divergent.append(FileIssue(dest_label, "mirror entry is a symlink"))
        return missing, extra, divergent, identical, compared

    if dest.is_file():
        if _is_safe_pointer(dest, canonical.name):
            for relative in _iter_regular_files(canonical):
                divergent.append(
                    FileIssue(
                        f"{dest_label}/{relative}",
                        "mirror is a text pointer, not a skill directory",
                    )
                )
                compared += 1
            return missing, extra, divergent, identical, compared
        divergent.append(FileIssue(dest_label, "mirror is a non-pointer file"))
        return missing, extra, divergent, identical, compared

    source_files = _iter_regular_files(canonical)
    dest_files = _iter_regular_files(dest)
    compared = len(set(source_files) | set(dest_files))

    for relative, source_path in source_files.items():
        dest_path = dest_files.get(relative)
        issue_path = f"{dest_label}/{relative}"
        if dest_path is None:
            missing.append(FileIssue(issue_path, "missing from mirror"))
            continue
        try:
            source_hash = _sha256_file(source_path)
            dest_hash = _sha256_file(dest_path)
        except OSError as exc:
            divergent.append(FileIssue(issue_path, f"unreadable: {exc}"))
            continue
        if source_hash == dest_hash:
            identical += 1
        else:
            divergent.append(
                FileIssue(
                    issue_path,
                    f"content differs (canonical={source_hash} mirror={dest_hash})",
                )
            )

    for relative in dest_files:
        if relative not in source_files:
            extra.append(FileIssue(f"{dest_label}/{relative}", "extra file in mirror"))

    return missing, extra, divergent, identical, compared


def _build_report(repo_root: Path) -> MirrorReport:
    canonical_root = repo_root / CANONICAL_REL
    skills = _list_skill_dirs(canonical_root)
    _validate_canonical_skills(skills)
    names = {skill.name for skill in skills}
    report = MirrorReport(exit_code=EXIT_OK, canonical_skill_count=len(skills))

    for mirror_rel in MIRROR_RELS:
        mirror_root = repo_root / mirror_rel
        label = mirror_rel.as_posix()
        report.mirror_skill_counts[label] = _mirror_skill_count(mirror_root, names)
        if mirror_root.exists() and (mirror_root.is_symlink() or not mirror_root.is_dir()):
            raise MirrorError(f"Mirror path is not a directory: {mirror_root}")

        if mirror_root.is_dir():
            for entry in sorted(mirror_root.iterdir(), key=lambda item: item.name):
                if entry.name not in names:
                    report.extra_files.append(
                        FileIssue(f"{label}/{entry.name}", "unmanaged extra entry in mirror root")
                    )

        for skill in skills:
            dest = mirror_root / skill.name
            missing, extra, divergent, identical, compared = _compare_skill(skill, dest, label)
            report.missing_files.extend(missing)
            report.extra_files.extend(extra)
            report.divergent_files.extend(divergent)
            report.identical_files += identical
            report.compared_files += compared

    if report.missing_files or report.extra_files or report.divergent_files:
        report.exit_code = EXIT_DIVERGENCE
    return report


def check_mirrors(repo_root: Path) -> MirrorReport:
    """Compare canonical skills against both mirrors using SHA-256 hashes."""

    try:
        return _build_report(repo_root)
    except MirrorError as exc:
        return MirrorReport(exit_code=EXIT_ERROR, messages=[str(exc)])
    except OSError as exc:
        return MirrorReport(exit_code=EXIT_ERROR, messages=[f"Filesystem error: {exc}"])


def _copy_skill_tree(source_root: Path, dest_root: Path) -> None:
    files = _iter_regular_files(source_root)
    dest_root.mkdir(parents=True, exist_ok=True)
    for relative, source in files.items():
        dest = dest_root / Path(*PurePosixPath(relative).parts)
        if not _contained_in(dest, dest_root):
            raise MirrorError(f"Refusing to write outside mirror: {dest}")
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(source, dest)


def _plan_is_safe(canonical: Path, dest: Path) -> tuple[bool, str]:
    """Return whether *dest* may be replaced or filled from *canonical*."""

    if not dest.exists():
        return True, "missing"
    if dest.is_symlink():
        return False, "mirror entry is a symlink"
    if dest.is_file():
        if _is_safe_pointer(dest, canonical.name):
            return True, "pointer"
        return False, "mirror is a non-pointer file with local content"
    if not dest.is_dir():
        return False, "mirror entry is not a file or directory"

    source_files = _iter_regular_files(canonical)
    dest_files = _iter_regular_files(dest)
    extras = sorted(set(dest_files) - set(source_files))
    if extras:
        return False, "mirror has extra files: " + ", ".join(extras)
    for relative, dest_path in dest_files.items():
        source_path = source_files[relative]
        if _sha256_file(source_path) != _sha256_file(dest_path):
            return False, f"local modification at {relative}"
    return True, "identical-or-subset"


def sync_mirrors(repo_root: Path) -> MirrorReport:
    """Create or refresh generated skill mirrors from the canonical source."""

    try:
        canonical_root = repo_root / CANONICAL_REL
        skills = _list_skill_dirs(canonical_root)
        _validate_canonical_skills(skills)
        blockers: list[str] = []
        actions: list[tuple[Path, Path, str]] = []

        for mirror_rel in MIRROR_RELS:
            mirror_root = repo_root / mirror_rel
            if mirror_root.exists() and (mirror_root.is_symlink() or not mirror_root.is_dir()):
                raise MirrorError(f"Mirror path is not a directory: {mirror_root}")
            mirror_root.mkdir(parents=True, exist_ok=True)
            for skill in skills:
                dest = mirror_root / skill.name
                safe, reason = _plan_is_safe(skill, dest)
                if not safe:
                    blockers.append(f"{mirror_rel.as_posix()}/{skill.name}: {reason}")
                    continue
                actions.append((skill, dest, reason))

        if blockers:
            report = MirrorReport(exit_code=EXIT_DIVERGENCE, canonical_skill_count=len(skills))
            report.messages = [
                "Refusing to overwrite local mirror changes:",
                *blockers,
                "Edit ai-specs/skills/ instead, or restore the mirror files, then re-run sync.",
            ]
            return report

        for skill, dest, reason in actions:
            if reason == "pointer":
                staging = dest.parent / f".{dest.name}.sync-tmp"
                if staging.exists():
                    if staging.is_dir() and not staging.is_symlink():
                        shutil.rmtree(staging)
                    else:
                        raise MirrorError(f"Staging path is not a safe directory: {staging}")
                _copy_skill_tree(skill, staging)
                dest.unlink()
                staging.rename(dest)
            elif reason == "missing":
                _copy_skill_tree(skill, dest)
            else:
                source_files = _iter_regular_files(skill)
                dest_files = _iter_regular_files(dest)
                for relative, source in source_files.items():
                    if relative in dest_files:
                        continue
                    target = dest / Path(*PurePosixPath(relative).parts)
                    if not _contained_in(target, dest):
                        raise MirrorError(f"Refusing to write outside mirror: {target}")
                    target.parent.mkdir(parents=True, exist_ok=True)
                    shutil.copyfile(source, target)

        return _build_report(repo_root)
    except MirrorError as exc:
        return MirrorReport(exit_code=EXIT_ERROR, messages=[str(exc)])
    except OSError as exc:
        return MirrorReport(exit_code=EXIT_ERROR, messages=[f"Filesystem error: {exc}"])


def _print_issues(title: str, issues: list[FileIssue]) -> None:
    print(f"{title}: {len(issues)}")
    for issue in issues:
        print(f"  - {issue.path}: {issue.detail}")


def _print_report(report: MirrorReport) -> None:
    for message in report.messages:
        print(message)
    print(f"Canonical skills: {report.canonical_skill_count}")
    for label, count in report.mirror_skill_counts.items():
        print(f"Skills in {label}: {count}")
    print(f"Files compared: {report.compared_files}")
    print(f"Identical files: {report.identical_files}")
    _print_issues("Missing files", report.missing_files)
    _print_issues("Extra files", report.extra_files)
    _print_issues("Divergent files", report.divergent_files)
    status = "OK" if report.exit_code == EXIT_OK else "FAILED"
    print(f"Global status: {status} (exit {report.exit_code})")


def run_cli(argv: list[str] | None = None) -> int:
    """Parse CLI arguments and run sync, check, or report."""

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "command",
        choices=("sync", "check", "report"),
        help="sync copies mirrors, check verifies hashes, report prints a summary",
    )
    parser.add_argument(
        "--repo",
        type=Path,
        default=None,
        help="Repository root (defaults to the root derived from this script path)",
    )
    args = parser.parse_args(argv)
    repo_root = args.repo.resolve() if args.repo is not None else discover_repo_root()

    if args.command == "sync":
        report = sync_mirrors(repo_root)
        if report.exit_code == EXIT_OK:
            print("Skill mirrors synchronized.")
        _print_report(report)
        return report.exit_code
    if args.command == "check":
        report = check_mirrors(repo_root)
        _print_report(report)
        return report.exit_code
    report = check_mirrors(repo_root)
    _print_report(report)
    return report.exit_code


def main() -> int:
    return run_cli()


if __name__ == "__main__":
    sys.exit(main())
