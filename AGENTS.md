# Repository Instructions

## Scope

These instructions apply only to this repository.

## Required workflow

1. Inspect the relevant existing implementation before editing.
2. Make the smallest change that satisfies the requirement.
3. Add or update tests for behavior changes.
4. Run focused verification first, then the full repository checks.
5. Report anything that could not be verified.

## Repository commands

The only project here is `suno-browser-agent` (Python, src-layout). Sources live
in `suno-browser-agent/src/suno_browser_agent`; run the commands below from
`suno-browser-agent`.

- Install: `pip install -e ".[dev]"`. Not required for tests — `conftest.py`
  puts `src/` on the import path.
- Build: `python -m pip wheel --no-deps -w dist .` (wheel must contain exactly
  one top-level name, `suno_browser_agent`).
- Test: `python -m pytest -q`
- Lint: none configured.
- Full verification: run `python -m pytest -q`, then smoke-test the CLI with
  `python main.py version` and `python main.py doctor`. Tests that touch a real
  browser or the real Suno account are opt-in and must never be run
  automatically: they need `RUN_BROWSER_IT=1` and `RUN_SUNO_E2E=1`
  respectively, and the Suno ones spend the user's credits.

## Commit messages

Follow the template in `.gitmessage.txt` at the repository root:

- Format: `<type>(<scope>): <subject>`. The type is a required lowercase
  English keyword from the list in `.gitmessage.txt`
  (feat, fix, style, refactor, chore, add, remove, move, comment, perf,
  test, docs, design, revert). The scope is optional.
- Write the subject and body in Korean. The only exception is the very
  first commit of a repository, which is "Initial commit".
- Subject: at most 50 characters, present tense, no trailing period,
  simple and clear.
- Body (optional): at most 72 characters per line; explain why and for
  what purpose the change was made.
- Footer (optional): issue references such as `resolve: #99`,
  `ref: #122`, `related to: #30, #50`.

## Rules

- Do not modify files outside this repository.
- Do not add production dependencies without explicit approval.
- Do not edit generated files directly.
- Never commit credentials, access tokens, or connection strings.
