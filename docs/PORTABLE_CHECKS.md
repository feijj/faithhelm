# Portable evidence checks

The portable CLI uses the same isolated runner and validator source as FaithHelm’s Codex registered checks. The local operator supplies a frozen source bundle and a candidate file, both inside the project. The checker runs on bounded byte snapshots. `.faithhelm/CHECKERS.json` records the installed implementation digests. Keep the expected source digest separately in the task contract. Preserve an output receipt, its exit status, and the exact command used.

```sh
python3 -B .faithhelm/faithhelm.py check --help
```

`check` exits 0 for a PASS and 1 for a rejection or a check that cannot complete. Read the JSON verdict and reason. `--source-sha256` pins the input. `--candidate-sha256` binds a rerun to the prior exact candidate, and `--checker-sha256` can bind a check to the validator frozen in a prior receipt. Successful receipts include the actual hashes and the check metrics. The example in `.faithhelm/examples/reconciliation/README.md` uses these flags in a task handoff.

## Profile input formats

Use UTF-8 JSON for source bundles with `schema_version` set to `1`. Keep original evidence in the project and record its digest as provenance. Embedded data, fixed fixtures and text anchors have to be selected against the contract before the worker produces the candidate.

| Profile | Source bundle and candidate | What the check covers |
| --- | --- | --- |
| `code-sql` | A bundle with `provenance`, `tables`, `result_columns` and at least two `scenarios`. `tables` maps table names to `[name, type]` column pairs where type is `integer` or `text`. Each scenario has `name`, named parameters in `bind`, table data in `rows`, and ordered result rows in `expected`. The candidate is one supported SQLite `SELECT`. | The query runs in a restricted in-memory SQLite database and returns the required typed columns and rows in order. |
| `data-reconciliation` | A bundle with `provenance`, `group_columns`, `measure`, `unit`, decimal `scale` and `rows` with `row_id`, `key` and decimal-string `amount`. The JSON candidate includes `schema_version`, `group_columns`, `measure`, `unit`, and `groups` with `key`, `count`, and decimal-string `total`. | Complete groups, exact totals, counts, and matching grouping, measure and unit. |
| `research-claims` | A bundle with `sources` keyed by source ID and `required` keyed by claim ID. Each source has `path`, `sha256` and verbatim `raw_json`. Each required claim names a `source` and a JSON `pointer`. The JSON candidate includes `schema_version` and `claims` with the same IDs, each with `source`, `pointer` and exact scalar `value`. | The referenced embedded bytes, claim coverage, citations and exact values. |
| `document-pdf` | A bundle with `provenance` containing `path` and `sha256`, plus the complete ordered `pages` array. Each page requires `required_text` and `min_dark_pixels`. The candidate is an unencrypted PDF of at most 8 pages and 4 MiB. | Poppler opens the candidate, extracts the required text and renders each page above its dark-pixel threshold. |

For `code-sql` and `data-reconciliation`, `provenance` is a list of objects with `ref`, `sha256`, and `selection`. For `document-pdf`, install system Poppler with `pdfinfo`, `pdftotext` and `pdftoppm` in the same supported location. The validator searches `/opt/homebrew/bin`, `/usr/local/bin` and `/usr/bin`. The other three validators use the Python standard library, including its SQLite module for `code-sql`.

Independent review covers what the source selection leaves open. Review a SQL query against the target dialect and representative cases. Recompute reconciliation from the originals. Reopen research sources and judge whether each claim means what its citation establishes. Visually inspect the rendered PDF for readability and layout. The portable checker supplies reproducible evidence for the corresponding criterion. A separate reviewer and the COS still need to make and record the acceptance decision.
