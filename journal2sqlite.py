#!/usr/bin/env python3

import contextlib
import itertools
import sqlite3
import subprocess

from typing import Iterator


SCHEMA = """\
DROP TABLE IF EXISTS journal;
CREATE TABLE journal (
  entry JSONB
);
"""
# id INTEGER PRIMARY KEY,\
# type TEXT GENERATED ALWAYS AS (json_extract(data, '$.type')) VIRTUAL,
# role TEXT GENERATED ALWAYS AS (json_extract(data, '$.user.role')) VIRTUAL,
# ts INTEGER GENERATED ALWAYS AS (json_extract(data, '$.ts')) VIRTUAL,
# user_id INTEGER GENERATED ALWAYS AS (json_extract(data, '$.user.id')) VIRTUAL

# CREATE INDEX idx_journal_foo ON journal(foo);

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
