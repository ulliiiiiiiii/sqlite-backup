import sqlite3
import stat
from contextlib import closing
from pathlib import Path

import sqlite_backup


def make_db(path, rows=3, wal=False):
    con = sqlite3.connect(path)
    if wal:
        con.execute("PRAGMA journal_mode=WAL")
    con.execute("CREATE TABLE notes (id INTEGER PRIMARY KEY, text TEXT)")
    con.executemany("INSERT INTO notes (text) VALUES (?)", [(f"note {i}",) for i in range(rows)])
    con.commit()
    return con


def rows(path):
    with closing(sqlite3.connect(path)) as con:
        return con.execute("SELECT id, text FROM notes ORDER BY id").fetchall()


def test_copy_holds_the_data_and_is_private(tmp_path):
    make_db(tmp_path / "app.sqlite3").close()
    copy = sqlite_backup.backup(tmp_path / "app.sqlite3", tmp_path / "backups")
    assert rows(copy) == rows(tmp_path / "app.sqlite3")
    assert stat.S_IMODE(copy.stat().st_mode) == 0o600
    assert stat.S_IMODE((tmp_path / "backups").stat().st_mode) == 0o700


def test_running_app_in_wal_mode(tmp_path):
    con = make_db(tmp_path / "app.sqlite3", wal=True)  # stays open, the rows are still in the WAL file
    con.execute("INSERT INTO notes (text) VALUES ('written while the backup runs')")
    con.commit()
    copy = sqlite_backup.backup(tmp_path / "app.sqlite3", tmp_path / "backups")
    assert len(rows(copy)) == 4
    con.close()


def test_keeps_the_newest_copies_of_each_database_only(tmp_path):
    for name in ("a.sqlite3", "b.sqlite3"):
        make_db(tmp_path / name).close()
    out = tmp_path / "backups"
    out.mkdir()
    (out / "notes.txt").write_text("not a backup")
    made = [sqlite_backup.backup(tmp_path / "a.sqlite3", out, keep=2) for _ in range(4)]
    other = sqlite_backup.backup(tmp_path / "b.sqlite3", out, keep=2)
    assert sorted(p.name for p in out.iterdir()) == sorted([made[2].name, made[3].name, other.name, "notes.txt"])


def test_errors_exit_with_status_1_and_leave_nothing_behind(tmp_path, capsys):
    out = tmp_path / "out"
    assert sqlite_backup.main([str(tmp_path / "missing.sqlite3"), str(out)]) == 1
    make_db(tmp_path / "app.sqlite3").close()
    assert sqlite_backup.main([str(tmp_path / "app.sqlite3"), str(out), "--keep", "0"]) == 1
    (tmp_path / "broken.sqlite3").write_text("this is not a database")
    assert sqlite_backup.main([str(tmp_path / "broken.sqlite3"), str(out)]) == 1
    assert list(out.iterdir()) == []
    assert capsys.readouterr().err.count("sqlite-backup:") == 3


def test_cli_prints_the_new_copy(tmp_path, capsys):
    make_db(tmp_path / "app.sqlite3").close()
    assert sqlite_backup.main([str(tmp_path / "app.sqlite3"), str(tmp_path / "out")]) == 0
    printed = Path(capsys.readouterr().out.strip())
    assert printed.is_file() and printed.parent == tmp_path / "out"
    assert printed.name.startswith("app-")
