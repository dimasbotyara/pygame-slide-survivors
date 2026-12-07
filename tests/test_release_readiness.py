"""Release engineering regressions: paths, resources, migration, clean exports and tags."""
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")
os.environ.setdefault("PYGAME_HIDE_SUPPORT_PROMPT", "1")

import pygame  # noqa: E402
import achievements  # noqa: E402
import app_paths  # noqa: E402
import highscores  # noqa: E402
import settings_manager  # noqa: E402
from app_version import APP_NAME, __version__  # noqa: E402
from main import Game  # noqa: E402
from translations import set_language  # noqa: E402
from typography import FACES  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]


class ReleaseReadinessTests(unittest.TestCase):
    def setUp(self):
        self.tmp = TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.addCleanup(set_language, "ru")
        self.base = Path(self.tmp.name)

    def isolated_env(self, extra=None):
        env = os.environ.copy()
        env.pop("PYTHONPATH", None)
        env.update({
            "SDL_VIDEODRIVER": "dummy",
            "SDL_AUDIODRIVER": "dummy",
            "PYGAME_HIDE_SUPPORT_PROMPT": "1",
            app_paths.CONFIG_DIR_ENV: str(self.base / "os-config"),
            app_paths.DATA_DIR_ENV: str(self.base / "os-data"),
        })
        if extra:
            env.update(extra)
        return env

    def test_static_project_audit(self):
        result = subprocess.run(
            [sys.executable, str(ROOT / "tools" / "audit_project.py")],
            cwd=self.base,
            capture_output=True,
            text=True,
            timeout=60,
        )
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("Project audit OK", result.stdout)

    def test_frozen_resource_lookup_uses_meipass_not_source_or_cwd(self):
        bundle = self.base / "bundle"
        for relative in FACES.values():
            source = ROOT / "assets" / "fonts" / relative
            target = bundle / "assets" / "fonts" / relative
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(source, target)
        script = (
            "import sys; from pathlib import Path; "
            f"sys.path.insert(0, {str(ROOT)!r}); "
            "sys.frozen = True; sys._MEIPASS = sys.argv[1]; "
            "import app_paths, typography, pygame; "
            "pygame.font.init(); "
            "assert app_paths.resource_root() == Path(sys.argv[1]); "
            "assert typography.ROOT == Path(sys.argv[1]) / 'assets' / 'fonts'; "
            "assert app_paths.legacy_source_file('settings.json') is None; "
            "[typography.face(role, 12) for role in typography.FACES]; "
            "print('frozen-fonts-ok')"
        )
        result = subprocess.run(
            [sys.executable, "-c", script, str(bundle)],
            cwd=self.base,
            env=self.isolated_env(),
            capture_output=True,
            text=True,
            timeout=60,
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("frozen-fonts-ok", result.stdout)

    def test_os_config_and_data_directories_honor_overrides_and_xdg(self):
        config = self.base / "custom-config"
        data = self.base / "custom-data"
        with patch.dict(os.environ, {
            app_paths.CONFIG_DIR_ENV: str(config),
            app_paths.DATA_DIR_ENV: str(data),
        }):
            self.assertEqual(app_paths.config_file("settings.json"), config / "settings.json")
            self.assertEqual(app_paths.data_file("highscores.json"), data / "highscores.json")
            self.assertFalse(config.is_relative_to(ROOT))
            self.assertFalse(data.is_relative_to(ROOT))

        if sys.platform.startswith("linux"):
            env = {
                key: value for key, value in os.environ.items()
                if key not in (app_paths.CONFIG_DIR_ENV, app_paths.DATA_DIR_ENV)
            }
            env.update(XDG_CONFIG_HOME=str(self.base / "xdg-config"), XDG_DATA_HOME=str(self.base / "xdg-data"))
            with patch.dict(os.environ, env, clear=True):
                self.assertEqual(app_paths.user_config_dir(), self.base / "xdg-config" / "slide-survivors")
                self.assertEqual(app_paths.user_data_dir(), self.base / "xdg-data" / "slide-survivors")

    def test_settings_migrate_atomically_and_reset_removes_only_owned_files(self):
        legacy = self.base / "legacy-project" / "settings.json"
        legacy.parent.mkdir(parents=True)
        legacy.write_text(json.dumps({
            "language": "en", "first_launch": False, "resolution": [1440, 900],
            "fps_limit": -5, "unknown_option": "ignored",
        }), encoding="utf-8")
        target = self.base / "new" / "nested" / "settings.json"
        other = target.parent / "keep.txt"

        with patch.object(settings_manager, "SETTINGS_FILE", target), \
                patch.object(settings_manager, "LEGACY_SETTINGS_FILES", (legacy,)), \
                patch.object(achievements, "ACHIEVEMENTS_FILE", self.base / "new-data" / "achievements.json"), \
                patch.object(highscores, "HIGHSCORES_FILE", self.base / "new-data" / "highscores.json"):
            cfg = settings_manager.SettingsManager()
            self.assertEqual(cfg.get("language"), "en")
            self.assertEqual(cfg.get("resolution"), (1440, 900))
            self.assertEqual(cfg.get("fps_limit"), 60)
            self.assertFalse(cfg.get("first_launch"))
            self.assertNotIn("unknown_option", cfg.settings)
            self.assertTrue(target.is_file())
            self.assertTrue(legacy.is_file())  # backup preserved after import
            self.assertEqual(list(target.parent.glob("*.tmp")), [])

            cfg.set("particle_density", 0.5)
            self.assertEqual(settings_manager.SettingsManager().get("particle_density"), 0.5)

            # A present corrupt target must not silently revive an older legacy backup.
            good = target.read_text(encoding="utf-8")
            target.write_text('{"language":', encoding="utf-8")
            self.assertEqual(settings_manager.SettingsManager().get("language"), "ru")
            target.write_text(good, encoding="utf-8")
            set_language("en")

            other.write_text("unrelated", encoding="utf-8")
            game = Game(42)
            game.delete_user_data()
            self.assertFalse(game.running)
            self.assertFalse(target.exists())
            self.assertFalse(legacy.exists())
            self.assertTrue(other.exists())

    def test_achievements_and_highscores_migrate_into_nested_data_dir(self):
        ach_legacy = self.base / "old-project" / "achievements.json"
        ach_legacy.parent.mkdir(parents=True)
        ach_legacy.write_text(json.dumps({
            "first_kill": True, "kills_10": False, "corrupt": "true",
        }), encoding="utf-8")
        ach_target = self.base / "data" / "nested" / "achievements.json"

        scores_legacy = self.base / "old-home" / ".slide_survivors" / "highscores.json"
        scores_legacy.parent.mkdir(parents=True)
        scores_legacy.write_text(json.dumps([
            {"time": 30, "level": 2, "kills": 4, "score": 520},
            {"time": "bad", "level": 1, "kills": 0, "score": 1},
            {"broken": True},
        ]), encoding="utf-8")
        scores_target = self.base / "data" / "scores" / "highscores.json"

        with patch.object(achievements, "ACHIEVEMENTS_FILE", ach_target), \
                patch.object(achievements, "LEGACY_ACHIEVEMENTS_FILES", (ach_legacy,)), \
                patch.object(highscores, "HIGHSCORES_FILE", scores_target), \
                patch.object(highscores, "LEGACY_HIGHSCORES_FILES", (scores_legacy,)):
            manager = achievements.AchievementManager()
            self.assertTrue(manager.is_unlocked("first_kill"))
            self.assertFalse(manager.is_unlocked("kills_10"))
            self.assertFalse(manager.is_unlocked("corrupt"))
            self.assertTrue(ach_target.is_file())
            self.assertTrue(ach_legacy.is_file())

            scores = highscores.load_highscores()
            self.assertEqual(len(scores), 1)
            self.assertEqual(scores[0]["score"], 520)
            self.assertTrue(scores_target.is_file())
            self.assertTrue(scores_legacy.is_file())
            self.assertEqual(highscores.add_highscore(90, 3, 10), 0)
            self.assertEqual(len(highscores.load_highscores()), 2)
            self.assertEqual(list(scores_target.parent.glob("*.tmp")), [])

    def test_redirected_test_targets_never_touch_real_legacy_files(self):
        sentinel = self.base / "real-legacy.json"
        sentinel.write_text("[]", encoding="utf-8")
        default_primary = self.base / "default" / "highscores.json"
        redirected = self.base / "test-only" / "highscores.json"
        candidates = app_paths.legacy_candidates(
            redirected, default_primary, (sentinel,), (sentinel,)
        )
        self.assertEqual(candidates, ())
        self.assertEqual(
            app_paths.legacy_candidates(default_primary, default_primary, (sentinel,), (sentinel,)),
            (sentinel,),
        )

    def test_cli_version_and_smoke_test_from_unrelated_cwd(self):
        run_cwd = self.base / "empty-cwd"
        run_cwd.mkdir()
        version = subprocess.run(
            [sys.executable, str(ROOT / "main.py"), "--version"],
            cwd=run_cwd,
            env=self.isolated_env(),
            capture_output=True,
            text=True,
            timeout=60,
        )
        self.assertEqual(version.returncode, 0, version.stderr)
        self.assertEqual(version.stdout.strip(), f"{APP_NAME} {__version__}")

        # Simulate a Windows GUI-subsystem process where Python starts with no stdio streams.
        no_stdio = subprocess.run(
            [
                sys.executable, "-c",
                "import runpy, sys, traceback; from pathlib import Path; path = sys.argv[1]; "
                "sys.path.insert(0, str(Path(path).resolve().parent)); "
                "sys.stdout = None; sys.stderr = None; sys.argv = ['SlideSurvivors', '--version'];\n"
                "try:\n    runpy.run_path(path, run_name='__main__')\n"
                "except SystemExit as exc:\n    raise SystemExit(exc.code or 0)\n"
                "except BaseException:\n"
                "    sys.__stderr__.write(traceback.format_exc()); raise SystemExit(1)\n",
                str(ROOT / "main.py"),
            ],
            cwd=run_cwd,
            env=self.isolated_env(),
            capture_output=True,
            text=True,
            timeout=60,
        )
        self.assertEqual(no_stdio.returncode, 0, no_stdio.stderr)

        report_path = self.base / "report.json"
        smoke = subprocess.run(
            [sys.executable, str(ROOT / "main.py"), "--smoke-test"],
            cwd=run_cwd,
            env=self.isolated_env({"SLIDE_SURVIVORS_SMOKE_REPORT": str(report_path)}),
            capture_output=True,
            text=True,
            timeout=90,
        )
        self.assertEqual(smoke.returncode, 0, smoke.stdout + smoke.stderr)
        report = json.loads(report_path.read_text(encoding="utf-8"))
        self.assertTrue(report["ok"])
        self.assertFalse(report["frozen"])
        self.assertTrue(report["cwd_unchanged"])
        self.assertEqual(set(report["fonts"]), set(FACES))
        self.assertIn("playing", report["rendered_states"])
        self.assertEqual(list(run_cwd.iterdir()), [])
        for name in ("settings.json", "achievements.json", "highscores.json"):
            self.assertFalse((ROOT / name).exists())

    @unittest.skipUnless((ROOT / ".git").exists() and shutil.which("git"), "requires a git checkout")
    def test_clean_export_runs_without_ignored_or_local_only_files(self):
        listed = subprocess.run(
            ["git", "ls-files", "-z", "--cached", "--others", "--exclude-standard"],
            cwd=ROOT,
            check=True,
            capture_output=True,
        ).stdout.decode("utf-8").split("\0")
        export = self.base / "clean-export"
        for name in filter(None, listed):
            source = ROOT / name
            if source.is_file():
                target = export / name
                target.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(source, target)

        audit = subprocess.run(
            [sys.executable, str(export / "tools" / "audit_project.py")],
            cwd=self.base,
            env=self.isolated_env(),
            capture_output=True,
            text=True,
            timeout=60,
        )
        self.assertEqual(audit.returncode, 0, audit.stdout + audit.stderr)

        run_cwd = self.base / "outside-export"
        run_cwd.mkdir()
        smoke = subprocess.run(
            [sys.executable, str(export / "main.py"), "--smoke-test"],
            cwd=run_cwd,
            env=self.isolated_env(),
            capture_output=True,
            text=True,
            timeout=90,
        )
        self.assertEqual(smoke.returncode, 0, smoke.stdout + smoke.stderr)
        self.assertEqual(list(run_cwd.iterdir()), [])

    def test_tag_validation_and_release_checksum_aggregation(self):
        sys.path.insert(0, str(ROOT / "packaging"))
        self.addCleanup(sys.path.remove, str(ROOT / "packaging"))
        import release_metadata

        self.assertEqual(release_metadata.validate_tag(f"v{__version__}"), (__version__, False))
        for bad in (__version__, "v01.0.0", "v999.0.0", "release-1.0.0"):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                release_metadata.validate_tag(bad)
        with patch.object(release_metadata, "__version__", "2.0.0-rc.1"):
            self.assertEqual(release_metadata.validate_tag("v2.0.0-rc.1"), ("2.0.0-rc.1", True))
        with patch.object(release_metadata, "__version__", "1.2.3"):
            artifacts = self.base / "artifacts"
            artifacts.mkdir()
            for target in ("windows-x86_64.zip", "linux-x86_64.tar.gz", "macos-arm64.zip"):
                archive = artifacts / f"SlideSurvivors-1.2.3-{target}"
                archive.write_bytes(f"payload-{target}".encode("ascii"))
                digest = hashlib.sha256(archive.read_bytes()).hexdigest()
                archive.with_name(archive.name + ".sha256").write_text(
                    f"{digest}  {archive.name}\n", encoding="ascii"
                )
            checked = release_metadata.prepare_checksums(artifacts)
            self.assertEqual(len(checked), 3)
            lines = (artifacts / "SHA256SUMS.txt").read_text(encoding="ascii").splitlines()
            self.assertEqual(len(lines), 3)

            damaged = artifacts / "SlideSurvivors-1.2.3-linux-x86_64.tar.gz"
            damaged.write_bytes(b"changed-after-build")
            with self.assertRaises(ValueError):
                release_metadata.prepare_checksums(artifacts)

    def test_ci_and_release_workflows_are_wired(self):
        ci = ROOT / ".github" / "workflows" / "ci.yml"
        reusable = ROOT / ".github" / "workflows" / "reusable-verify.yml"
        release = ROOT / ".github" / "workflows" / "release.yml"
        for path in (ci, reusable, release):
            self.assertTrue(path.is_file(), f"Missing workflow: {path.name}")
        reusable_text = reusable.read_text(encoding="utf-8")
        for runner in ("ubuntu-latest", "windows-latest", "macos-latest"):
            self.assertIn(runner, reusable_text)
        self.assertIn("packaging/build.py", reusable_text)
        release_text = release.read_text(encoding="utf-8")
        self.assertIn("'v*.*.*'", release_text)
        self.assertIn("contents: write", release_text)
        self.assertIn("release_metadata.py", release_text)
        self.assertIn("gh release", release_text)


if __name__ == "__main__":
    unittest.main()
