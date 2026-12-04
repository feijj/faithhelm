# Feature Map

Record what users can open, run, or query in the current version. Recheck affected rows when an entry point, interface, owner, or verification method changes.

- Project and version or commit
- Check date and verifier
- Environment, test identity, and data scope

| Feature | User entry point | Steps and inputs | Owner and code path | Positive and negative checks | Original evidence | State |
| --- | --- | --- | --- | --- | --- | --- |
| Feature name | Route, control, CLI option, or API | Include identity and sequence | Paths, symbols, and owner | Commands, expected observations, and effects | Versioned log, screenshot, or report | NOT_RUN |

| Phase | Required recording |
| --- | --- |
| Launch | Real command, dependencies, version, isolation, and resource ownership |
| Doctor | Usable state, permissions, test data, and check output |
| Drive | Normal and failing user actions, expected state change, and relevant regressions |
| Evidence | Original tool output, screenshot, trace, elapsed time, exit status, or measured result |
| Cleanup | Resources created by the run and location of surviving evidence |
