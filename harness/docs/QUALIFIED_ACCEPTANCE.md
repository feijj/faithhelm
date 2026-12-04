# Machine-qualified acceptance

Use the matching contract when the request and available evidence fit a registered profile. The same
ledger freezes authority, routes work and independent review, runs the check, and publishes the approved
local artifact. The L1 profiles use existing project permissions and a fresh local destination.

| Profile | Artifact and machine check | Required independent review | Contract |
| --- | --- | --- | --- |
| `release-inventory` | JSON inventory matches the reopened FaithHelm release ZIP byte for byte. | Reopen the archive and compare counts, paths, sizes and hashes. | [Archive contract](../templates/RELEASE_INVENTORY_TASK_CONTRACT.json), [archive procedure](RELEASE_INVENTORY.md) |
| `code-sql` | A bounded read-only SQLite SELECT runs on each frozen in-memory scenario and returns the required columns and rows. | Confirm the expected behavior and representative scenarios. Review any production dialect and behavior outside the fixtures. | [SQLite contract](../templates/CODE_SQL_TASK_CONTRACT.json) |
| `data-reconciliation` | Group keys, row counts, units and totals match an exact scaled-decimal recomputation. | Recompute independently and check source selection, grouping, units and completeness. | [Reconciliation contract](../templates/DATA_RECONCILIATION_TASK_CONTRACT.json) |
| `research-claims` | The candidate covers the frozen claim IDs, citations and exact scalar values from the embedded primary JSON. | Reopen the dated originals and assess relevance, freshness, interpretation and evidence omitted from the bundle. | [Claims contract](../templates/RESEARCH_CLAIMS_TASK_CONTRACT.json) |
| `document-pdf` | Poppler opens the PDF, extracts the specified text from each required page, and renders every page above its dark-pixel threshold. | Inspect the full rendered delivery for readability, layout, fidelity and accessibility requirements. | [PDF contract](../templates/DOCUMENT_PDF_TASK_CONTRACT.json) |

### Select the runtime

Run `python3 -B harness/tools/task_ledger.py qualified-profiles` from the authorized project root.
For a fresh matching task, use a local runtime that lists the required profile. If the local runtime
predates it or is missing, use the installed launcher when project instructions permit it:

```sh
fei_runtime="${CODEX_HOME:-$HOME/.codex}/fei-harness"
fei_project="$(pwd -P)"
python3 -B "$fei_runtime/tools/task_ledger.py" --project-root "$fei_project" qualified-profiles
```

Record a blocker if a matching profile is unavailable in both allowed runtimes. The COS classifies the
request from its intended artifact and acceptance requirements. Admission rejects ordinary contracts with
declared outputs in reserved profile namespaces, as well as incorrect profile IDs, suffixes, evidence
levels and configuration. Free-form requests and arbitrary output paths still depend on the COS to select
the appropriate workflow. Tasks outside the registered boundaries use the standard contract and checks
that cover their actual requirements.

Use the same launcher, project root and task store throughout. Recover an existing task with the runtime
it originally pinned. The distribution preserves the released v1 archive driver, ledger and supporting
modules. The current launcher runs the preserved ledger for tasks with that matching v1 hash. A different
unavailable historical runtime remains blocked from verification or delivery until its exact files can be
restored.

### Freeze the version 2 source

Use a single UTF-8 JSON bundle inside `harness/evidence/four-gates/inputs/`, with one `FACT` in the
contract that supplies its exact relative path, observed date, purpose and lowercase SHA-256 hash. Have
the COS own this input and its acceptance expectations. Keep the originals and any derivation procedure
in the target project. The check runners read only the bundle and candidate snapshots. Source references
inside the bundle describe provenance. Reviewers reopen the original evidence separately.

All four bundles use `schema_version: 1`. The lower-level validators enforce exact keys and bounds.

- **SQLite.** The source has `provenance`, named `tables` mapping to column name and type pairs,
  ordered `result_columns`, and at least two `scenarios` with `name`, named `bind`, per-table fixture
  `rows` and expected result `expected`. Use a single UTF-8 `.sql` SELECT in the registered SQLite
  subset. Table data uses integer, text or null values. Result row multiplicities are checked.
- **Reconciliation.** The source has `provenance`, `group_columns`, `measure`, `unit`, decimal
  `scale`, and `rows` with `row_id`, `key` and decimal-string `amount`. The JSON candidate supplies
  `group_columns`, `measure`, `unit` and `groups` with `key`, `count` and decimal-string `total`,
  plus `schema_version`. Group coverage and source row identity are checked.
- **Research.** The source includes `sources` keyed by source ID. Each has a provenance `path`,
  `sha256` and verbatim `raw_json`. Map each claim ID in `required` to its `source` and JSON
  `pointer`. The candidate includes a `claims` object with the same IDs and each exact `source`,
  `pointer` and scalar `value`, plus `schema_version`. The checker validates the embedded bytes,
  citations and values. It performs no live retrieval.
- **PDF.** The source has `provenance` with `path` and `sha256`, plus the complete ordered
  `pages` array. Each page supplies `required_text` and `min_dark_pixels`. Use the actual unencrypted
  PDF as the candidate. The current profile accepts up to 8 pages and 4 MiB, and needs `pdfinfo`,
  `pdftotext` and `pdftoppm` from the system Poppler installation. Only preflighted local tool
  locations are searched. The visual threshold is a bounded signal for page content.

For the numeric profiles, each `provenance` entry includes `ref`, `sha256` and `selection`.
Use source-reference hashes and bundle checksums to reproduce provenance during the independent review.

### Check, verify and publish

1. Use the profile template and replace its original request, evidence facts, deliverable paths,
   acceptance criteria and briefs with the actual task. Pick unique names under
   `harness/evidence/four-gates/candidates/` and `artifacts/four-gates/`, using the suffix from the
   template. Declare the candidate as a package deliverable. Under the source namespace, the bundle is
   a frozen input.
2. Create and start the task. Create the room and use the verified native worker route. Collect the exact
   candidate and declared worker receipt. Run `run-check TASK-ID PROFILE --actor /root` using the chosen
   launcher. The ledger records attempt, contract, input, candidate, implementation and log hashes. The
   checker uses isolated Python and bounded byte snapshots and time.
3. Use the independent native verifier route and record current proof with the required level. Research
   requires `SOURCE_VERIFIED`. The other profiles require `FUNCTIONALLY_VERIFIED`. Machine failure
   blocks completion. Retain the failed attempt, follow the ledger's applicable resume or retry workflow,
   and obtain current review when tracked files change.
4. Run `complete TASK-ID --actor /root`, `deliver TASK-ID --actor /root`, and `audit TASK-ID`. Open
   the intended delivery and verify the checksum against the delivery record. The ledger detects stale
   accepted bytes and collisions. Restore or reopen according to the observed record and available
   authority.

No profile covers general application code, live deployments, unconstrained arithmetic or source
selection, open-ended research conclusions, or document design judgment. Record unsupported requirements
and independent proof of any residual criteria in the same task. Keep project inputs, candidate outputs
and review evidence in the project.
