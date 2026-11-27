# sqlite-backup

Back up a SQLite database while the application keeps running. sqlite-backup copies the database with
SQLite's online backup API, checks the copy with `PRAGMA quick_check` and keeps the newest copies of each
database, 14 by default. It works for any SQLite file, for example the `db.sqlite3` of a Django project.

- The database is opened read-only, so the application can keep writing. Changes that are still in the
  WAL file are part of the copy.
- A copy only gets its final name after the check passed. A failed run leaves no file behind, so a
  broken or half-written file never looks like a backup.
- Copies are named after the database plus a short hash of its full path. Several databases can share
  one backup folder, and rotation only deletes older copies of the same database.
- The backup folder is created with mode 700 and the copies get mode 600, because they hold the same
  data as the database.

No dependencies besides Python 3.10+.

## Install

```sh
pip install git+https://github.com/ulliiiiiiiii/sqlite-backup
```

## Usage

```sh
sqlite-backup app.sqlite3 backups/              # prints backups/app-3f2a9c81d0b4-20261127T091530123456Z.sqlite3
sqlite-backup app.sqlite3 backups/ --keep 30    # keep 30 copies of this database instead of 14
```

Exit status: 0 when the copy was made and checked, 1 on any error (missing file, not a database, failed
check, no space left).

## Daily backup with a systemd user timer

`~/.config/systemd/user/sqlite-backup.service`:

```ini
[Unit]
Description=Back up the app database

[Service]
Type=oneshot
ExecStart=%h/.local/bin/sqlite-backup %h/app/db.sqlite3 %h/backups
```

`~/.config/systemd/user/sqlite-backup.timer`:

```ini
[Unit]
Description=Back up the app database every day

[Timer]
OnCalendar=daily
Persistent=true

[Install]
WantedBy=timers.target
```

Then run `systemctl --user enable --now sqlite-backup.timer`.

## Restore

1. Stop the application.
2. Move the database away together with its `-wal` and `-shm` files, if there are any. A WAL file left
   over from the old database must not be applied to the restored one.
3. Copy the backup to the path of the database and start the application again.

```sh
mkdir old && mv app.sqlite3 app.sqlite3-wal app.sqlite3-shm old/ 2>/dev/null
cp backups/app-3f2a9c81d0b4-20261127T091530123456Z.sqlite3 app.sqlite3
```

## License

MIT
