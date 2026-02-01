#!/usr/bin/env python3

import contextlib
import itertools
import sqlite3
import subprocess

from typing import Iterator


SCHEMA = """\
PRAGMA journal_mode=WAL;
PRAGMA synchronous=NORMAL;
PRAGMA wal_autocheckpoint=4000;
PRAGMA mmap_size=1073741824;
PRAGMA temp_store=MEMORY;
PRAGMA cache_size=-262144;

DROP TABLE IF EXISTS journal;
CREATE TABLE journal (
  entry JSONB,
  message TEXT GENERATED ALWAYS AS (json_extract(entry, '$.MESSAGE')) VIRTUAL,
  uid INTEGER GENERATED ALWAYS AS (CAST(json_extract(entry, '$._UID') AS INTEGER)) VIRTUAL,
  gid INTEGER GENERATED ALWAYS AS (CAST(json_extract(entry, '$._GID') AS INTEGER)) VIRTUAL,
  pid INTEGER GENERATED ALWAYS AS (CAST(json_extract(entry, '$._PID') AS INTEGER)) VIRTUAL,
  cmdline TEXT GENERATED ALWAYS AS (json_extract(entry, '$._CMDLINE')) VIRTUAL,
  hostname TEXT GENERATED ALWAYS AS (json_extract(entry, '$._HOSTNAME')) VIRTUAL,
  transport TEXT GENERATED ALWAYS AS (json_extract(entry, '$._TRANSPORT')) VIRTUAL,
  boot_id TEXT GENERATED ALWAYS AS (json_extract(entry, '$._BOOT_ID')) VIRTUAL,
  machine_id TEXT GENERATED ALWAYS AS (json_extract(entry, '$._MACHINE_ID')) VIRTUAL,
  systemd_unit TEXT GENERATED ALWAYS AS (json_extract(entry, '$._SYSTEMD_UNIT')) VIRTUAL,
  realtime_timestamp INTEGER GENERATED ALWAYS AS (CAST(json_extract(entry, '$.__REALTIME_TIMESTAMP') AS INTEGER)) VIRTUAL,
  realtime_timestamp_datetime TEXT GENERATED ALWAYS AS (datetime(CAST(json_extract(entry, '$.__REALTIME_TIMESTAMP') AS FLOAT) / 1000000, 'unixepoch')) VIRTUAL
);
CREATE INDEX idx_journal_uid ON journal(uid);
CREATE INDEX idx_journal_gid ON journal(gid);
CREATE INDEX idx_journal_pid ON journal(pid);
CREATE INDEX idx_journal_cmdline ON journal(cmdline);
CREATE INDEX idx_journal_boot_id ON journal(boot_id);
CREATE INDEX idx_journal_systemd_unit ON journal(systemd_unit);
CREATE INDEX idx_journal_realtime_timestamp_datetime ON journal(realtime_timestamp_datetime);
"""

def journal(*args: str) -> Iterator[str]:
    cmd = ["journalctl", "--no-pager", *args]

    try:
        p = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True)
        # .readline includes the newline at the end of the line
        if p.stdout is not None:
            for line in iter(p.stdout.readline, ""):
                line = line.strip()
                if not line:
                    continue
                yield line
    finally:
        if p.stdout is not None:
            p.stdout.close()


@contextlib.contextmanager
def init_db(name: str) -> sqlite3.Connection:
    con = sqlite3.connect("sdjournal.sqlite")
    con.executescript(SCHEMA)
    con.commit()
    yield con
    con.close()


def main():
    with init_db("sdjournal.sqlite") as con:
        cur = con.cursor()
        for entry in journal("--output", "json", "-n", "1000"):
            cur.execute("INSERT INTO journal VALUES(?)", (entry,))
        con.commit()


if __name__ == "__main__":
    main()
