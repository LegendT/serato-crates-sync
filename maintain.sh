#!/usr/bin/env bash
# Repair the Serato entries of a music folder whose files have moved, then sync the folder.
#
#   ./maintain.sh                                     # the default folder, ~/Music/_DJ MUSIC
#   ./maintain.sh "/path/to/folder"                   # another folder
#   ./maintain.sh "/path/to/folder" --delete-orphans  # also delete entries whose file is gone
#   ./maintain.sh "/path/to/folder" --exclude _Superseded  # look for no moved file in folders of that name
#   ./maintain.sh "/path/to/folder" --library-dir "/path/to/a copy of the Serato library folder"
#
# Repair first, then sync. A sync before the repair would import each moved file as a new,
# blank entry; the repair would then move the old entry's crate memberships to it and delete
# the old entry, and its play count and the rest of its history with it. Serato must be quit.
# verify-paths checks every entry in the library, not only this folder's, and looks for the
# moved files under this folder: a repair or an orphan can be an entry from elsewhere.
# The script previews both steps, stops before its question if either would be refused, and
# asks before it writes anything; a large sync asks again. Entries whose file is gone
# (orphans) are kept unless --delete-orphans. Reports go to ~/serato-maintenance/<date and time>/.
# Keep it bash 3.2-clean, the macOS default: CONTRIBUTING.md says how.
set -euo pipefail

HERE="$(cd "$(dirname "$0")" && pwd)"
CLI="${SERATO_CRATES_CLI:-$HERE/.venv/bin/serato-crates}"   # the override is for the tests
ROOT="$HOME/Music/_DJ MUSIC"
ORPHANS=(--keep-orphans)
EXCLUDE=()        # for verify-paths only: the sync has no such option
LIBRARY=()        # verify-paths and fix-paths take the master.sqlite path; sync takes the folder
SYNC_LIBRARY=()
while [ $# -gt 0 ]; do
  case "$1" in
    --delete-orphans) ORPHANS=(); shift ;;
    --exclude)
      [ $# -ge 2 ] || { echo "maintain.sh: --exclude needs a folder name" >&2; exit 2; }
      EXCLUDE+=(--exclude "$2"); shift 2 ;;
    --library-dir)
      [ $# -ge 2 ] && [ -d "$2" ] || { echo "maintain.sh: --library-dir needs a folder" >&2; exit 2; }
      DIR="$(cd "$2" && pwd)"
      LIBRARY=(--library-path "$DIR/master.sqlite"); SYNC_LIBRARY=(--library-dir "$DIR"); shift 2 ;;
    -*) echo "maintain.sh: unknown option $1" >&2; exit 2 ;;
    *) ROOT="$1"; shift ;;
  esac
done
[ -d "$ROOT" ] || { echo "maintain.sh: no such folder: $ROOT" >&2; exit 1; }
ROOT="$(cd "$ROOT" && pwd)"
[ -x "$CLI" ] || { echo "maintain.sh: no serato-crates command at $CLI. Install the project into .venv first (README, Install)." >&2; exit 1; }

# The same match as is_serato_running in library.py; tests/test_maintain.py checks they agree.
if pgrep -f 'Serato( DJ( Pro| Lite)?| Studio)?\.app' >/dev/null 2>&1; then
  echo "maintain.sh: Serato is running. Quit it (Cmd+Q) and run this again. Nothing was done." >&2
  exit 1
fi

OUT="$HOME/serato-maintenance/$(date +%Y-%m-%d_%H%M%S)"
mkdir -p "$OUT"
echo "Music folder: $ROOT"
echo "Reports:      $OUT"
STEP=""
REPAIRED=0
on_error() {
  echo "maintain.sh: stopped while ${STEP}. Nothing after that step ran." >&2
  if [ "$REPAIRED" = 1 ]; then
    echo "maintain.sh: the repairs were already written to root.sqlite. To undo them, quit Serato and restore the three backups fix-paths named above (docs/troubleshooting.md, How to roll back)." >&2
  fi
}
trap on_error ERR

refused() {   # $1: the step, $2: its preview's output
  if grep -q "With --apply this is refused" "$2"; then
    echo "maintain.sh: $1 would be refused (see $2). Nothing was written." >&2
    exit 1
  fi
}

echo "verify-paths checks every entry in the library, and looks for moved files under this folder."
STEP="finding the broken entries (verify-paths)"
"$CLI" verify-paths ${LIBRARY[@]+"${LIBRARY[@]}"} --music-root "$ROOT" ${EXCLUDE[@]+"${EXCLUDE[@]}"} \
  --csv-out "$OUT/path-fixes.csv"

STEP="previewing the repairs (fix-paths)"
"$CLI" fix-paths ${LIBRARY[@]+"${LIBRARY[@]}"} --from-csv "$OUT/path-fixes.csv" ${ORPHANS[@]+"${ORPHANS[@]}"} \
  | tee "$OUT/repair-preview.txt"
refused "the repair" "$OUT/repair-preview.txt"

# Read only for a refusal, and not shown: before the repairs its counts would include each
# moved file as a new track.
STEP="checking that the sync would not be refused (sync, dry run)"
"$CLI" sync ${SYNC_LIBRARY[@]+"${SYNC_LIBRARY[@]}"} --music-root "$ROOT" >"$OUT/sync-check.txt" 2>&1
refused "the sync" "$OUT/sync-check.txt"

# Ambiguous rows are skipped by fix-paths. The sync would then import their files again as new
# entries, which is what repairing first is for, so say so before the question.
AMBIGUOUS=$(tr -d '\r' < "$OUT/fix-paths-dry-run.csv" | grep -c ',skipped_ambiguous,$' || true)
if [ "$AMBIGUOUS" -gt 0 ]; then
  echo "Warning: $AMBIGUOUS ambiguous row(s) will not be repaired: more than one file could be the moved one."
  echo "The sync would then import those files again, as new entries. To avoid that, answer no, check each"
  echo "of those rows in $OUT/path-fixes.csv (its proposed path is only the best guess), run"
  echo "fix-paths --ambiguous-too on that file, then run this script again."
fi

# The script asks, not fix-paths: a "no" at fix-paths' own question exits 0, and the sync
# would then run over entries that were never repaired. With nobody to answer, it is a
# refusal (exit 1), as everywhere else in this project; an explicit no is exit 0.
echo "Each repair, row by row: $OUT/fix-paths-dry-run.csv"
if ! read -r -p "Apply the repairs counted above, then sync \"$ROOT\"? [y/N] " ANSWER; then
  echo "maintain.sh: no answer could be read (is there a terminal?). Nothing was written." >&2
  exit 1
fi
case "$ANSWER" in
  y|Y|yes|Yes|YES) ;;
  *) echo "Stopped. Nothing was written. The reports are in $OUT."; exit 0 ;;
esac

STEP="applying the repairs (fix-paths --apply)"
"$CLI" fix-paths ${LIBRARY[@]+"${LIBRARY[@]}"} --from-csv "$OUT/path-fixes.csv" ${ORPHANS[@]+"${ORPHANS[@]}"} --apply --yes
REPAIRED=1

STEP="syncing the folder (sync --apply)"
"$CLI" sync ${SYNC_LIBRARY[@]+"${SYNC_LIBRARY[@]}"} --music-root "$ROOT" --apply

# Not "done": a sync whose own question was answered no also ends here, with exit 0.
echo "Finished. The steps above say what was written. Start Serato once to take the changes up."
echo "The reports are in $OUT."
