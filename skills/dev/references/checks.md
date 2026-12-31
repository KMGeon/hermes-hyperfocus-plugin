# Verification against the actual result

For each requested outcome establish the failing or missing behavior, expected observation and smallest reliable check. Use the project's documented checks and inspect what a script really runs. Preserve user limits. Use disposable data, mocks for external side effects and authorized environments. Never use live customer data, spend money, send messages or touch production to prove a local fix.

## Collect evidence

- Record the repository, working directory, branch, commit, relevant local and untracked changes, and configuration. Identical commits can have different working files.
- Reproduce first. Confirm a failure for the expected reason. A missing dependency or unrelated error cannot demonstrate the bug.
- After the final change run focused regression and normal-path checks, then applicable project checks. Distinguish tests, type checks, lint, builds and actual UI interactions. Reuse valid evidence for unchanged code. Restart affected checks if a change lands during or after the run.
- Treat formatters, snapshot updates and scripts using auto-fix as edits. Inspect what changed and recheck the resulting files. If user limits prevent a required check, identify the gap and hold any action requiring it.
- Capture real exit status, test counts, failures and scope. Preserve the exit status when filtering output. Inspect the failure and a small context window first. Retrieve more only to answer a specific question.

## Interpret results

| Observation | Decision |
| --- | --- |
| Finished, expected cases ran on the final version, no failures | Report only that scope as passed |
| Started, timed out, truncated output, zero tests, missing exit status or pipeline masking failures | Unconfirmed. Retrieve the final result or rerun safely |
| Same nonzero status before and after | Compare failing test identities, errors and inputs on an isolated baseline. New failures are regressions until explained. Existing failures still prevent an all-green claim |
| Stale success after an edit, different checkout or merged changes | Verify the version being delivered |
| Worker says done | Check returned diff and receipts, including effective command, scope, worktree and version. A summary alone is a delegated claim |

Hermes `checks.runs` may omit custom scripts or background tests. Even `passed` and `current` together need a scope check. Use trustworthy CI evidence for the same revision or directly run the missing safe checks. A Hyperfocus exit-code observation cannot certify correctness.

## Report

Give the verified behavior, relevant check names and results, then unresolved failures, skipped checks and their reasons. Distinguish observed facts from inferences. Do not claim end-to-end behavior from a narrower check or production success from local results.
