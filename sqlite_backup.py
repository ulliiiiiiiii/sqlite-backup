"""Back up a SQLite database while the application keeps running.

The copy is made with SQLite's online backup API from a read-only connection, checked with
PRAGMA quick_check and only then given its final name. Copies are named after the database plus a
short hash of its full path, so several databases can share one backup folder, and rotation only
ever deletes older copies of the same database.
"""

from __future__ import annotations

import argparse
import os
import re
import sqlite3
import sys
import tempfile
from contextlib import closing
from datetime import datetime, timezone
from hashlib import sha256
from pathlib import Path


def backup(source: Path, output: Path, keep: int = 14) -> Path:
    """Copy the database SOURCE into the folder OUTPUT, check the copy and delete all but the KEEP
    newest copies of this database. Returns the path of the new copy."""
    if keep < 1:
        raise ValueError("--keep must be at least 1")
    source = source.resolve(strict=True)
    if not source.is_file():
        raise ValueError(f"{source} is not a file")
    output.mkdir(parents=True, exist_ok=True, mode=0o700)
    name = re.sub(r"[^A-Za-z0-9_-]", "_", source.stem)
    prefix = f"{name}-{sha256(os.fsencode(source)).hexdigest()[:12]}-"

    # the temporary file is created with mode 600 and only renamed once the copy passed the check
    with tempfile.NamedTemporaryFile(dir=output, prefix=".backup-", delete=False) as handle:
        temporary = Path(handle.name)
    try:
        with (closing(sqlite3.connect(source.as_uri() + "?mode=ro", uri=True)) as database,
              closing(sqlite3.connect(temporary)) as copy):
            database.backup(copy)
            if copy.execute("PRAGMA quick_check").fetchall() != [("ok",)]:
                raise ValueError("the copy failed PRAGMA quick_check")
        stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")
        target = output / f"{prefix}{stamp}.sqlite3"
        os.replace(temporary, target)
    finally:
        temporary.unlink(missing_ok=True)

    pattern = re.compile(re.escape(prefix) + r"\d{8}T\d{12}Z\.sqlite3")
    copies = sorted(path for path in output.iterdir()
                    if pattern.fullmatch(path.name) and path.is_file() and not path.is_symlink())
    for old in copies[:-keep]:
        if old != target:  # a clock set back must not cost the copy just made
            old.unlink(missing_ok=True)
    return target


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="sqlite-backup",
                                     description="Back up a SQLite database and keep the newest copies.")
    parser.add_argument("source", type=Path, help="the SQLite database file")
    parser.add_argument("output", type=Path, help="folder for the copies, created with mode 700")
    parser.add_argument("--keep", type=int, default=14, metavar="N",
                        help="copies of this database to keep (default: 14)")
    args = parser.parse_args(argv)
    try:
        print(backup(args.source, args.output, args.keep))
    except (OSError, sqlite3.Error, ValueError) as exc:
        print(f"sqlite-backup: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
