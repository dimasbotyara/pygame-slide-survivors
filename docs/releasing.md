# Building and releasing Slide Survivors

Releases are produced by GitHub Actions from **git tags**, never from files on a maintainer's
machine. Pull requests run the same audit, test suite and three-OS packaging jobs before merge
without publishing a GitHub Release.

## Release-readiness guarantees

| Check | Where it is enforced |
| --- | --- |
| Runtime dependencies are pinned and complete | `requirements.txt` (`pygame`, `platformdirs`) + `tools/audit_project.py` AST import check |
| Build dependencies are pinned and separate | `requirements-build.txt` (`-r requirements.txt`, `pyinstaller`, `Pillow`) |
| Website dependencies are locked | `website/package.json` + `website/package-lock.json`, built by `pages.yml` |
| No hardcoded home-directory or drive-letter machine paths | `tools/audit_project.py` text + Python string-literal scan |
| No untracked/local-only file dependency | `tests/test_release_readiness.py` copies only `git ls-files --cached --others --exclude-standard` into a clean directory and runs the audit and smoke test there |
| Fonts and licenses ship in every bundle | `packaging/slide_survivors.spec` includes `assets/`; frozen smoke tests load all 7 font roles; archives also carry `LICENSE` and `licenses/fonts/**/OFL.txt` |
| Resources work from any working directory | `app_paths.resource_root()` uses `sys._MEIPASS` when frozen and `Path(__file__).resolve().parent` from source |
| User files never go to the project/exe directory | `app_paths.py` + `platformdirs`; settings use the OS config dir, saves use the OS data dir; JSON writes are atomic |

All in-game sprites, portraits, biome props, particles and the window icon are drawn
procedurally with Pygame; there are no external sound or texture files to forget. The external
runtime resources are the seven font families under `assets/fonts/`, all included in the build.

## User file locations

Directory name is `slide-survivors` on every OS:

| OS | Configuration (`settings.json`) | Save data (`achievements.json`, `highscores.json`) |
| --- | --- | --- |
| Windows | `%APPDATA%\slide-survivors\` (Roaming) | `%LOCALAPPDATA%\slide-survivors\` (Local) |
| Linux / XDG | `${XDG_CONFIG_HOME:-~/.config}/slide-survivors/` | `${XDG_DATA_HOME:-~/.local/share}/slide-survivors/` |
| macOS | `~/Library/Application Support/slide-survivors/` | `~/Library/Application Support/slide-survivors/` |

Optional environment overrides for portable setups, CI or support diagnostics:

- `SLIDE_SURVIVORS_CONFIG_DIR`
- `SLIDE_SURVIVORS_DATA_DIR`

When a new file does not exist yet, the game imports the old project-root `settings.json` or
`achievements.json`, or `~/.slide_survivors/highscores.json`, writes the validated data to the
new OS location and leaves the old file as a backup. Confirming **Delete data / Удалить данные**
in Settings removes only files owned by the game (active files plus applicable legacy backups),
never an entire directory. A present but corrupt active file is not silently replaced by stale
legacy data.

## Local verification

Requires **Python 3.10+** (CI tests 3.10, 3.11 and 3.12 on Linux and 3.12 on Windows/macOS).

```bash
python -m pip install -r requirements.txt
python tools/audit_project.py
SDL_VIDEODRIVER=dummy SDL_AUDIODRIVER=dummy python -m unittest discover -s tests
python main.py --version
python main.py --smoke-test
```

`--smoke-test` uses a temporary directory for all save round-trips, so it does not modify real
player settings, achievements or high scores. Set `SLIDE_SURVIVORS_SMOKE_REPORT=report.json` to
receive a machine-readable report.

### Build a desktop archive locally

```bash
python -m pip install -r requirements-build.txt
python packaging/build.py
```

Output is written to `dist/release/`:

- Windows: `SlideSurvivors-<version>-windows-x86_64.zip` (single-file `SlideSurvivors.exe`)
- Linux: `SlideSurvivors-<version>-linux-x86_64.tar.gz` (single-file `SlideSurvivors`)
- macOS: `SlideSurvivors-<version>-macos-<arch>.zip` (`SlideSurvivors.app`, ad-hoc signed)
- plus `<archive>.sha256`

Each build runs `--version` and `--smoke-test` on the raw frozen app and again after extracting
the archive, from an empty external working directory with isolated config/data paths. Archives
also include both READMEs, `LICENSE`, `THIRD_PARTY_NOTICES.txt` and third-party/font licenses.

On Debian/Ubuntu, PyInstaller needs the shared Python library (for system Python install
`libpython3.x` / `python3.x-dev`). GitHub's `actions/setup-python` already provides it.

To regenerate `packaging/icon.png` from `game_icon.make_icon`:

```bash
python tools/generate_icon.py
```

## Publish a release with a git tag

1. Bump `__version__` in [`app_version.py`](../app_version.py) using SemVer (`X.Y.Z`, or
   `X.Y.Z-rc.1` / `-beta.N` / `-alpha.N` for a prerelease) and add a section to
   [`CHANGELOG.md`](../CHANGELOG.md).
2. Open a PR to `main` and wait for **CI** to pass (tests + Windows/Linux/macOS package smoke
   tests), then merge the PR.
3. Tag the resulting commit on `main` and push **the tag**:

   ```bash
   git checkout main
   git pull --ff-only origin main
   git tag -a v1.0.1 -m "Slide Survivors v1.0.1"
   git push origin v1.0.1
   ```

4. The **Release** workflow (`.github/workflows/release.yml`) automatically:
   - validates SemVer, checks `tag == "v" + app_version.__version__`, and verifies the tagged
     commit is reachable from `origin/main`;
   - runs the audit and full test matrix;
   - builds and smoke-tests Windows, Linux and macOS archives in parallel;
   - verifies every per-build `.sha256` and creates a combined `SHA256SUMS.txt`;
   - creates the GitHub Release with generated notes and uploads all archives plus
     `SHA256SUMS.txt` (marking `-rc.N`/`-beta.N`/`-alpha.N` tags as prereleases).

If a workflow is retried after the release object was already created, the publish step resumes
by uploading/replacing the verified assets with `gh release upload --clobber`.

### Signing note

The CI builds are not Authenticode or Apple-notarized. Windows SmartScreen or macOS Gatekeeper
may show an unidentified-developer warning; users can inspect the source, workflow run and
SHA-256 checksums on the release page.
