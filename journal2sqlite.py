#!/usr/bin/env python3
# SPDX-License-Identifier: LGPL-2.1-or-later

import argparse
import contextlib
import itertools
import sqlite3
import subprocess

from pathlib import Path
from textwrap import indent
from typing import Iterator


DEFAULT_PRAGMAS = """\
PRAGMA journal_mode=WAL;
PRAGMA synchronous=NORMAL;
PRAGMA wal_autocheckpoint=4000;
PRAGMA mmap_size=1073741824;
PRAGMA temp_store=MEMORY;
PRAGMA cache_size=-262144;
"""


class Column:
    def __init__(self, key: str, *, index: bool = True, type: str = "TEXT", name: str = ''):
        self.key = key
        self.type = type
        self.index = index
        self.name = self._default_name(name, key)

    def __repr__(self) -> str:
        _type = "" if self.type == "TEXT" else self.type
        name = self._default_name("", self.key)
        keys = [f"{self.key!r}"]
        if self.index:
            keys += [f"index={self.index}"]
        if _type:
            keys += [f"type={_type!r}"]
        if name != self.name:
            keys += [f"name={self.name!r}"]
        keys = ", ".join(keys)
        return f"Column({keys})"

    @staticmethod
    def _default_name(name: str, key: str) -> str:
        if name:
            return name

        return key.lstrip("_").lower()

    @staticmethod
    def parse_index(index: str) -> bool:
        return bool(int(index or "0"))

    @classmethod
    def from_cli(cls, cli: str) -> "Column":
        match cli.split(":"):
            case [key]:
                return cls(key)
            case [key, index]:
                return cls(key, index=cls.parse_index(index))
            case [key, index, _type]:
                return cls(key, type=_type, index=cls.parse_index(index))
            case [key, index, _type, name]:
                return cls(key, type=_type, index=cls.parse_index(index), name=name)

    def to_cli(self) -> str:
        index = "1" if self.index else ""
        _type = "" if self.type == "TEXT" else self.type
        if self.name != self._default_name("", self.key):
            return f"{self.key}:{index}:{_type}:{self.name}"
        elif _type:
            return f"{self.key}:{index}:{_type}"
        elif index:
            return f"{self.key}:{index}"
        else:
            return self.key

    def to_schema(self) -> str:
        _type = self.type
        if self.type == "TEXT":
            transform = f"json_extract(entry, '$.{self.key}')"
        elif self.type == "INTEGER":
            transform = f"CAST(json_extract(entry, '$.{self.key}') AS INTEGER)"
        elif self.type == "sd-datetime":
            _type = "TEXT"
            transform = f"datetime(CAST(json_extract(entry, '$.{self.key}') AS FLOAT) / 1000000, 'unixepoch')"
        else:
            raise ValueError("Unsupported sqlite type")

        return f"{self.name} {_type} GENERATED ALWAAYS AS ({transform}) VIRTUAL"

    def to_index(self) -> str | None:
        if not self.index:
            return None
        return f"CREATE INDEX idx_journal_{self.name} ON journal({self.name});"


DEFAULT_COLUMNS = [
    Column("MESSAGE", index=True),
    Column("_UID", type="INTEGER", index=True),
    Column("_GID", type="INTEGER", index=True),
    Column("_PID", type="INTEGER", index=True),
    Column("_CMDLINE", index=True),
    Column("_HOSTNAME"),
    Column("_TRANSPORT"),
    Column("_BOOT_ID", index=True),
    Column("_MACHINE_ID"),
    Column("_SYSTEMD_UNIT", index=True),
    Column("__REALTIME_TIMESTAMP"),
    Column("__REALTIME_TIMESTAMP", type="sd-datetime", index=True, name="realtime_timestamp_datetime"),
]


def generate_schema(columns: list[Column]) -> str:
    schema_columns = indent(",\n".join(["entry JSONB"] + [c.to_schema() for c in columns]), "  ")
    indices = "\n".join(idx for c in columns if (idx := c.to_index()) is not None)
    return f"""\
{DEFAULT_PRAGMAS}
DROP TABLE IF EXISTS journal;
CREATE TABLE journal (
{schema_columns}
);
{indices}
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
    parser.add_argument(
        "--columns",
        help="A comma-separated list of virtual columns and indices to generate in the schema",
        metavar="[JSONKEY[:SQLITETYPE[:INDEX[:COLNAME]]]][,…]",
        default=",".join(c.to_cli() for c in DEFAULT_COLUMNS),
    )
    args, journalargs = parser.parse_known_args()
    args.columns = [Column.from_cli(c) for c in args.columns.split(",") if c]
    return args, journalargs


def main():
    args, journalargs = parse_cli()

    if args.schema_file:
        schema = args.schema_file.read_text()
    else:
        schema = generate_schema(args.columns)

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
