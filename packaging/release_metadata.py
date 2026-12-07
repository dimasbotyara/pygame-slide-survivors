#!/usr/bin/env python3
"""Validate release tags against app_version.py and verify multi-OS release artifacts."""

from __future__ import annotations

import argparse
import hashlib
from pathlib import Path
import re
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from app_version import __version__

SEMVER_TAG = re.compile(
    r"^v(?P<version>(?:0|[1-9][0-9]*)[.](?:0|[1-9][0-9]*)[.](?:0|[1-9][0-9]*)"
    r"(?:-(?:0|[1-9][0-9]*|[0-9]*[A-Za-z-][0-9A-Za-z-]*)"
    r"(?:[.](?:0|[1-9][0-9]*|[0-9]*[A-Za-z-][0-9A-Za-z-]*))*)?)$"
)


def validate_tag(tag: str, *, check_main: bool = False) -> tuple[str, bool]:
    match = SEMVER_TAG.fullmatch(tag.strip())
    if not match:
        raise ValueError(
            f"Invalid release tag {tag!r}: expected vMAJOR.MINOR.PATCH or vMAJOR.MINOR.PATCH-rc.N"
        )
    version = match.group("version")
    expected = f"v{__version__}"
    if tag != expected:
        raise ValueError(
            f"Tag {tag!r} does not match app_version.__version__ ({__version__!r}); "
            f"expected {expected!r}. Bump app_version.py in a merged PR before tagging."
        )
    if check_main:
        subprocess.run(
            ["git", "fetch", "--no-tags", "origin", "+refs/heads/main:refs/remotes/origin/main"],
            cwd=ROOT,
            check=True,
        )
        commit = subprocess.run(
            ["git", "rev-list", "-n", "1", tag],
            cwd=ROOT,
            check=True,
            capture_output=True,
            text=True,
        ).stdout.strip()
        ancestor = subprocess.run(
            ["git", "merge-base", "--is-ancestor", commit, "origin/main"],
            cwd=ROOT,
            check=False,
        )
        if ancestor.returncode != 0:
            raise ValueError(f"Release tag {tag} points to {commit}, which is not on origin/main")
    prerelease = "-" in version
    return version, prerelease


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def prepare_checksums(directory: Path) -> list[Path]:
    if not directory.is_dir():
        raise ValueError(f"Artifacts directory does not exist: {directory}")
    prefix = f"SlideSurvivors-{__version__}-"
    archives = sorted(
        path for path in directory.iterdir()
        if path.is_file()
        and path.name.startswith(prefix)
        and (path.name.endswith(".zip") or path.name.endswith(".tar.gz"))
    )
    targets = set()
    for path in archives:
        stem = path.name[:-4] if path.name.endswith(".zip") else path.name[:-7]
        parts = stem[len(prefix):].split("-")
        if len(parts) != 2:
            raise ValueError(f"Unexpected archive name: {path.name}")
        targets.add(tuple(parts))

    missing_systems = {"windows", "linux", "macos"} - {os_name for os_name, _ in targets}
    if missing_systems or len(archives) != len(targets):
        raise ValueError(
            f"Incomplete release matrix in {directory}: found {sorted(targets)}, "
            f"missing OS={sorted(missing_systems)}"
        )

    lines = []
    for path in archives:
        checksum_file = path.with_name(path.name + ".sha256")
        if not checksum_file.is_file():
            raise ValueError(f"Missing per-build checksum: {checksum_file.name}")
        recorded = checksum_file.read_text(encoding="ascii").split()[0]
        actual = sha256(path)
        if recorded != actual:
            raise ValueError(f"Checksum mismatch for {path.name}")
        lines.append(f"{actual}  {path.name}")
        print(f"verified {path.name}: {actual}")

    summary = directory / "SHA256SUMS.txt"
    summary.write_text("\n".join(lines) + "\n", encoding="ascii")
    print(f"Wrote {summary} for {len(archives)} archives ({', '.join(sorted(f'{o}/{a}' for o, a in targets))})")
    return archives


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)

    tag_parser = sub.add_parser("tag", help="Validate tag == v + app_version.__version__")
    tag_parser.add_argument("--tag", required=True)
    tag_parser.add_argument("--check-main", action="store_true")
    tag_parser.add_argument("--github-output", type=Path)

    sum_parser = sub.add_parser("checksums", help="Verify build checksums and write SHA256SUMS.txt")
    sum_parser.add_argument("--artifacts-dir", type=Path, required=True)

    args = parser.parse_args(argv)
    try:
        if args.command == "tag":
            version, prerelease = validate_tag(args.tag, check_main=args.check_main)
            if args.github_output:
                with args.github_output.open("a", encoding="utf-8") as handle:
                    handle.write(f"version={version}\nprerelease={'true' if prerelease else 'false'}\n")
            print(f"Release tag {args.tag} OK (prerelease={str(prerelease).lower()})")
        else:
            prepare_checksums(args.artifacts_dir.resolve())
    except (OSError, ValueError, subprocess.CalledProcessError) as exc:
        print(f"Release metadata error: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
