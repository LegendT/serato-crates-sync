# Changelog

All notable changes to this project will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

### Added

- `maintain.sh FOLDER`: finds the broken entries of the library, looks
  for the moved files in a music folder, shows the repairs, asks once,
  applies them, then syncs the folder. It repairs first, so a moved file
  is not imported as a second entry. It stops before its question if the
  repair or the sync would be refused, and warns about ambiguous rows.
  Orphans are kept unless `--delete-orphans`; `--exclude FOLDER` keeps
  the repairs out of a folder such as `_Superseded`; `--library-dir` runs
  it on a copy.

### Changed

- The docs and the commands' own text no longer call a changed path, or a
  membership moved into a crate the DJ made, unmeasured. On Serato 5.0.0,
  on one library on 27 November 2026, a test of three repairs and then a
  run of 5,965 changed paths and 43,750 merges were all taken up by
  Serato. Still measured on that one library only.

## [0.5.0] — 2026-11-27

`fix-paths --apply` can repair a Serato 5.0.0 library for the first time: it
now writes the repairs to `root.sqlite`. Used the same day on one library for
223 merges, each run followed by a Serato launch and checked in both databases.

### Changed

- **`fix-paths --apply` writes `root.sqlite`.** It was refused on every
  Serato 4.x and later library, because it wrote `master.sqlite`. It
  now writes the store Serato reads changes from, under the rules of
  `sync`: a yes before the write (`--yes` to skip it), Serato quit, the
  three backups, one transaction, the integrity checks before the
  commit. It has its own list of checked schema versions: 203 (Serato
  5.0.0) only, so a Serato 4.x library is refused. A merge moves
  each crate membership of the broken entry to the kept copy, in the
  same place in the crate. What it writes was checked on a database
  with the real schema of Serato 5.0. On Serato 5.0.0 an entry it
  deletes is gone from Serato's list after one launch (measured with 223
  merges in three runs). How Serato takes a changed path, and a membership moved into
  a crate the user made, is not yet measured: read the caution in
  docs/usage.md.
- `fix-paths` finds an entry by its path, in either Unicode form and
  ASCII case. A row with no entry in `root.sqlite` is reported as
  "skipped (not in root.sqlite)"; the old "skipped (CSV stale)" is gone.
- `fix-paths` makes a read-only pass first. A run with nothing to
  change makes no backup.
- `fix-paths` skips a row whose new path belongs to an entry outside the
  Serato Library space, where it would have failed the whole run.
- New opt-in test, `tests/test_real_schema.py`: `fix-paths` on an empty
  database built from the schema of a real `root.sqlite`.
- `fix-paths --library-path` still names a `master.sqlite`; the repairs
  go to the `root.sqlite` beside it. `fix-paths --keep-backups` is new.

### Removed

- The `fix-paths` writer of `master.sqlite`, with
  `backup_serato_library` and `get_asset_referencing_columns`.
  `run_fix_paths` no longer takes a library path: it works on the
  folder `serato_db` is pointed at. On
  Serato's real tables its merge lost the crate memberships it was
  meant to move.

## [0.4.0] — 2026-11-27

The version number is now set in one place, `src/serato_crates_sync/__init__.py`.

### Added

- `sync --library-dir FOLDER` (Serato 4.x and later): run on a copy of the
  library folder.
- `sync --keep-backups N|all`: after a write that succeeded, the tool keeps
  its own backups of the newest N runs (default 3) and removes its older
  ones, by file name alone. A dry run lists what would go.

- **`verify-paths --from-moves FILE`.** Builds the repair rows from the
  record of moves that the moving tool kept, with no search. The record
  is JSON with `src` and `dst` paths. It follows renames, and it cannot
  pick the wrong one of several same-named copies. It counts and skips
  each move that cannot become a repair.
- **`verify-paths --exclude FOLDER`** (repeatable). Leaves folders of
  that name out of the search. With `--from-moves`, it skips a move into
  such a folder. Then nothing is relinked to a set-aside copy.
- **Serato DJ Pro 4.x crate engine.** `sync` now detects a 4.x SQLite
  library (`root.sqlite`) and writes it directly instead of legacy
  `.crate` files (which 4.x ignores). It creates one crate per folder
  (nested via `parent_id`) and imports tracks not yet in the library as
  `asset`/`space_asset` rows; Serato aggregates the change into
  `master.sqlite` and analyses new tracks on next launch. New module
  `serato_db.py`.
  - Dry-run by default with a count-only preview; `--apply` to write.
  - Refuses to write while Serato is open; backs up `root.sqlite`,
    `master.sqlite` and the manifest; single `BEGIN IMMEDIATE`
    transaction with `foreign_key_check`, `quick_check` and WAL checkpoint.
  - Additive and idempotent via a manifest of tool-created crates; never
    modifies user-made crates.
  - `--top-level` (folders at top level instead of one wrapper crate),
    `--yes` (skip the large-change confirmation), `--prune` (remove
    tool-created crates whose source folder is gone), and `--clean`
    (remove all tool-created crates for the music root). On 4.x,
    `--prune`/`--clean` replace the 3.x `.crate` cleanup.
- `docs/serato4-crate-engine-plan.md` documenting the design and the
  reverse-engineered 4.x library format; `docs/internals.md` gains a
  "Serato 4.x crate engine" section.
- README section ("Why folder-based crates?") explaining when a
  focused folder-to-crate tool is a better fit than a full library
  manager such as Lexicon, and when it is not.

### Changed

- `sync --apply` refuses a library whose schema version it has not been
  checked on (checked: 202 and 203), and a music root under `/Volumes`.
  A dry run still works.
- A refusal for want of a terminal exits 1, not 0.
- `sync` backups are snapshots made with SQLite's Backup API.
- The manifest records each crate's name and parent. A crate that no
  longer matches its record is left alone. Older manifests are still read.
- `--prune` and `--clean` cannot be given together, and no longer empty
  Serato's own tracking tables in `master.sqlite`.
- A flag for the other Serato route is named in a warning.
- Tracks already in the library are matched in either Unicode form and
  ASCII case.
- `verify-paths`: a best match of another size than Serato holds is
  `ambiguous`.
- `fix-paths`: a backup that fails its check is deleted.
- `guide --max-depth N` shows N levels, and its total counts every folder
  that holds audio. `diagnose` lists locations by id only.
- Removed: the unused `typing_extensions` dependency,
  `get_serato_cache_folder`, `scan_folder_for_tracks`,
  `CratePlan.full_name`, and the invented Linux library path.
- **`sync --prune` and `sync --clean` refuse `--apply` on Serato 5.0.**
  Its `master.sqlite` uses a collation only Serato has, so the tool
  cannot check that file after a write. Such a run used to remove the
  crates from `root.sqlite`, rewrite the manifest, then fail on
  `master.sqlite`. It now stops before it writes anything.
- `sync --prune` keeps a crate whose folder is still on disk. It used to
  remove one made with `--include-empty`, and one whose files did not
  match the `--extensions` of the prune run.
- `sync --prune` and `sync --clean` keep a tool-created crate that holds
  a crate you made. Removing it removed yours with it.
- Each `sync --apply`, `--prune` and `--clean` on Serato 4.x and later
  also backs up the manifest. A restore is now three files.
- A `fix-paths` dry run writes its rows to `fix-paths-dry-run.csv`. It
  used to write `fix-paths-applied.csv`, over the record of an earlier
  `--apply`.
- `fix-paths --repair-only` keeps orphan rows. It used to delete them.
- `fix-paths` leaves rows behind any foreign key to the engine. It used
  to delete the play history (`history_entry`) of an orphan track, which
  Serato keeps.
- `verify-paths` does not check streaming entries or entries on another
  drive: they are counted as "Not checked". They used to be reported as
  broken, and most as orphans.
- `verify-paths` matches a file name in either Unicode form.
- `sync --apply` on Serato 3.x exits 1 when a crate could not be
  written. It used to exit 0 with nothing written.
- The `dev` extra installs `ruff`.
- If a `root.sqlite` is beside the library file (Serato 4.x and later),
  `fix-paths --apply` refuses to run and writes nothing. A dry run still
  works.
- `verify-paths` takes exactly one of `--music-root` and `--from-moves`.
- `--exclude` matches folder names in any case, and refuses a path.
- `verify-paths` prints the Serato 4.x caution under the repair file in
  both modes.
- Docs: a caution at the top of `fix-paths` in usage.md. The README, the
  CLI epilog and internals.md point to it. `fix-paths` writes
  `master.sqlite` only, which on Serato 4.x and later is an aggregate of
  `root.sqlite`.
- Serato 3.x behaviour is unchanged: when no `root.sqlite` is present,
  `sync` still writes `Subcrates/*.crate` exactly as before. The
  `--overwrite`/`--path-mode`/`--subcrate-delimiter` options are 3.x-only
  and warn when passed on 4.x.
- `sync.sh` wrapper now defaults to `~/Music/_DJ MUSIC` (was
  `~/Music/DJ`). Override per-run with `MUSIC_ROOT`, or edit the
  wrapper to change it permanently.

### Fixed

- A `--library-path` with `#` or `?` in it made every read-only command
  open another file, for writing.
- An error before the `sync` transaction opened was hidden by a failed
  `ROLLBACK`, and a failed removal did not say why.
- `guide` said that Serato 4.0.x cannot have crates made from outside.
- The `sync` smoke test read the Serato library of the machine it ran
  on. Tests were added for the safety rules that had none.
- Docs: the README, usage.md, internals.md, troubleshooting.md,
  SECURITY.md and CONTRIBUTING.md say which Serato version each
  statement is for, and internals.md has a table of what each statement
  about Serato rests on. A known fault is recorded: on Serato's real
  tables a `fix-paths` merge loses the crate memberships it is meant to
  move.

## [0.3.0] — 2026-05-07

### Added

- `SECURITY.md` with vulnerability disclosure path and the safety
  invariants `fix-paths --apply` is committed to upholding.
- README restructured for first-time visitors: the landing page is
  now ~100 lines (down from ~500), with detail relocated into a
  `docs/` folder. Nothing removed.
  - `docs/usage.md` — every subcommand and flag, audit-log columns,
    verification checklist, paths-with-spaces guidance.
  - `docs/troubleshooting.md` — common problems and rollback
    procedures for both `sync` and `fix-paths`.
  - `docs/internals.md` — concepts, design decisions, the Serato
    crate format, and the `master.sqlite` vs `Subcrates/` layout.
- Audit log now includes an `applied_at` UTC timestamp column. Existing
  audit logs from v0.2.0 are still readable; the new column is appended.
- `fix-paths --apply` prints a "Preflight" summary line per safety
  check (backup created, foreign-key enforcement engaged, write lock
  acquired) before processing starts.
- `fix-paths --apply` prints a rollback note explaining that
  `master.sqlite-wal` and `master.sqlite-shm` must also be removed
  when restoring the backup file.
- `verify-paths` reports per-phase elapsed time (filesystem walk,
  asset iteration).
- `diagnose` "By location" table now joins against the `location` row
  to show the path alongside the bare `location_id`.
- `verify-paths --csv-out` accepts either a directory (writes
  `path-fixes.csv` inside) or a `.csv` file path (writes straight to it).
- New `tests/test_public_api.py` guards each module's `__all__`.
- `tests/_schemas.py` consolidates the schema fixtures shared by the
  fix-paths and smoke tests.
- CI: `ruff check` lint job (separate from the pytest matrix); pytest
  now also reports coverage.

### Changed

- README, `SECURITY.md`, `usage.md`, `troubleshooting.md`, and
  `internals.md` corrected to reflect what `--clean` actually does
  — it backs up `Subcrates/` and rewrites `.crate` files; it does
  **not** clear Serato caches or touch `master.sqlite`.
- `SECURITY.md` is now the canonical safety-invariant list (added
  the missing WAL-checkpoint invariant); `CONTRIBUTING.md` links to
  it instead of restating.
- `CONTRIBUTING.md` owns the running-tests command set;
  `internals.md` links to it.
- README and `SECURITY.md` qualify the Serato-running guard as
  macOS-only (`pgrep`); Windows / Linux are marked untested.
- `pyproject.toml` classifiers no longer advertise Windows / Linux
  support — only macOS is supported. The previous metadata
  contradicted the docs.
- `is_serato_running` matches Serato DJ Pro / DJ Lite / DJ / Studio
  (was DJ Pro only). Other Serato variants would previously slip past
  the `--apply` guard.
- `build_filesystem_index` captures file sizes during the walk via
  `os.scandir` so `find_candidates` no longer stat-storms when many
  candidates share a filename.
- `fix-paths` backup connections set a 10-second timeout, so a Serato
  that slipped past `pgrep` produces a clear error instead of hanging
  on the lock.
- Dependency pins are bounded: `serato-crate>=0.0.1,<1.0`,
  `typing_extensions>=4.0.0,<5`.
- Test fixtures consolidated: `IDEALISED_SCHEMA`, `INFORMAL_SCHEMA`,
  and `REAL_SHAPE_LIBRARY_SQL` now live in `tests/_schemas.py`.

### Fixed

- `diagnose --csv-out` help string referenced `duplicate-paths.csv`;
  the file actually written is `duplicate-tracks.csv` (matches what
  was already documented in `usage.md`).
- `troubleshooting.md` "tool can't find serato-crate" now suggests
  `pip install -e .` (the project's editable install pulls in
  `serato-crate` as a declared dependency); the previous
  `pip install serato-crate` advice bypassed the project's own pin.
- `CONTRIBUTING.md` correctly points readers to `tests/_schemas.py`
  for `IDEALISED_SCHEMA` / `INFORMAL_SCHEMA` (the consolidation in
  this release moved them).
- CHANGELOG: the cli-refactor breaking note now sits under `[0.2.0]`
  where it belongs, not in `[Unreleased]`.
- The fix-paths `--apply` smoke test no longer fails on developer
  machines that have Serato running — `is_serato_running` is
  monkeypatched in that test.

### Removed

- Dead/legacy code from `sync.py`: `clear_serato_database`,
  `clear_serato_library_database`, `clear_serato_cache`,
  `write_crates_to_sqlite`, `clear_crates_from_sqlite`. None were
  reachable via the CLI; they were leftovers from Serato 4.0.x
  experiments superseded by `fix-paths`. Removed from each module's
  `__all__` and from importable surface.

## [0.2.0] — 2026-05-06

### Added

- `diagnose` subcommand: read-only health snapshot of `master.sqlite`
  reporting missing / corrupt asset counts, per-location breakdown,
  and duplicate-track groups (same artist + name + length). Optional
  CSV export.
- `verify-paths` subcommand: walks every asset row, checks the stored
  path resolves on disk, locates candidate replacement files by
  filename (narrowed by `file_size` when available) and ranks them by
  folder-ancestry similarity. Emits `path-fixes.csv` classified
  `auto` / `ambiguous` / `orphan`. Read-only.
- `fix-paths` subcommand: applies repairs from a `path-fixes.csv`
  inside a single SQLite transaction. Pure UPDATE when the proposed
  path is unclaimed, merge-with-membership-re-parent when it's
  already taken by a healthy row, DELETE for orphans (`--keep-orphans`
  to opt out). Backs up `master.sqlite` via the SQLite Backup API.
  Refuses to run with `--apply` if Serato DJ Pro is detected, if
  `PRAGMA foreign_keys` does not engage, or if another writer holds
  the database lock. Audit log is written to a `.inprogress` tmp file
  and atomic-renamed to its final path only after a successful commit.
- `--version` flag.
- GitHub Actions CI running `pytest` on push and PR across Python
  3.10–3.13 on Ubuntu and macOS.
- `LICENSE` (MIT) and `CONTRIBUTING.md`.
- README sections covering library health concepts and the new
  subcommands.

### Changed

- **Breaking (internal):** `cli.py` split into per-feature modules
  (`sync`, `diagnose`, `verify_paths`, `fix_paths`, plus shared
  `library`). The CLI module now contains only argparse setup and
  dispatch. Imports from `serato_crates_sync.cli` for feature
  functions are no longer supported — import from the relevant feature
  module instead. The CLI surface (subcommands and flags) is unchanged.

### Fixed

- `fix-paths` cleanup of dangling rows in tables with informal
  `asset_id` columns (no foreign key) — `container_asset` and the
  `anonymous_table_*` sort caches in real Serato schemas. Without
  this, deleting an asset row left dangling references that crashed
  Serato's library scan with `Sqlite Error (787): FOREIGN KEY
  constraint failed`.
- Backup integrity check (`PRAGMA integrity_check`) before any
  `--apply` writes proceed.
- WAL checkpoint after `fix-paths` commit so a downstream copy of
  `master.sqlite` (without `-wal`/`-shm`) reflects the fix.
- ETA in `fix-paths` progress reporting.
- Top broken-path-prefix summary in `verify-paths` reporting.

## [0.1.0] — 2026-04-19

- `sync` subcommand: generate Serato DJ Pro crates from a folder
  hierarchy. Dry-run by default, automatic `Subcrates.BACKUP.<timestamp>`
  before writes, `%%`-delimited subcrate naming.
- `guide` subcommand: print step-by-step instructions for manually
  creating crates in Serato.

[Unreleased]: https://github.com/LegendT/serato-crates-sync/compare/v0.5.0...HEAD
[0.5.0]: https://github.com/LegendT/serato-crates-sync/releases/tag/v0.5.0
[0.4.0]: https://github.com/LegendT/serato-crates-sync/releases/tag/v0.4.0
[0.3.0]: https://github.com/LegendT/serato-crates-sync/releases/tag/v0.3.0
[0.2.0]: https://github.com/LegendT/serato-crates-sync/releases/tag/v0.2.0
[0.1.0]: https://github.com/LegendT/serato-crates-sync/releases/tag/v0.1.0
