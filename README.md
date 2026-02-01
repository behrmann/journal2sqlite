# journal2sqlite

A small tool to dump the journal into a sqlite database. Not sure what it is good for yet.

The central idea is that sqlite supports JSON columns and the journal has JSON
output, so this dumps everything into a single column `entry` in a table
`journal`. Optionally, but by default, several virtual columns that reference
keys in the JSON are generated and given indices.

Call it with journal options after all of the `journal2sqlite.py` options
```console
journal2sqlite.py --since=2026-01-01
```
to get a file `sdjournal.sqlite` in your current working directory.

See the help output for `journal2sqlite.py` options.
