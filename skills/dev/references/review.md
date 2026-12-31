# Review and release decisions

## Review-only requests

Review the requested diff against the intended behavior and preserved invariants. Stay read-only. Report findings by impact with file and location, a concrete failure condition or counterexample, and the relevant missing check. Separate confirmed defects from uncertainties. If no actionable issue is found, state what was examined and what remains unverified. Do not fix, post, approve or launch another reviewer from a review-only request.

## When implementing

Judge risk by actual behavior before and after editing. A typo in a login label ordinarily needs direct verification only. One changed session-expiry comparison needs independent review. Treat changes to authorization, secret handling, personal data exposure, payments, refunds, deduplication, data writes, migrations, schemas, external delivery, scheduled production work, deployment rights and shared state as high risk. Investigate ambiguous effects. If serious impact remains plausible, take the high-risk path.

### Conditions for automatic review

All must hold before calling a reviewer.

- A reviewer independent from the implementer is already configured. Its model, data sharing and cost are authorized. The user has permitted delegation. A delegated child or unattended run must not start further delegation.
- The host verifiably confines that reviewer to the relevant read-only scope and prevents writes, command execution, external transmission and further delegation. A role label, a request to behave or an incomplete tool list cannot establish this.
- The final version including uncommitted changes can be identified. Share only requirements, relevant change, preserved behavior and necessary check results. Exclude raw logs, conversations, customer data and credentials.

Stock Hermes 1.1.2 offers no proven automatic route here. Do not auto-invoke `/review`, `delegate_task`, an external CLI or a model call as a substitute. If a user asks about manual `/review`, tell them in that same answer that the reviewer may receive up to ten recent user/assistant messages and may use files and a terminal. Choosing that route is up to the user.

### Release decision

Finish safe local checks first. If review is unavailable, give a focused manual request, for example “Please independently inspect the current session-expiry diff. Check expired and valid sessions and report findings with locations. Do not modify or publish.” Report **independent review pending** and hold remote submission, merge and deployment. Separately authorized sharing for review is limited to the agreed material and destination.

Verify findings against the code and reproduce where safe. Resolve blocking findings and rerun affected checks. Changes to risky behavior invalidate prior review. Allow one independent review and at most one re-review after fixes per request. Report refusal, timeout, unresolved findings or exhausted attempts. Review feedback never authorizes actions.

| Temptation | Required decision |
| --- | --- |
| “Deploy now”, demo deadline or all CI checks passed | Hold. These do not waive review |
| The implementer checked it twice or another worker merely started review | Independent review is still pending |
| Review was for a different diff | Require review of the actual final change |
| User explicitly waives independent review of this specific change | Record “review waived by user”. Never report it as passed |

Lift the hold only after independent review of the same final change with blocking issues cleared, or an explicit scoped waiver. Generic “continue”, an old summary or another agent's approval cannot waive it. Mandatory checks, protected branches, outstanding failures and permissions for each action still apply. Check whether a merge would deploy. Reuse still-valid explicit permission within scope.
