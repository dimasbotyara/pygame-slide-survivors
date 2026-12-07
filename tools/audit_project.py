#!/usr/bin/env python3
"""Static release-readiness audit using only the Python standard library.

Checks:
  * every non-stdlib import in game code is declared in requirements.txt;
  * build/tool imports are declared in requirements-build.txt;
  * no hardcoded absolute user/project paths appear in code or project text;
  * every bundled font, its OFL license, documentation links and website media exist;
  * the PyInstaller spec bundles assets, documentation, licenses and app metadata.
"""

from __future__ import annotations

import argparse
import ast
import os
from pathlib import Path, PurePosixPath, PureWindowsPath
import re
import struct
import sys
from typing import Iterable

ROOT = Path(__file__).resolve().parents[1]
SKIP_DIRS = {
    ".git", ".venv", "venv", "env", "__pycache__", "node_modules", "dist",
    "build", ".angular", ".mypy_cache", ".pytest_cache", ".ruff_cache",
}
TEXT_SUFFIXES = {
    "", ".py", ".spec", ".md", ".txt", ".json", ".yml", ".yaml", ".toml",
    ".ini", ".cfg", ".mjs", ".js", ".ts", ".html", ".css", ".svg",
}
IMPORT_TO_DIST = {"PIL": "pillow", "yaml": "pyyaml"}
REQ_NAME = re.compile(r"^([A-Za-z0-9][A-Za-z0-9._-]*)\s*(\[[^\]]*\])?\s*(==|>=|<=|~=|!=|>|<)\s*(\S+)")
DRIVE_PATH = re.compile(r"(?<![A-Za-z0-9_])[A-Za-z]:[\\/]")
UNIX_USER_PREFIXES = tuple("/" + part + "/" for part in ("home", "Users", "mnt", "media", "opt"))


def normalize_dist(name: str) -> str:
    return re.sub(r"[-_.]+", "-", name).lower()


def rel(path: Path) -> str:
    try:
        return path.resolve().relative_to(ROOT).as_posix()
    except ValueError:
        return os.fspath(path)


def read_requirements(path: Path, errors: list[str], seen: set[Path] | None = None) -> set[str]:
    seen = set() if seen is None else seen
    resolved = path.resolve()
    if resolved in seen:
        return set()
    seen.add(resolved)
    if not path.is_file():
        errors.append(f"Missing dependency file: {rel(path)}")
        return set()

    packages: set[str] = set()
    for lineno, raw in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
        line = raw.split(" #", 1)[0].strip()
        if not line or line.startswith("#"):
            continue
        if line.startswith(("-r ", "--requirement ")):
            nested = line.split(None, 1)[1].strip()
            packages.update(read_requirements(path.parent / nested, errors, seen))
            continue
        if line.startswith("-") or "://" in line or line.startswith((".", "/", "~")) or " @ " in line:
            errors.append(f"{rel(path)}:{lineno}: non-registry or local dependency is not allowed: {raw!r}")
            continue
        match = REQ_NAME.match(line)
        if not match:
            errors.append(f"{rel(path)}:{lineno}: expected a pinned package requirement, got {raw!r}")
            continue
        name, _, operator, _version = match.groups()
        if operator != "==":
            errors.append(f"{rel(path)}:{lineno}: pin direct dependencies with '==', got {raw!r}")
        packages.add(normalize_dist(name))
    return packages


def iter_project_files() -> Iterable[Path]:
    for current, dirs, files in os.walk(ROOT):
        dirs[:] = sorted(d for d in dirs if d not in SKIP_DIRS)
        for name in sorted(files):
            yield Path(current) / name


def imports_in(path: Path, errors: list[str]) -> set[str]:
    try:
        tree = ast.parse(path.read_text(encoding="utf-8"), filename=os.fspath(path))
    except (SyntaxError, UnicodeDecodeError) as exc:
        errors.append(f"{rel(path)}: cannot parse Python: {exc}")
        return set()
    found: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            found.update(alias.name.split(".", 1)[0] for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.level == 0 and node.module:
            found.add(node.module.split(".", 1)[0])
    return found


def audit_dependencies(errors: list[str]) -> tuple[set[str], set[str], int]:
    runtime_deps = read_requirements(ROOT / "requirements.txt", errors)
    build_deps = read_requirements(ROOT / "requirements-build.txt", errors)
    if not runtime_deps <= build_deps:
        missing = ", ".join(sorted(runtime_deps - build_deps))
        errors.append(f"requirements-build.txt must include all runtime dependencies (missing: {missing})")

    runtime_files = sorted(ROOT.glob("*.py"))
    local = {path.stem for path in runtime_files}
    stdlib = set(sys.stdlib_module_names) | {"__future__"}

    def external(imports: set[str]) -> set[str]:
        return {
            normalize_dist(IMPORT_TO_DIST.get(name, name))
            for name in imports - stdlib - local
        }

    runtime_imports: set[str] = set()
    for path in runtime_files:
        runtime_imports.update(imports_in(path, errors))
    undeclared = external(runtime_imports) - runtime_deps
    if undeclared:
        errors.append("Undeclared runtime dependencies: " + ", ".join(sorted(undeclared)))

    build_files = sorted((ROOT / "tools").rglob("*.py"))
    build_files += sorted((ROOT / "packaging").rglob("*.py"))
    build_files += sorted((ROOT / "packaging").glob("*.spec"))
    build_imports: set[str] = set()
    for path in build_files:
        build_imports.update(imports_in(path, errors))
    build_undeclared = external(build_imports) - build_deps
    if build_undeclared:
        errors.append("Undeclared build/tool dependencies: " + ", ".join(sorted(build_undeclared)))

    return runtime_deps, build_deps, len(runtime_files)


def has_forbidden_user_path(text: str) -> bool:
    if DRIVE_PATH.search(text):
        return True
    # URLs contain '://', never '<slash>home/' or '<slash>Users/'.
    return any(prefix in text for prefix in UNIX_USER_PREFIXES)


def audit_paths(errors: list[str]) -> None:
    for path in iter_project_files():
        if path.suffix.lower() not in TEXT_SUFFIXES and path.name != ".gitignore":
            continue
        if path.name == "package-lock.json":
            continue
        try:
            text = path.read_text(encoding="utf-8")
        except UnicodeDecodeError:
            continue
        for lineno, line in enumerate(text.splitlines(), 1):
            if has_forbidden_user_path(line):
                errors.append(f"{rel(path)}:{lineno}: hardcoded absolute user/machine path")

        if path.suffix in {".py", ".spec"}:
            try:
                tree = ast.parse(text, filename=os.fspath(path))
            except SyntaxError:
                continue
            for node in ast.walk(tree):
                if not isinstance(node, ast.Constant) or not isinstance(node.value, str):
                    continue
                value = node.value
                if DRIVE_PATH.search(value):
                    errors.append(f"{rel(path)}:{node.lineno}: absolute drive path literal")
                elif value.startswith("/") and len(value) > 1:
                    errors.append(f"{rel(path)}:{node.lineno}: absolute POSIX path literal {value!r}")


def literal_assignment(path: Path, variable: str):
    tree = ast.parse(path.read_text(encoding="utf-8"), filename=os.fspath(path))
    for node in tree.body:
        if isinstance(node, ast.Assign) and any(
            isinstance(target, ast.Name) and target.id == variable for target in node.targets
        ):
            return ast.literal_eval(node.value)
    raise ValueError(f"{variable} not found in {rel(path)}")


def audit_resources(errors: list[str]) -> int:
    try:
        faces = literal_assignment(ROOT / "typography.py", "FACES")
    except (ValueError, SyntaxError) as exc:
        errors.append(f"Cannot inspect bundled font table: {exc}")
        return 0

    if len(faces) < 7:
        errors.append(f"Expected all UI font roles (body/display/label/mono/poster/emoji/symbol), got {sorted(faces)}")
    for role, relative in sorted(faces.items()):
        pure = PurePosixPath(relative)
        if pure.is_absolute() or ".." in pure.parts or PureWindowsPath(relative).is_absolute():
            errors.append(f"Font {role!r} must use a safe relative path, got {relative!r}")
            continue
        font_path = ROOT / "assets" / "fonts" / Path(*pure.parts)
        if not font_path.is_file() or font_path.stat().st_size == 0:
            errors.append(f"Missing font for role {role!r}: assets/fonts/{relative}")
        license_path = font_path.parent / "OFL.txt"
        if not license_path.is_file() or license_path.stat().st_size == 0:
            errors.append(f"Missing OFL license beside font: {rel(license_path)}")

    for asset in sorted((ROOT / "assets").rglob("*")):
        if asset.is_file() and asset.stat().st_size == 0:
            errors.append(f"Empty asset file: {rel(asset)}")

    icon = ROOT / "packaging" / "icon.png"
    try:
        header = icon.read_bytes()[:24]
        width, height = struct.unpack(">II", header[16:24])
        if header[:8] != b"\x89PNG\r\n\x1a\n" or width < 256 or height < 256:
            raise ValueError("expected a PNG of at least 256x256")
    except (OSError, ValueError, struct.error) as exc:
        errors.append(f"Invalid desktop bundle icon packaging/icon.png: {exc}")

    spec_path = ROOT / "packaging" / "slide_survivors.spec"
    spec_text = spec_path.read_text(encoding="utf-8") if spec_path.is_file() else ""
    for required in ("assets", "LICENSE", "README.md", "README.ru.md", "icon.png", "__version__"):
        if required not in spec_text:
            errors.append(f"packaging/slide_survivors.spec does not reference {required!r}")

    # README links/images must resolve inside a clean checkout.
    link_pattern = re.compile(r"!?\[[^\]]*\]\(([^)]+)\)")
    for doc_name in ("README.md", "README.ru.md"):
        doc = ROOT / doc_name
        if not doc.is_file():
            errors.append(f"Missing {doc_name}")
            continue
        for target in link_pattern.findall(doc.read_text(encoding="utf-8")):
            target = target.strip().split("#", 1)[0]
            if not target or "://" in target or target.startswith(("mailto:", "#")):
                continue
            if not (doc.parent / target).exists():
                errors.append(f"{doc_name}: broken relative link {target!r}")

    gallery = (
        "ingame", "mainmenu", "selecthero", "bestiary",
        "achievements", "settings", "pausemenu", "gameover",
    )
    for name in gallery:
        for lang in ("en", "ru"):
            shot = ROOT / "screenshots" / f"{name}-{lang}.png"
            if not shot.is_file() or shot.stat().st_size == 0:
                errors.append(f"Missing screenshot used by README/website: {rel(shot)}")
    for name in ("golos.ttf", "mono.ttf", "russo.ttf"):
        if not (ROOT / "website" / "public" / "fonts" / name).is_file():
            errors.append(f"Missing website font: website/public/fonts/{name}")

    return len(faces)


def run_audit() -> list[str]:
    errors: list[str] = []
    runtime_deps, build_deps, module_count = audit_dependencies(errors)
    audit_paths(errors)
    font_count = audit_resources(errors)
    if not errors:
        print(
            f"Project audit OK: {module_count} runtime modules; "
            f"runtime dependencies: {', '.join(sorted(runtime_deps))}; "
            f"build dependencies: {', '.join(sorted(build_deps - runtime_deps))}; "
            f"{font_count} bundled font roles with OFL licenses; no hardcoded user paths."
        )
    return errors


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.parse_args(argv)
    errors = run_audit()
    for error in errors:
        print(f"AUDIT ERROR: {error}", file=sys.stderr)
    return 1 if errors else 0


if __name__ == "__main__":
    raise SystemExit(main())
