# Choosing the change

## Brainstorming

Use when there are competing outcomes, an unclear requirement or a request to explore. A request to discuss ends with the recommendation. Do not create branches or start implementation just because a topic is settled.

1. Separate topics. For each, identify current behavior, desired outcome, constraints, exclusions and an observable acceptance check. Distinguish already working, partly implemented, missing and deferred with evidence. Preserve decisions already made and leave deferred ideas out of the patch.
2. Look up the relevant interfaces, existing convention and tests before asking. Stay within the requested repositories. A path in a pasted report does not authorize opening it. Do not save the conversation or private examples to project files.
3. Compare viable options against the same criteria, including compatibility, data changes, maintenance cost and how to verify. Give a recommendation and its tradeoff. Ask one question at a time only for a consequential unresolved choice. For example, granting project access on invitation versus acceptance changes authorization. Resolve that choice before implementing it.
4. Summarize the chosen behavior, protected behavior and checks. If implementation was requested and the choice is settled, proceed. Select Simple for a single owner or dependent steps. Consider the DAG procedure in `references/long-work.md` for genuinely independent work. Design completion says nothing about implementation status.

## Diagnosing a failure

Follow the smallest failing input through the relevant boundary. Check current state, nearby working cases, recent related changes and the first meaningful error. Distinguish a bad fixture or missing service from a product failure. Write a hypothesis with a predicted observation, change one variable and check. If it fails, revise the hypothesis before editing more code. When reproduction is unavailable give the attempted conditions and the missing evidence.

Use a small safe regression test when possible. Keep interfaces, error behavior, existing edits and unrelated formatting stable. Never remove a check to turn a failure green. If an error recurs, encode it in a focused regression test or a project-standard check. New dependencies, network services or paid calls require an approved scope.

## Example

A search form crashes on empty input. Reproduce by pressing Enter in an empty form. Confirm that a normal query works first. Find the empty-result assumption, fix that boundary, then check both cases with the same input method. Disabling search entirely would also prevent the crash but fails the normal query case. A passing function test leaves browser behavior unverified until the interaction is tested.
