# Workspaces, DAG and continuity

## Choose the smallest useful separation

Discussion topics and conversation forks separate ideas. Hermes `/branch` copies a conversation. A Git branch separates history. A worktree gives an independent folder. None isolates ports, credentials, external services or shared databases.

- Inspect project rules, repository identity, intended target and base commit, worktree list, branch, uncommitted and untracked changes. Never assume a default branch name or remote. Investigation alone leaves Git untouched.
- Reuse a dedicated branch in its existing available folder. If starting from the default branch or a folder with unrelated work, prepare a separate local branch and worktree at the intended base using project conventions. Do not switch someone else's checkout. Preserve their work without automatic commits, stashes, resets, rebases or cleanup. If the necessary changes are uncommitted in another workspace, resolve their inclusion before proceeding.
- Verify the actual file tools and checks operate in that folder at the intended commit. A session worktree may start from a remote tip. A delegated worktree may use the parent's local commit. A shell directory change alone is insufficient. If required isolation is unavailable, finish analysis and explain what is needed. In a non-Git project use the authorized dedicated folder with one writer. Do not initialize a repository automatically.

## When to use a DAG

Prefer Simple for short tasks, a chain of dependencies, uncertain isolation or high integration overhead. Use a dependency graph when at least two independent deliverables can proceed together and save time. Each requirement has one final owner. Establish shared contracts first, then independent changes, then an integrated check. Omit unnecessary stages.

1. For each work item name the expected result, owner, prerequisites and base revision, allowed changes, forbidden scope, check, evidence and stop condition. Resolve missing criteria, cycles, overlapping writes and shared resources first. Give shared generated files to a single owner.
2. Confirm authority for delegation, additional model cost, parallel writes, local commits and temporary integration. If missing, propose the scope, cost implications and checks together for one decision. Never infer these permissions from branch isolation. Without approval use a single writer when safe. Respect explicit limits and avoid repeated requests for unchanged permission.
3. Only parallel writes need an extra worktree per writer. Verify each actual path and base **before** edits. Hermes isolation may be off or silently fall back to shared storage. If paths coincide, are unknown or lack prerequisite changes, stop concurrent writes. Use one writer in an authorized isolated folder or resolve the blocker first.
4. Limit workers to relevant files, inputs and checks. Collect concise evidence, diff, commit and remaining changes. Verify the branch, path scope, uncommitted files and returned or archived work. A missing folder or completed Kanban card cannot establish integration. Confirm predecessor changes exist in each dependent checkout.
5. Check individual results and the actual combined version in an authorized temporary integration area. Keep conflicts and uncertain baselines visible. Do not rewrite shared history, discard work or automatically publish. Push, PR, target merge and deployment each need permission. Apply the independent review rule to the final result.

## During long runs

Search for symbols, relevant functions and failing cases before reading whole files. Keep short error excerpts while preserving exit codes. Avoid resending raw logs. Prefer available background execution with completion notification for long checks. Associate process identity with the correct folder and revision. Continue independent work, then retrieve the final status. If a notification is missing, inspect the existing process before retrying. Avoid long fixed sleeps and duplicate starts.

Before and after compression reconcile the current request, exclusions, acceptance items, last verified revision, active checks, remaining work and blockers with the conversation and existing task list. Recheck missing details selectively. A summary is never new authority. Do not create progress files without permission. For a multi-turn goal offer a draft via `/hyperfocus goal`. The user reviews and starts Hermes `/goal`. Do not change profiles, models, compression settings, memory providers or approval policy.
