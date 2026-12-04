"""Check isolated SELECT results and exact grouped totals against pinned inputs."""

from __future__ import annotations

from collections import Counter
from contextlib import closing
import json
import re
import sqlite3
from time import monotonic


MAX_JSON_BYTES = 512 * 1024
MAX_DATA_ROWS = 5_000
MAX_AMOUNT_INTEGER_DIGITS = 44
# Even with fractional amounts, the integer part of the magnitude is
# strictly below MAX_DATA_ROWS times 10 to the input digit limit.
MAX_TOTAL_INTEGER_DIGITS = len(str(MAX_DATA_ROWS * 10 ** MAX_AMOUNT_INTEGER_DIGITS - 1))
MAX_GROUPS = 2_048
MAX_SQL_BYTES = 8_192
MAX_SQL_TOKENS = 320
MAX_TABLES = 8
MAX_COLUMNS = 24
MAX_FIXTURE_ROWS = 500
MAX_QUERY_STEPS = 300_000
MAX_SCENARIOS = 12
IDENTIFIER = re.compile(r"[A-Za-z_][A-Za-z0-9_]{0,39}")
SHA256 = re.compile(r"[0-9a-f]{64}")
DECIMAL_PATTERN = r"(-?)(0|[1-9][0-9]{{0,{}}})(?:\.([0-9]{{1,18}}))?"
AMOUNT_DECIMAL = re.compile(DECIMAL_PATTERN.format(MAX_AMOUNT_INTEGER_DIGITS - 1))
TOTAL_DECIMAL = re.compile(DECIMAL_PATTERN.format(MAX_TOTAL_INTEGER_DIGITS - 1))
SQL_TOKEN = re.compile(
    r"\s+|--[^\n]*|/\*[\s\S]*?\*/|'(?:''|[^'])*'"
    r"|:?[A-Za-z_][A-Za-z0-9_]*|[0-9]+|[(),.;*+/%<>=!|&~^-]"
)
SQL_FUNCTIONS = frozenset({
    "abs", "avg", "coalesce", "count", "glob", "ifnull", "instr", "length",
    "like", "lower", "ltrim", "max", "min", "nullif", "round", "rtrim",
    "sign", "substr", "substring", "sum", "total", "trim", "typeof", "upper",
})


def _reject_json_number(value):
    raise ValueError("JSON numbers must be bounded integers")


def _json_int(value):
    if len(value.lstrip("-")) > 19:
        raise ValueError("JSON integer exceeds the digit limit")
    return int(value)


def _unique_object(pairs):
    obj = {}
    for key, value in pairs:
        if key in obj:
            raise ValueError("JSON object names must be unique")
        obj[key] = value
    return obj


def _decode(payload, label, limit):
    if not isinstance(payload, bytes) or not 0 < len(payload) <= limit:
        raise ValueError(f"{label} is empty or exceeds its byte limit")
    try:
        return payload.decode("utf-8")
    except UnicodeDecodeError:
        raise ValueError(f"{label} must be UTF-8") from None


def _json(payload, label):
    try:
        return json.loads(
            _decode(payload, label, MAX_JSON_BYTES),
            object_pairs_hook=_unique_object, parse_int=_json_int,
            parse_float=_reject_json_number, parse_constant=_reject_json_number,
        )
    except (ValueError, RecursionError) as error:
        raise ValueError(f"{label} is invalid JSON: {error}") from None


def _object(value, fields, label):
    if not isinstance(value, dict) or value.keys() != set(fields):
        raise ValueError(f"{label} must be an object with exactly the required fields")


def _list(value, lower, upper, label):
    if not isinstance(value, list) or not lower <= len(value) <= upper:
        raise ValueError(f"{label} must have {lower} to {upper} elements")


def _text(value, label, limit=256):
    try:
        if (isinstance(value, str) and 0 < len(value.encode("utf-8")) <= limit
                and all(ord(char) >= 32 and ord(char) != 127 for char in value)):
            return
    except UnicodeEncodeError:
        pass
    raise ValueError(f"{label} must be nonempty bounded UTF-8 text without control characters")


def _identifier(value):
    if not isinstance(value, str) or not IDENTIFIER.fullmatch(value):
        raise ValueError("expected a simple identifier")


def _names(value, upper, label):
    _list(value, 1, upper, label)
    for name in value:
        _identifier(name)
    if len({name.lower() for name in value}) != len(value):
        raise ValueError(f"{label} must be case-insensitively unique")


def _version(value):
    if type(value) is not int or value != 1:
        raise ValueError("numeric profile requires schema_version 1")


def _provenance(records):
    _list(records, 1, 24, "provenance")
    for record in records:
        _object(record, ("ref", "sha256", "selection"), "provenance item")
        _text(record["ref"], "provenance reference", 512)
        _text(record["selection"], "provenance selection", 1024)
        digest = record["sha256"]
        if not isinstance(digest, str) or not SHA256.fullmatch(digest):
            raise ValueError("provenance item requires a SHA-256 digest")


def _decimal_units(amount, scale, pattern):
    match = pattern.fullmatch(amount) if isinstance(amount, str) else None
    if not match:
        raise ValueError("amounts must be bounded plain decimal strings")
    sign, integer, fraction = match.groups()
    fraction = fraction or ""
    if len(fraction) > scale:
        raise ValueError("decimal precision exceeds the pinned scale")
    # Work in exact scaled integers so the Decimal context cannot round large sums.
    return int(sign + integer + fraction.ljust(scale, "0"))


def _group_key(value, width):
    _list(value, width, width, "group key")
    for item in value:
        _text(item, "group key component")
    return tuple(value)


def _reconciliation(source, candidate_bytes):
    _object(source, ("schema_version", "provenance", "group_columns", "measure", "unit", "scale", "rows"),
            "reconciliation source")
    columns, scale, rows = source["group_columns"], source["scale"], source["rows"]
    _names(columns, 8, "group columns")
    _identifier(source["measure"])
    _text(source["unit"], "unit")
    if type(scale) is not int or not 0 <= scale <= 18:
        raise ValueError("reconciliation scale must be 0 to 18")
    _list(rows, 1, MAX_DATA_ROWS, "source rows")
    totals, counts, identities = Counter(), Counter(), set()
    for row in rows:
        _object(row, ("row_id", "key", "amount"), "source row")
        identity = row["row_id"]
        _text(identity, "source row ID")
        if identity in identities:
            raise ValueError("duplicate source row ID")
        identities.add(identity)
        key = _group_key(row["key"], len(columns))
        totals[key] += _decimal_units(row["amount"], scale, AMOUNT_DECIMAL)
        counts[key] += 1
    if len(totals) > MAX_GROUPS:
        raise ValueError("source exceeds the group limit")

    candidate = _json(candidate_bytes, "reconciliation candidate")
    _object(candidate, ("schema_version", "group_columns", "measure", "unit", "groups"), "reconciliation candidate")
    _version(candidate["schema_version"])
    if any(candidate[field] != source[field] for field in ("group_columns", "measure", "unit")):
        raise ValueError("candidate grouping, measure or unit differs from the pinned source")
    _list(candidate["groups"], 1, MAX_GROUPS, "candidate groups")
    seen = set()
    for group in candidate["groups"]:
        _object(group, ("key", "count", "total"), "candidate group")
        key = _group_key(group["key"], len(columns))
        if key in seen or key not in totals:
            raise ValueError("candidate group is repeated or absent from the source")
        seen.add(key)
        if type(group["count"]) is not int or group["count"] != counts[key]:
            raise ValueError("candidate row count differs from source recomputation")
        if _decimal_units(group["total"], scale, TOTAL_DECIMAL) != totals[key]:
            raise ValueError("candidate group total differs from exact source recomputation")
    if seen != totals.keys():
        raise ValueError("candidate omits source groups")
    return {"source_rows": len(rows), "groups": len(totals), "scale": scale}


def _sql_tokens(statement):
    tokens = []
    offset = 0
    while offset < len(statement):
        match = SQL_TOKEN.match(statement, offset)
        if not match:
            raise ValueError("query contains unsupported SQL syntax")
        token = match[0]
        offset = match.end()
        if token.isspace() or token.startswith(("--", "/*")):
            continue
        tokens.append(token)
        if len(tokens) > MAX_SQL_TOKENS:
            raise ValueError("query exceeds its token limit")
    if tokens and tokens[-1] == ";":
        tokens.pop()
    return tokens


def _sql_parameters(statement, tables):
    tokens = _sql_tokens(statement)
    words = [token.upper() for token in tokens]
    if (not words or words[0] != "SELECT" or words.count("SELECT") != 1 or words.count("FROM") != 1
            or any(token in words for token in (";", "WITH", "UNION", "INTERSECT", "EXCEPT", "VALUES"))):
        raise ValueError("candidate must be a single SELECT from fixture tables")
    if words.count("JOIN") >= MAX_TABLES:
        raise ValueError("query exceeds its join limit")

    depth, in_from = 0, False
    for index, token in enumerate(words):
        if token == "(":
            depth += 1
        elif token == ")":
            depth -= 1
        if depth < 0 or depth > 16:
            raise ValueError("query exceeds its expression depth limit")
        if depth != 0:
            continue
        if token in ("FROM", "JOIN"):
            name = words[index + 1].lower() if index + 1 < len(words) else ""
            if name not in tables or words[index + 2:index + 3] in (["("], ["."]):
                raise ValueError("query must read only declared fixture tables")
            in_from = True
        elif token in ("WHERE", "GROUP", "HAVING", "ORDER", "LIMIT", "WINDOW"):
            in_from = False
        elif in_from and token == ",":
            raise ValueError("fixture joins must use explicit JOIN syntax")
    if depth:
        raise ValueError("unbalanced SQL parentheses")
    return {token[1:] for token in tokens if token.startswith(":")}


def _sql_value(value):
    if value is None:
        return
    if type(value) is int and -(2 ** 63) <= value < 2 ** 63:
        return
    if isinstance(value, str):
        if value:
            _text(value, "SQL cell")
        return
    raise ValueError("SQL cells must be null, signed 64-bit integers or UTF-8 text")


def _sql_rows(rows, columns, label, kinds=None):
    _list(rows, 0, MAX_FIXTURE_ROWS, label)
    for row in rows:
        _list(row, len(columns), len(columns), label + " row")
        for index, value in enumerate(row):
            _sql_value(value)
            if kinds is not None and value is not None:
                expected = int if kinds[index] == "integer" else str
                if type(value) is not expected:
                    raise ValueError("SQL fixture cell type disagrees with its declared column")


def _sql_authorizer(tables):
    allowed = {name.lower(): set(column.lower() for column in columns)
               for name, columns in tables.items()}

    def authorize(action, first, second, schema, origin):
        if origin is None:
            if action == sqlite3.SQLITE_SELECT:
                return sqlite3.SQLITE_OK
            if action == sqlite3.SQLITE_FUNCTION and (second or "").lower() in SQL_FUNCTIONS:
                return sqlite3.SQLITE_OK
            if action == sqlite3.SQLITE_READ:
                columns = allowed.get((first or "").lower())
                if columns is not None:
                    # SQLite can omit the database name for a table-level
                    # read such as count(*) or a join with no column reference.
                    if second == "" and schema in (None, "main"):
                        return sqlite3.SQLITE_OK
                    if schema == "main" and (second or "").lower() in columns:
                        return sqlite3.SQLITE_OK
        return sqlite3.SQLITE_DENY

    return authorize


def _sql_run(statement, tables, result_columns, scenario):
    scenario_rows = scenario["rows"]
    _object(scenario_rows, tables, "scenario table rows")
    _sql_rows(scenario["expected"], result_columns, "expected")
    with closing(sqlite3.connect(":memory:", isolation_level=None)) as connection:
        connection.execute("PRAGMA temp_store = MEMORY")
        if connection.execute("PRAGMA temp_store").fetchone() != (2,):
            raise ValueError("SQLite in-memory temporary tables are unavailable")
        connection.execute("PRAGMA trusted_schema = OFF")
        for name, columns in tables.items():
            _sql_rows(scenario_rows[name], columns, "fixture", list(columns.values()))
            definitions = ", ".join(f'"{column}" {kind}' for column, kind in columns.items())
            connection.execute(f'CREATE TABLE "{name}" ({definitions})')
            markers = ",".join("?" for column in columns)
            connection.executemany(f'INSERT INTO "{name}" VALUES ({markers})', scenario_rows[name])

        connection.execute("PRAGMA query_only = ON")
        connection.set_authorizer(_sql_authorizer(tables))
        deadline = monotonic() + 1.0
        steps = 0

        def budget():
            nonlocal steps
            steps += 500
            return int(steps >= MAX_QUERY_STEPS or monotonic() >= deadline)

        connection.set_progress_handler(budget, 500)
        try:
            cursor = connection.execute(statement, scenario["bind"])
            if [column[0] for column in cursor.description or ()] != result_columns:
                raise ValueError("result columns differ from the pinned names or order")
            actual = cursor.fetchmany(MAX_FIXTURE_ROWS + 1)
        except sqlite3.Error:
            raise ValueError("SQLite query rejected, failed or exceeded its execution budget") from None

    expected = scenario["expected"]
    if len(actual) != len(expected) or any(
        type(value) is not type(target) or value != target
        for row, expected_row in zip(actual, expected)
        for value, target in zip(row, expected_row)
    ):
        raise ValueError("result rows differ from the pinned typed, ordered values")
    return len(actual)


def _sql(source, candidate_bytes):
    _object(source, ("schema_version", "provenance", "tables", "result_columns", "scenarios"), "SQL source")
    definitions = source["tables"]
    result_columns, scenarios = source["result_columns"], source["scenarios"]
    if not isinstance(definitions, dict):
        raise ValueError("SQL table definitions must be an object")
    _names(list(definitions), MAX_TABLES, "SQL table names")
    tables = {}
    for name, pairs in definitions.items():
        if name.lower().startswith("sqlite_"):
            raise ValueError("invalid SQL table definition")
        _list(pairs, 1, MAX_COLUMNS, "SQL column definitions")
        for pair in pairs:
            _list(pair, 2, 2, "SQL name/type pair")
        _names([column for column, kind in pairs], MAX_COLUMNS, "SQL column names")
        if any(kind not in ("integer", "text") for column, kind in pairs):
            raise ValueError("SQL fixture column type must be integer or text")
        tables[name] = dict(pairs)
    _names(result_columns, MAX_COLUMNS, "result column names")
    _list(scenarios, 2, MAX_SCENARIOS, "SQL scenarios")

    statement = _decode(candidate_bytes, "SQL candidate", MAX_SQL_BYTES)
    parameters = _sql_parameters(statement, {name.lower() for name in tables})
    result_rows, names = 0, set()
    for scenario in scenarios:
        _object(scenario, ("name", "bind", "rows", "expected"), "SQL scenario")
        name, binds = scenario["name"], scenario["bind"]
        _text(name, "scenario name", 80)
        if name in names:
            raise ValueError("duplicate SQL scenario name")
        names.add(name)
        _object(binds, parameters, "SQL scenario bindings")
        for value in binds.values():
            _sql_value(value)
        try:
            result_rows += _sql_run(statement, tables, result_columns, scenario)
        except (ValueError, sqlite3.Error) as error:
            raise ValueError(f"SQL scenario {name}: {error}") from None
    return {"scenarios": len(scenarios), "result_rows": result_rows, "sqlite_version": sqlite3.sqlite_version}


def validate(profile: str, source: bytes, candidate: bytes) -> dict:
    """Return small check metrics, or raise ValueError when the gate fails."""
    if profile not in ("code-sql", "data-reconciliation"):
        raise ValueError("unsupported numeric profile")
    pinned = _json(source, "pinned numeric source")
    if not isinstance(pinned, dict):
        raise ValueError("pinned numeric source must be a JSON object")
    _version(pinned.get("schema_version"))
    _provenance(pinned.get("provenance"))
    if profile == "code-sql":
        return _sql(pinned, candidate)
    return _reconciliation(pinned, candidate)
