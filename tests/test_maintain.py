"""maintain.sh: repair the moved entries of a folder, then sync it.

Each test runs the real script with /bin/bash, which is bash 3.2 on macOS, against a library
built in tmp_path. Three things keep it away from the machine's own Serato library: HOME
points into tmp_path, the script is given --library-dir, and a stand-in `pgrep` on PATH
answers for Serato. The folders have spaces in their names, as ~/Music/_DJ MUSIC does.
"""

import csv
import re
import sqlite3
import subprocess
import sys
from pathlib import Path

import pytest

from ._schemas import REAL_SHAPE_LIBRARY_SQL
from .test_serato_db import make_root_library

REPO = Path(__file__).resolve().parent.parent
SCRIPT = REPO / "maintain.sh"
BASH = "/bin/bash"
REAL_CLI = f'exec "{sys.executable}" -m serato_crates_sync.cli "$@"'


def _executable(path: Path, text: str) -> None:
    path.write_text(text)
    path.chmod(0o755)


@pytest.fixture
def setup(tmp_path):
    """A music folder where one file moved and one is gone, and a library that still
    holds all three at their old paths, in both master.sqlite and root.sqlite."""
    music = (tmp_path / "music folder" / "DJ").resolve()
    (music / "House").mkdir(parents=True)
    (music / "Techno").mkdir()
    (music / "House" / "kept.mp3").write_bytes(b"k")
    (music / "Techno" / "moved.mp3").write_bytes(b"m")           # was in House
    paths = {1: music / "House" / "kept.mp3", 2: music / "House" / "moved.mp3", 3: music / "House" / "gone.mp3"}

    lib = tmp_path / "Serato library copy"
    lib.mkdir()
    master = sqlite3.connect(lib / "master.sqlite")
    master.executescript(REAL_SHAPE_LIBRARY_SQL)
    root_db = make_root_library(lib, version=203)
    root = sqlite3.connect(root_db)
    for asset_id, path in paths.items():
        pid = str(path).lstrip("/")
        master.execute("INSERT INTO asset (id, location_id, portable_id, file_name) VALUES (?, 1, ?, ?)",
                       (asset_id, pid, path.name))
        root.execute("INSERT INTO asset (id, revision, portable_id) VALUES (?, 1, ?)", (asset_id, pid))
        root.execute("INSERT INTO space_asset (id, asset_id, space_id) VALUES (?, ?, 2)", (100 + asset_id, asset_id))
    master.commit()
    root.commit()
    master.close()
    root.close()

    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    _executable(bin_dir / "serato-crates", f"#!/bin/sh\n{REAL_CLI}\n")
    _executable(bin_dir / "pgrep", "#!/bin/sh\nexit 1\n")                # Serato is not running
    home = tmp_path / "home folder"
    home.mkdir()
    env = {"HOME": str(home), "PATH": f"{bin_dir}:/usr/bin:/bin",
           "SERATO_CRATES_CLI": str(bin_dir / "serato-crates")}
    return {"music": music, "lib": lib, "root": root_db, "env": env, "home": home, "bin": bin_dir}


def _run(setup, answer, *flags):
    return subprocess.run(
        [BASH, str(SCRIPT), str(setup["music"]), "--library-dir", str(setup["lib"]), *flags],
        input=answer, env=setup["env"], capture_output=True, text=True, timeout=120)


def _q(db, sql, *args):
    conn = sqlite3.connect(db)
    try:
        return conn.execute(sql, args).fetchall()
    finally:
        conn.close()


def _pid(setup, *parts):
    return str(setup["music"].joinpath(*parts)).lstrip("/")


def _crates(setup):
    return sorted(n for (n,) in _q(setup["root"], "SELECT name FROM container WHERE type = 1"))


def test_repairs_then_syncs(setup):
    """The moved entry keeps its id and gets its new path, so the sync finds it and adds no
    second entry. The entry whose file is gone is kept, by default."""
    result = _run(setup, "y\n")
    assert result.returncode == 0, result.stderr
    assert "ambiguous row(s)" not in result.stdout                             # nothing ambiguous here
    assert "Finished." in result.stdout
    assert _q(setup["root"], "SELECT id, portable_id FROM asset ORDER BY id") == [
        (1, _pid(setup, "House", "kept.mp3")),
        (2, _pid(setup, "Techno", "moved.mp3")),                               # the same entry, repointed
        (3, _pid(setup, "House", "gone.mp3")),                                 # orphan kept
    ]
    assert _crates(setup) == ["DJ", "House", "Techno"]
    assert _q(setup["root"], "SELECT sa.asset_id FROM container_asset ca JOIN space_asset sa ON sa.id = ca.space_asset_id "
                             "JOIN container c ON c.id = ca.container_id WHERE c.name = 'Techno'") == [(2,)]
    reports = list((setup["home"] / "serato-maintenance").iterdir())
    assert len(reports) == 1
    assert {"path-fixes.csv", "repair-preview.txt", "sync-check.txt", "fix-paths-dry-run.csv",
            "fix-paths-applied.csv"} <= {f.name for f in reports[0].iterdir()}
    assert f"Each repair, row by row: {reports[0] / 'fix-paths-dry-run.csv'}" in result.stdout


def test_no_writes_nothing(setup):
    before = setup["root"].read_bytes()
    result = _run(setup, "n\n")
    assert result.returncode == 0
    assert "Stopped. Nothing was written." in result.stdout
    assert setup["root"].read_bytes() == before
    assert list(setup["lib"].glob("*.BACKUP.*")) == []


def test_no_answer_is_a_refusal(setup):
    """With nothing to read the answer from, nobody can say yes: a refusal, exit 1, as
    everywhere else in this project. Nothing is written."""
    before = setup["root"].read_bytes()
    result = _run(setup, "")
    assert result.returncode == 1
    assert "no answer could be read" in result.stderr
    assert setup["root"].read_bytes() == before


def test_delete_orphans(setup):
    assert _run(setup, "y\n", "--delete-orphans").returncode == 0
    assert [i for (i,) in _q(setup["root"], "SELECT id FROM asset ORDER BY id")] == [1, 2]


def test_exclude_leaves_a_folder_out_of_the_search(setup):
    """The moved file's only copy is in a set-aside folder. With --exclude it is not used:
    the entry is an orphan, kept, rather than repointed at a copy waiting to be deleted."""
    music = setup["music"]
    (music / "_Superseded").mkdir()
    (music / "Techno" / "moved.mp3").rename(music / "_Superseded" / "moved.mp3")
    result = _run(setup, "n\n", "--exclude", "_Superseded")
    assert result.returncode == 0, result.stderr
    report = next((setup["home"] / "serato-maintenance").iterdir())
    with (report / "fix-paths-dry-run.csv").open(encoding="utf-8") as f:
        actions = {r["old_portable_id"]: r["action"] for r in csv.DictReader(f)}
    assert actions[_pid(setup, "House", "moved.mp3")] == "skipped_keep_orphans"


def test_warns_about_ambiguous_rows(setup):
    """Two files could be the moved one, so fix-paths will skip the row, and the sync would
    import the file again as a new entry. The script says so before its question."""
    music = setup["music"]
    (music / "Disco").mkdir()
    (music / "Techno" / "twin.mp3").write_bytes(b"a")
    (music / "Disco" / "twin.mp3").write_bytes(b"b")
    pid = _pid(setup, "House", "twin.mp3")                                     # gone from House
    master = sqlite3.connect(setup["lib"] / "master.sqlite")
    master.execute("INSERT INTO asset (id, location_id, portable_id, file_name) VALUES (4, 1, ?, 'twin.mp3')", (pid,))
    master.commit()
    master.close()
    root = sqlite3.connect(setup["root"])
    root.execute("INSERT INTO asset (id, revision, portable_id) VALUES (4, 1, ?)", (pid,))
    root.execute("INSERT INTO space_asset (id, asset_id, space_id) VALUES (104, 4, 2)")
    root.commit()
    root.close()
    result = _run(setup, "n\n")
    assert result.returncode == 0
    assert "Warning: 1 ambiguous row(s) will not be repaired" in result.stdout


def test_stops_while_serato_runs(setup):
    _executable(setup["bin"] / "pgrep", "#!/bin/sh\nexit 0\n")                # Serato is running
    before = setup["root"].read_bytes()
    result = _run(setup, "y\n")
    assert result.returncode == 1
    assert "Serato is running" in result.stderr
    assert setup["root"].read_bytes() == before
    assert not (setup["home"] / "serato-maintenance").exists()               # stopped before any step


def test_stops_before_asking_when_the_repair_would_be_refused(setup):
    """fix-paths refuses a schema version it has not been checked on. Its preview says so,
    and the script stops there, before its question: no repair, no sync."""
    conn = sqlite3.connect(setup["root"])
    conn.execute("PRAGMA user_version = 204")
    conn.close()
    before = setup["root"].read_bytes()
    result = _run(setup, "y\n")
    assert result.returncode == 1
    assert "the repair would be refused" in result.stderr
    assert setup["root"].read_bytes() == before
    assert "syncing the folder" not in result.stderr and "Finished." not in result.stdout


def test_stops_before_asking_when_the_sync_would_be_refused(setup):
    """The sync's dry run says it would be refused (as for a folder on another drive). The
    script stops before its question, so no repair is written either. A stand-in command
    answers for the sync's dry run; everything else is the real command."""
    _executable(setup["bin"] / "serato-crates",
                '#!/bin/sh\ncase " $* " in *" sync "*) case " $* " in *" --apply "*) ;; '
                '*) echo "With --apply this is refused: a stand-in reason."; exit 0 ;; esac ;; esac\n'
                f"{REAL_CLI}\n")
    before = setup["root"].read_bytes()
    result = _run(setup, "y\n")
    assert result.returncode == 1
    assert "the sync would be refused" in result.stderr
    assert setup["root"].read_bytes() == before


def test_a_sync_that_fails_after_the_repairs_says_they_were_written(setup):
    """A new track makes the sync a large change, and with no terminal it refuses. The
    repairs are already in root.sqlite by then, and the script says so."""
    (setup["music"] / "House" / "fresh.mp3").write_bytes(b"f")               # not in the library
    result = _run(setup, "y\n")
    assert result.returncode != 0
    assert "stopped while syncing the folder" in result.stderr
    assert "the repairs were already written to root.sqlite" in result.stderr
    assert _q(setup["root"], "SELECT portable_id FROM asset WHERE id = 2") == [(_pid(setup, "Techno", "moved.mp3"),)]
    assert _crates(setup) == []                                              # the sync wrote nothing
    assert "Finished." not in result.stdout


def test_a_repair_that_fails_does_not_claim_it_was_written(setup):
    """fix-paths --apply fails (a stand-in makes it). The script stops there and does not
    say the repairs were written, because they were not."""
    _executable(setup["bin"] / "serato-crates",
                '#!/bin/sh\ncase " $* " in *" fix-paths "*) case " $* " in *" --apply "*) '
                'echo "stand-in failure" >&2; exit 1 ;; esac ;; esac\n'
                f"{REAL_CLI}\n")
    before = setup["root"].read_bytes()
    result = _run(setup, "y\n")
    assert result.returncode != 0
    assert "stopped while applying the repairs" in result.stderr
    assert "the repairs were already written" not in result.stderr
    assert setup["root"].read_bytes() == before


def test_a_missing_command_is_named(setup):
    env = {**setup["env"], "SERATO_CRATES_CLI": str(setup["bin"] / "not-installed")}
    result = subprocess.run([BASH, str(SCRIPT), str(setup["music"])], env=env, capture_output=True, text=True)
    assert result.returncode == 1
    assert "no serato-crates command at" in result.stderr


def test_a_folder_that_does_not_exist(setup, tmp_path):
    result = subprocess.run([BASH, str(SCRIPT), str(tmp_path / "nowhere")], env=setup["env"],
                            capture_output=True, text=True)
    assert result.returncode == 1
    assert "no such folder" in result.stderr


def test_the_serato_match_agrees_with_library_py():
    """The script cannot import the Python check, so it carries a copy of its pattern."""
    library = (REPO / "src" / "serato_crates_sync" / "library.py").read_text()
    pattern = re.search(r'\["pgrep", "-f", r"([^"]+)"\]', library).group(1)
    assert f"pgrep -f '{pattern}'" in SCRIPT.read_text()
