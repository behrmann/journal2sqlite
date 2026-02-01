#!/usr/bin/env python3
# SPDX-License-Identifier: LGPL-2.1-or-later

import argparse
import contextlib
import itertools
import sqlite3
import subprocess

from pathlib import Path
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
def init_db(name: str, schema: str) -> Iterator[sqlite3.Connection]:
    con = sqlite3.connect(name)
    con.executescript(schema)
    con.commit()
    yield con
    con.close()


def parse_cli() -> tuple[argparse.Namespace, list[str]]:
    parser = argparse.ArgumentParser(
        description="Dump the journal to a sqlite database",
        formatter_class=argparse.ArgumentDefaultsHelpFormatter,
    )
    parser.add_argument(
        "--print-schema",
        help="Only print the schema and exit",
        action=argparse.BooleanOptionalAction,
        default=False,
    )
    parser.add_argument(
        "--db-name",
        help="Name of the sqlite database file",
        default="sdjournal.sqlite",
    )
    parser.add_argument(
        "--schema-file",
        help="Use the schema from this file instead of the default one",
        type=Path,
    )
    args, journalargs = parser.parse_known_args()
    return args, journalargs


def main():
    args, journalargs = parse_cli()

    if args.schema_file:
        schema = args.schema_file.read_text()
    else:
        schema = SCHEMA

    if args.print_schema:
        print(schema)
        return

    with init_db(args.db_name, schema) as con:
        cur = con.cursor()
        for entry in journal("--output=json", *journalargs):
            cur.execute("INSERT INTO journal VALUES(?)", (entry,))
        con.commit()


if __name__ == "__main__":
    main()
