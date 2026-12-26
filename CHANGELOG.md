# Changelog

All notable changes to Slide Survivors are documented here. The project uses
[Semantic Versioning](https://semver.org/) for git tags and desktop bundles.

## [Unreleased]

### Added

- Maximum combo is now recorded with every high score and shown in the statistics
  menu: a new "Max combo" column (the best combo is highlighted), summary cards for
  the best time, best level, best combo and total kills, podium row highlighting and
  a friendlier empty state. Each combo point adds 2 to the run score. Scores saved
  before this change show "—" for combo instead of a made-up zero.

## [1.0.0] - 2026-12-07

### Added

- First tagged release with automated GitHub Actions builds for **Windows (x86_64)**,
  **Linux (x86_64)** and **macOS** triggered by pushing a `v*` SemVer tag.
- Cross-platform PyInstaller recipe and `packaging/build.py`, including a desktop icon,
  Windows executable version metadata and a macOS `.app` bundle.
- Post-build smoke tests that run both the raw frozen executable and the extracted release
  archive from an unrelated working directory, verify every bundled font role and confirm
  that no files are written beside the executable or into the project root.
- `tools/audit_project.py` to verify declared/pinned dependencies, reject hardcoded machine
  paths and check fonts, OFL licenses, screenshots and README links.
- `--version` and isolated headless `--smoke-test` CLI options.
- `SLIDE_SURVIVORS_CONFIG_DIR` and `SLIDE_SURVIVORS_DATA_DIR` environment overrides.

### Changed

- Settings now live in the per-user **OS configuration directory**; achievements and local
  high scores live in the per-user **OS data directory** via `platformdirs`.
- JSON saves create parent directories as needed and are written atomically.
- Existing project-root `settings.json` / `achievements.json` and
  `~/.slide_survivors/highscores.json` are imported once when the new file is absent. Old
  files remain as backups and are also covered by the confirmed in-game data reset.
- Resource lookup uses `sys._MEIPASS` in frozen builds and the module directory from source,
  independent of the process working directory.
- Website download button now points to the latest GitHub Release while keeping source-run
  instructions available.

### Included game features

- Four playable heroes with distinct passives and ultimates, sliding/perfect dodges, punch
  combos, bosses and arena hazards.
- Ten seeded biomes with native residents, decorations and a monochrome game-time radar.
- In-game bestiary, achievements, local high scores, six settings tabs with key rebinding,
  Russian/English translations and an optional developer trainer.
- Offline bundled typefaces (Golos Text, Russo One, Exo 2, JetBrains Mono, Rubik Mono One,
  Noto Emoji and Noto Sans Symbols 2) with their SIL OFL licenses; procedural in-game art.
