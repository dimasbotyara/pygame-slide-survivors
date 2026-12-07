#!/usr/bin/env python3
"""Build, smoke-test and archive a desktop Slide Survivors release on the host OS.

Install build requirements first:
    python -m pip install -r requirements-build.txt
Then run:
    python packaging/build.py [--output dist/release]
"""

from __future__ import annotations

import argparse
import hashlib
from importlib import metadata
import json
import os
from pathlib import Path, PurePosixPath
import platform
import shutil
import subprocess
import sys
import tarfile
import tempfile
import zipfile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from app_version import APP_NAME, __version__

FONT_ROLES = {"body", "display", "label", "mono", "poster", "emoji", "symbol"}


def target_platform() -> tuple[str, str, str]:
    if sys.platform == "win32":
        os_name = "windows"
    elif sys.platform == "darwin":
        os_name = "macos"
    elif sys.platform.startswith("linux"):
        os_name = "linux"
    else:
        raise RuntimeError(f"Unsupported build host: {sys.platform}")

    machine = platform.machine().lower()
    arch = {
        "amd64": "x86_64",
        "x64": "x86_64",
        "x86_64": "x86_64",
        "aarch64": "arm64",
        "arm64": "arm64",
    }.get(machine, machine or "unknown")
    suffix = ".zip" if os_name in {"windows", "macos"} else ".tar.gz"
    return os_name, arch, suffix


def executable_inside(bundle_root: Path, os_name: str) -> Path:
    if os_name == "windows":
        return bundle_root / "SlideSurvivors.exe"
    if os_name == "macos":
        return bundle_root / "SlideSurvivors.app" / "Contents" / "MacOS" / "SlideSurvivors"
    return bundle_root / "SlideSurvivors"


def smoke_test(executable: Path, workspace: Path, *, expect_frozen: bool) -> dict:
    if not executable.is_file():
        raise RuntimeError(f"Built executable not found: {executable}")
    run_cwd = workspace / "cwd"
    config_dir = workspace / "config"
    data_dir = workspace / "data"
    report_path = workspace / "smoke-report.json"
    run_cwd.mkdir(parents=True, exist_ok=True)

    env = os.environ.copy()
    env.update({
        "SDL_VIDEODRIVER": "dummy",
        "SDL_AUDIODRIVER": "dummy",
        "PYGAME_HIDE_SUPPORT_PROMPT": "1",
        "SLIDE_SURVIVORS_CONFIG_DIR": os.fspath(config_dir),
        "SLIDE_SURVIVORS_DATA_DIR": os.fspath(data_dir),
        "SLIDE_SURVIVORS_SMOKE_REPORT": os.fspath(report_path),
    })

    def invoke(*args: str) -> subprocess.CompletedProcess:
        return subprocess.run(
            [os.fspath(executable), *args],
            cwd=run_cwd,
            env=env,
            capture_output=True,
            text=True,
            timeout=120,
            check=False,
        )

    version = invoke("--version")
    if version.returncode != 0:
        raise RuntimeError(
            f"{executable.name} --version failed ({version.returncode}):\n"
            f"{version.stdout}\n{version.stderr}"
        )
    # Windows GUI-subsystem binaries may have no attached stdout; exit status is still checked.
    if version.stdout.strip() and __version__ not in version.stdout:
        raise RuntimeError(f"Unexpected --version output: {version.stdout!r}")

    result = invoke("--smoke-test")
    report = {}
    if report_path.is_file():
        report = json.loads(report_path.read_text(encoding="utf-8"))
    if result.returncode != 0 or not report.get("ok"):
        raise RuntimeError(
            f"{executable.name} --smoke-test failed ({result.returncode}):\n"
            f"stdout:\n{result.stdout}\nstderr:\n{result.stderr}\n"
            f"report:\n{json.dumps(report, ensure_ascii=False, indent=2)}"
        )

    problems = []
    if report.get("version") != __version__:
        problems.append(f"version {report.get('version')!r} != {__version__!r}")
    if bool(report.get("frozen")) is not expect_frozen:
        problems.append(f"frozen={report.get('frozen')!r}, expected {expect_frozen}")
    if expect_frozen and Path(report["resource_root"]).resolve() == ROOT.resolve():
        problems.append("frozen executable resolved resources back to the source checkout")
    if Path(report["config_dir"]).resolve() != config_dir.resolve():
        problems.append(f"config dir {report['config_dir']!r} did not honor SLIDE_SURVIVORS_CONFIG_DIR")
    if Path(report["data_dir"]).resolve() != data_dir.resolve():
        problems.append(f"data dir {report['data_dir']!r} did not honor SLIDE_SURVIVORS_DATA_DIR")
    if set(report.get("fonts", {})) != FONT_ROLES:
        problems.append(f"font roles verified: {sorted(report.get('fonts', {}))}")
    if report.get("cwd_unchanged") is not True or any(run_cwd.iterdir()):
        problems.append("working directory was modified during startup/smoke test")
    if problems:
        raise RuntimeError("Smoke report validation failed: " + "; ".join(problems))
    return report


def copy_licenses(stage: Path) -> None:
    font_dest = stage / "licenses" / "fonts"
    font_src = ROOT / "assets" / "fonts"
    shutil.copy2(font_src / "README.md", _ensure_parent(font_dest / "README.md"))
    ofl_count = 0
    for license_file in sorted(font_src.rglob("OFL.txt")):
        target = font_dest / license_file.relative_to(font_src)
        shutil.copy2(license_file, _ensure_parent(target))
        ofl_count += 1
    if ofl_count < len(FONT_ROLES):
        raise RuntimeError(f"Expected at least {len(FONT_ROLES)} font OFL files, found {ofl_count}")

    notices = [
        f"{APP_NAME} {__version__} — third-party Python packages",
        "",
        "Game code: MIT (see LICENSE). Bundled fonts: SIL OFL 1.1 (see licenses/fonts/).",
        "PyInstaller is a build-time tool; its bootloader uses GPLv2+ with the bootloader exception.",
        "",
    ]
    python_dest = stage / "licenses" / "python"
    for package in ("pygame", "platformdirs", "pyinstaller"):
        try:
            dist = metadata.distribution(package)
        except metadata.PackageNotFoundError:
            continue
        meta = dist.metadata
        license_label = (meta.get("License-Expression") or meta.get("License") or "See bundled license/metadata").strip()
        notices.append(f"- {dist.name} {dist.version}: {license_label.splitlines()[0]}")
        copied = 0
        for entry in dist.files or ():
            parts = Path(entry).parts
            lower_name = parts[-1].lower()
            in_license_dir = "licenses" in {part.lower() for part in parts[:-1]}
            if not (in_license_dir or lower_name.startswith(("license", "copying", "notice"))):
                continue
            source = Path(dist.locate_file(entry))
            if not source.is_file():
                continue
            safe_name = f"{copied:02d}-{'-'.join(parts[-2:])}" if in_license_dir else f"{copied:02d}-{parts[-1]}"
            target = python_dest / dist.name / safe_name
            shutil.copy2(source, _ensure_parent(target))
            copied += 1
        # Some wheels expose license text only through importlib.metadata.
        if copied == 0:
            text = None
            for key in ("License-Expression", "License"):
                candidate = meta.get(key)
                if candidate and len(candidate) > 120:
                    text = candidate
                    break
            if text:
                target = python_dest / dist.name / "LICENSE-from-metadata.txt"
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_text(text + "\n", encoding="utf-8")

    (stage / "THIRD_PARTY_NOTICES.txt").write_text("\n".join(notices) + "\n", encoding="utf-8")


def _ensure_parent(path: Path) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    return path


def stage_bundle(app_dist: Path, stage_parent: Path, os_name: str) -> Path:
    stage = stage_parent / "SlideSurvivors"
    stage.mkdir(parents=True, exist_ok=True)
    if os_name == "macos":
        shutil.copytree(app_dist / "SlideSurvivors.app", stage / "SlideSurvivors.app", symlinks=True)
    else:
        source = executable_inside(app_dist, os_name)
        target = stage / source.name
        shutil.copy2(source, target)
        if os_name == "linux":
            target.chmod(0o755)

    for name in ("LICENSE", "README.md", "README.ru.md", "CHANGELOG.md"):
        source = ROOT / name
        if source.is_file():
            shutil.copy2(source, stage / name)
    copy_licenses(stage)
    return stage


def create_archive(stage: Path, output: Path, os_name: str, arch: str, suffix: str) -> Path:
    output.mkdir(parents=True, exist_ok=True)
    archive = output / f"SlideSurvivors-{__version__}-{os_name}-{arch}{suffix}"
    if archive.exists():
        archive.unlink()

    if os_name == "windows":
        with zipfile.ZipFile(archive, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=9) as bundle:
            for path in sorted(stage.rglob("*")):
                if path.is_file():
                    arcname = (Path("SlideSurvivors") / path.relative_to(stage)).as_posix()
                    bundle.write(path, arcname)
        with zipfile.ZipFile(archive) as bundle:
            names = set(bundle.namelist())
    elif os_name == "macos":
        subprocess.run(
            ["ditto", "-c", "-k", "--sequesterRsrc", "--keepParent", os.fspath(stage), os.fspath(archive)],
            check=True,
        )
        with zipfile.ZipFile(archive) as bundle:
            names = {name.rstrip("/") for name in bundle.namelist()}
    else:
        with tarfile.open(archive, "w:gz", compresslevel=9) as bundle:
            bundle.add(stage, arcname="SlideSurvivors", recursive=True)
        with tarfile.open(archive, "r:gz") as bundle:
            names = {name.rstrip("/") for name in bundle.getnames()}

    binary_rel = executable_inside(Path("SlideSurvivors"), os_name).as_posix()
    required = {
        binary_rel,
        "SlideSurvivors/LICENSE",
        "SlideSurvivors/README.md",
        "SlideSurvivors/README.ru.md",
        "SlideSurvivors/THIRD_PARTY_NOTICES.txt",
    }
    missing = sorted(required - names)
    ofls = [
        name for name in names
        if name.startswith("SlideSurvivors/licenses/fonts/") and PurePosixPath(name).name == "OFL.txt"
    ]
    if missing or len(ofls) < len(FONT_ROLES):
        raise RuntimeError(f"Archive verification failed: missing={missing}, font OFLs={len(ofls)}")

    digest = hashlib.sha256(archive.read_bytes()).hexdigest()
    checksum = archive.with_name(archive.name + ".sha256")
    checksum.write_text(f"{digest}  {archive.name}\n", encoding="ascii")
    return archive


def extract_archive(archive: Path, destination: Path, os_name: str) -> Path:
    destination.mkdir(parents=True, exist_ok=True)
    if os_name == "windows":
        with zipfile.ZipFile(archive) as bundle:
            bundle.extractall(destination)
    elif os_name == "macos":
        subprocess.run(["ditto", "-x", "-k", os.fspath(archive), os.fspath(destination)], check=True)
    else:
        subprocess.run(["tar", "-xzf", os.fspath(archive), "-C", os.fspath(destination)], check=True)
    return executable_inside(destination / "SlideSurvivors", os_name)


def build(output: Path) -> Path:
    os_name, arch, suffix = target_platform()
    build_root = ROOT / "build" / "release"
    app_dist = build_root / "app"
    workpath = build_root / "work"
    stage_parent = build_root / "stage"
    for path in (app_dist, workpath, stage_parent):
        if path.exists():
            shutil.rmtree(path)
    app_dist.mkdir(parents=True)
    workpath.mkdir(parents=True)

    subprocess.run([
        sys.executable, "-m", "PyInstaller",
        "--noconfirm", "--clean",
        "--distpath", os.fspath(app_dist),
        "--workpath", os.fspath(workpath),
        os.fspath(ROOT / "packaging" / "slide_survivors.spec"),
    ], cwd=ROOT, check=True)

    built_exe = executable_inside(app_dist, os_name)
    with tempfile.TemporaryDirectory(prefix="slide-survivors-raw-smoke-") as folder:
        report = smoke_test(built_exe, Path(folder), expect_frozen=True)
    print(f"Raw bundle smoke test OK: {len(report['fonts'])} font roles, resource root {report['resource_root']}")

    stage = stage_bundle(app_dist, stage_parent, os_name)
    archive = create_archive(stage, output.resolve(), os_name, arch, suffix)

    # Test the exact archive after extraction too (catches lost exec bits/symlinks or missing files).
    with tempfile.TemporaryDirectory(prefix="slide-survivors-archive-smoke-") as folder:
        temp = Path(folder)
        extracted_exe = extract_archive(archive, temp / "extract", os_name)
        if os_name != "windows" and not os.access(extracted_exe, os.X_OK):
            raise RuntimeError(f"Extracted executable lost its executable bit: {extracted_exe}")
        smoke_test(extracted_exe, temp / "run", expect_frozen=True)

    size_mb = archive.stat().st_size / (1024 * 1024)
    print(f"Archive verified: {archive} ({size_mb:.1f} MiB)")
    return archive


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--output",
        type=Path,
        default=ROOT / "dist" / "release",
        help="Directory for the verified archive and .sha256 file",
    )
    args = parser.parse_args(argv)
    build(args.output)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
