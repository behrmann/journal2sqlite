#!/usr/bin/env python3

import itertools
import sqlite3
import subprocess

from typing import Iterator


SCHEMA = """\
DROP TABLE IF EXISTS journal;
CREATE TABLE journal (
  id INTEGER PRIMARY KEY,
  entry JSON
);
"""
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
            for line in iter(p.stdout.read, ""):
                line = line.strip()
                if not line:
                    continue
                yield line
    finally:
        if p.stdout is not None:
            p.stdout.close()


def main():
    con = sqlite3.connect("sdjournal.sqlite")
    cur = con.cursor()

    cur.execute(SCHEMA)

    for entry in journal("--output", "json", "-n", "10", ):
        cur.execute("INSERT INTO journal VALUES (?)", entry)
        con.commit()

    con.close()


if __name__ == "__main__":
    main()
