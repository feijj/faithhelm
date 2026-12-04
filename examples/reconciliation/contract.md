# Synthetic receipts reconciliation

- **Request.** Reconcile the three synthetic receipts by region, showing the receipt count and net amount in USD to two decimal places.
- **Scope Lock.** Read the bundled CSV and frozen source. Produce one JSON candidate and evidence files inside this task directory. Preserve the originals. External actions are outside this demo.
- **COS.** The lead for the current session. For a real handoff, record the actual worker and reviewer and how they were reached.
- **Frozen inputs.** `receipts.csv` has SHA-256 `901af6fbf58b3816f8d09335f94547b701d5993767632b89ae8a9ad01535153e`. `source.json` has SHA-256 `6d1ee3d1939edfd46b703ff422bc71c9864ad4d6754531631298fb6b5340c261`. Record the numeric validator hash from `.faithhelm/CHECKERS.json` when starting the task.
- **Acceptance.** Every source row is counted exactly once under its region. Grouping, unit, counts and exact totals pass the shared checker. A distinct reviewer independently recomputes the totals from the CSV and checks the accepted candidate hash.
- **Delivery.** Open the current accepted candidate at the agreed project-local path and confirm its hash matches the check and review receipts.
