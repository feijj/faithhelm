# Verify and deliver a release inventory

The `release-inventory` profile compares a canonical JSON inventory with the bytes of the approved FaithHelm Claude Code bundle. Use the [contract template](../templates/RELEASE_INVENTORY_TASK_CONTRACT.json) and the [qualified acceptance workflow](QUALIFIED_ACCEPTANCE.md).

1. From the distribution checkout, generate a fresh release with `python3 -B harness/tools/package_claude.py` or choose the authorized existing archive. The profile expects `artifacts/faithhelm-claude-code.zip` in the target project. Record its observed date and SHA-256 in the contract's source fact before admission.
2. Set the exact user request, current COS, and unique candidate and delivery paths. The candidate belongs under `harness/evidence/release-inventory/candidates/`. The delivery belongs under `artifacts/release-inventory/`.
3. Reopen the ZIP as data. The candidate has `schema_version: 1`, an `archive` object with relative `path`, `bytes` and `sha256`, counts for members, files and directories, and a `files` array sorted by path. Each file has its member `path`, uncompressed `bytes` and `sha256`. Serialize with `json.dumps(value, sort_keys=True, separators=(",", ":")) + "\n"`. The checker reopens the ZIP without extracting members.
4. Collect the candidate and evidence as one package. Run `run-check TASK-ID release-inventory --actor /root` on the same ledger. Inspect the result, original bytes, and recorded check. Require independent verification of the counts and each member digest.
5. Run `complete TASK-ID --actor /root`, then `deliver TASK-ID --actor /root` and `audit TASK-ID`. Open the delivered JSON and verify its SHA-256 against the delivery record. A failure, stale evidence, conflicting destination or exhausted check budget prevents acceptance or delivery.

Workspace access and native routing are governed by the project and client. A CLI actor string records the declared identity. The machine check and file hashes support local integrity, and the independent reviewer checks that the source and output match the authorized task.
