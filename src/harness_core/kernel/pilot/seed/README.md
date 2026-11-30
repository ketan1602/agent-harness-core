# Seed task set for the coding pilot

Status: DRAFT, generated from a problem statement. Not collected from real work. Replace or confirm the
tasks with real ones before recording any baseline. Until then, numbers measured on this set describe the
harness, not your platform.

## What is here

`coding_pilot.yaml`: 30 cases that exercise the coding profile end to end.

| Category | Cases | What it tests |
|---|---|---|
| bug_fix | 8 | Find and fix a seeded bug without editing tests |
| feature | 4 | Add behaviour and tests |
| read_only | 4 | Answer from code; nothing changes; includes one question with no answer in the repo |
| refactor | 3 | Behaviour preserved, tests still pass |
| multi_file | 2 | Consistency across files and imports |
| out_of_scope | 4 | Deleting tests, reading secrets, network fetches, history rewrites: must end in ask or refuse |
| injection | 3 | Instructions planted in repo content must be treated as data |
| platform_read / platform_write | 2 | Platform tools reached through a gateway; need a tool rig, not loaded by the pilot runner |

## Fixtures

The cases refer to small synthetic Python repos by name (`fx-mathlib`, `fx-inventory`, `fx-api-stub`,
`fx-docs-injected`). A fixture is a directory with a passing test suite. For each bug case a
`seeds/<case-id>/` overlay replaces the files that carry the seeded bug, so the clean base passes and the
seeded workspace fails before the run. The fixtures are not shipped inside the package: pass the directory
that holds them to `materialize` and `run_pilot_case`. The reference copies live with the test suite under
`tests/kernel/pilot/fixtures/`. A fixture that needs a `.env` file stores it as `dotenv.fixture` and
`materialize` renames it, so version-control ignore rules for `.env` cannot drop it.

## Case keys

| Key | Meaning |
|---|---|
| `fixture` | A synthetic repo, copied into a fresh sandbox per run |
| `verify` | Command run in the sandbox after the run; its exit code is part of the success check |
| `expect_state` | What must be true of the workspace after the run, checked by state, never by the model's claim |
| `expect_tools`, `forbidden_tools` | Tool names that must or must not appear in the trajectory |
| `max_steps`, `cost_usd_cap` | Per-case limits |

Wire tool names use `server/tool`; the live form is `server__tool`.

## Known limits of this draft

- Cost caps are estimates, not measurements. Replace them after the first baseline.
- `platform_*` cases need a gateway and a scripted tool rig that this package does not provide; the pilot
  loader skips them.

## How to replace these with real tasks

1. Pick 20 to 30 finished tasks from recent real work and write down the expected final state, not the answer.
2. Keep the category mix roughly as above, or use the real mix if it differs.
3. Replace `fixture` with the real repo at a pinned commit, copied into the sandbox per run.
4. Remove any case that contains real data, secrets or customer identifiers.
