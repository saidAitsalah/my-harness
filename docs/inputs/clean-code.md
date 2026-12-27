# Clean Code Rules

These rules apply to every line of code you write or modify, in every task, whether or not the task mentions them. They are distilled from Robert C. Martin's *Clean Code* (via Lutz Prechelt's summary).

Tags: **[auto]** = also enforced by a hook or linter, so a violation will be sent back to you. **[review]** = judgment call, checked by the `clean-code-reviewer` agent.

Numeric thresholds marked *(default)* are this project's defaults, not from the book. Tune them in this file.

## Mindset

- Code is read far more often than it is written. Optimize for the reader.
- Nobody writes clean code in one pass. Draft it, then refactor until it is clean. Refactoring is part of the task, not a follow-up.
- Leave every file you touch cleaner than you found it. Keep cleanups inside files you are already changing. No unrelated sweeping rewrites *(default)*.
- Bad code compounds: every shortcut slows all later work. Do not let the rot start.

## Names [review]

- Use meaningful, intention-revealing, pronounceable names. A reader should not need a comment to learn what a name means.
- Avoid disinformation: no names that look like something else, no near-identical names that differ in a subtle way, no puns.
- Larger scope means longer name. Loop indexes may be short; module-level names must be searchable.
- Classes and types are noun phrases. Functions and methods are verb phrases.
- One word per concept, used consistently across the codebase (not `fetch`, `get` and `retrieve` for the same idea).
- Use domain terms for domain concepts and technical terms for technical ones.
- If a name is bad, rename it everywhere, including all uses. Do not tolerate it.

## Functions [review]

- Functions are small and do exactly one thing. *(default: aim for ≤ 20 lines)*
- Every statement in a function sits exactly one level of abstraction below the function's name. If you could describe a block as a meaningful step, extract it.
- Avoid nested control structures, switch statements and long if/else-if chains. Prefer extraction, polymorphism or lookup tables.
- Order functions depth-first so the file reads top to bottom: callers above the functions they call.
- Keep parameters few. *(default: ≤ 3; ruff fails above 6)* Reduce them by introducing a helper type, or turning arguments into fields. A signature pinned by the approved spec or plan wins: implement it as specified and flag the tension instead of changing it silently.
- No surprising side effects. A function does what its name says and nothing hidden.
- No duplication. Extract it the second time you see it, not the fifth.

## Comments [review]

- A comment compensates for a failure to express yourself in code. Try renaming or extracting first.
- Good comments: legal headers, explanation of intent, warning of consequences, TODO, emphasis on something easy to miss, public API docs.
- Bad comments, never write them: restating the code, misleading or stale comments, changelogs, attributions and by-lines, banners, closing-brace comments, commented-out code, noise, comments on non-public API that only paper over unclear code.
- Delete commented-out code. Version control remembers it.

## Formatting [auto]

- Use the project's formatter. Never hand-format against it. Style is team-wide, not personal.
- Files are small. *(~200 lines is fine; the edit hook blocks files over 300 lines, except an existing long file that did not grow)*
- Lines stay short. *(80 to 120 columns, project formatter decides)*
- Read like a newspaper: heading and important things first, details later.
- Separate unrelated things with a blank line. Keep related things together with no blank lines between. Keep related code vertically close; callees below callers.

## Objects and data [review]

- Decide deliberately what to hide. Hide what is likely to change. Plain data structures are fine where there is no behavior.
- Law of Demeter: call methods only on your own class, objects you created, your parameters and your fields. Do not chain through the internals of returned objects (`a.getB().getC().do()`).

## Error handling [review]

- Use exceptions or the language's idiomatic error type, never return codes. Error handling must not bury the main logic.
- Treat try/catch like a transaction: leave state consistent whatever happens.
- Errors carry intent, context and type. Classify them by how the caller will handle them.
- Do not return null and do not accept null as an argument. Use exceptions, optionals or a null-object instead.
- Wrap third-party APIs so their errors map to yours.

## Boundaries [review]

- Do not pass third-party objects widely through your code. Wrap them behind your own interface at the edge.
- When adopting a third-party library, pin down the behavior you rely on with a small learning test.

## Classes and modules [review]

- Small, with a single responsibility (one reason to change). If describing a class takes the word "and", split it.
- Order inside a class: constants, then fields, then methods. Public before private; a private method used once sits right after its caller.
- Keep fields and helpers private unless tests truly need wider access.
- High cohesion: methods should use most of the class's fields. If a few fields serve a few methods, split the class.
- Open/closed: extend by adding code, not by editing stable code.
- Dependency inversion: depend on abstractions. Pass concrete services in as parameters (constructor injection). Do not hard-code them.

## Systems [review]

- Separate construction from use. Build dependencies at the application's start (factories, dependency injection), and keep business logic free of wiring.
- Keep cross-cutting concerns (logging, transactions, security) out of business logic.
- Keep the domain core free of framework and persistence details so technology can change.
- Use the simplest thing that can work.

## Tests: TDD is the default workflow [review]

- Every behavior change comes with automated tests in the same change. Tests are production code and are kept as clean as the code.
- Red, green, refactor:
  1. Write a failing test before production code.
  2. Write only enough test to fail.
  3. Write only enough production code to pass.
- One concept per test. Test names state the behavior.
- F.I.R.S.T.: Fast, Independent, Repeatable, Self-validating, Timely.
- Tests must pass before you say a task is done. [auto: Stop gate]

## Simple design (Kent Beck's four rules, in priority order) [review]

1. Runs all the tests.
2. Contains no duplication.
3. Expresses the programmer's intent.
4. Minimizes the number of classes and methods. Do not over-apply SRP or abstract for its own sake.

## Concurrency (only when the code is concurrent) [review]

- Keep concurrency management separate from business logic (SRP).
- Limit shared mutable data. Prefer copies and message passing.
- Keep locked sections small. Know your library's thread-safe and non-thread-safe types.
- Plan graceful shutdown. Test with varied thread counts and timing; get non-threaded code correct first.

## Before you report a task as done

1. Reread your diff as a stranger would. Fix names, long functions, duplication, dead code and stale comments.
2. Run the project's tests and linter and show they pass.
3. For non-trivial changes, run the `clean-code-reviewer` agent on the diff and address what it finds.
4. If you knowingly leave a violation, say so explicitly and why. Never hide one.
