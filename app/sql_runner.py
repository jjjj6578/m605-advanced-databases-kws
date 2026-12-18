"""Executes the .sql files in database/mysql from Python.

The SQL files are the single source of truth for the relational tier; this
module only *runs* them (so the project also works without the mysql CLI).
It understands the `DELIMITER` command used for procedures and triggers,
string literals and `--` / `#` / `/* */` comments.
"""
from pathlib import Path


def split_sql(text: str):
    """Split a MySQL script into individual statements (DELIMITER-aware)."""
    statements, buf = [], []
    delimiter = ";"
    i, n = 0, len(text)
    quote = None
    at_line_start = True
    while i < n:
        ch = text[i]
        if quote:
            buf.append(ch)
            if ch == "\\" and quote != "`" and i + 1 < n:
                buf.append(text[i + 1])
                i += 2
                continue
            if ch == quote:
                if i + 1 < n and text[i + 1] == quote:     # escaped '' inside string
                    buf.append(text[i + 1])
                    i += 2
                    continue
                quote = None
            i += 1
            continue
        # DELIMITER command (must start a line)
        if at_line_start and text[i:i + 9].upper() == "DELIMITER":
            end = text.find("\n", i)
            end = n if end == -1 else end
            delimiter = text[i + 9:end].strip()
            i = end + 1
            continue
        if ch in "'\"`":
            quote = ch
            buf.append(ch)
            at_line_start = False
            i += 1
            continue
        if text.startswith("--", i) and (i + 2 >= n or text[i + 2] in " \t\r\n"):
            end = text.find("\n", i)
            i = n if end == -1 else end
            continue
        if ch == "#":
            end = text.find("\n", i)
            i = n if end == -1 else end
            continue
        if text.startswith("/*", i):
            end = text.find("*/", i + 2)
            i = n if end == -1 else end + 2
            continue
        if text.startswith(delimiter, i):
            stmt = "".join(buf).strip()
            if stmt:
                statements.append(stmt)
            buf = []
            i += len(delimiter)
            continue
        buf.append(ch)
        if ch == "\n":
            at_line_start = True
        elif not ch.isspace():
            at_line_start = False
        i += 1
    tail = "".join(buf).strip()
    if tail:
        statements.append(tail)
    return statements


def run_sql_file(conn, path: Path, printer=None):
    """Execute every statement in `path`. If `printer` is given, it is called
    with (statement, column_names, rows) for every result set."""
    cur = conn.cursor()
    executed = 0
    for stmt in split_sql(Path(path).read_text(encoding="utf-8")):
        cur.execute(stmt)
        while True:
            if cur.with_rows:
                rows = cur.fetchall()
                if printer:
                    printer(stmt, cur.column_names, rows)
            if not cur.nextset():
                break
        executed += 1
    conn.commit()
    cur.close()
    return executed
