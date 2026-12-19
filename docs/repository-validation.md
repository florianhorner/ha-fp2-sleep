# Repository Validation

This reference and operations guide is for SleepRadar contributors and
maintainers. It explains what the repository validator checks, how the local
Conductor run relates to CI, and how to change a gate without letting those
surfaces drift.

For setup and the exact pre-PR command sequence, start with
[Contributing](../CONTRIBUTING.md).

## Quick Reference

The validator requires Python 3.11 or newer.

| Command | Purpose | Success output |
| --- | --- | --- |
| `python3 scripts/validate_repository.py` | Validate the current repository state. Stops at the first failure. | `SleepRadar package validation OK` |
| `python3 scripts/validate_repository.py --self-test` | Exercise positive fixtures and deliberate mutations that prove validator guards still fail closed. Reports all failures together. | `SleepRadar validator self-test OK` |
| `python3 tests/test_validate_repository_cli.py` | Test validator CLI behavior, ambient-env isolation, and Conductor setup fallback. | `OK` (on stderr) |
| `python3 tests/test_ha_app_docs_lint.py` | Check the docs lint action’s option handling, workspace boundaries and default scan. | `OK` (on stderr) |
| `python3 tests/test_runtime_dependencies.py` | Check installed versions, strict pin guards, Aqara RSA login encryption, and real MQTT packets with an offline socket-pair broker. | `OK` (on stderr) |
| `python3 scripts/validate_repository.py --help` | Show the command-line interface without running validation. | Usage text |

`--self-test` replaces normal repository validation; it does not include it.
Run normal mode, self-test mode, and the CLI tests separately. Unknown options
and abbreviations such as `--self` exit with status 2 instead of silently
selecting a mode.

The ordered pre-PR sequence lives in
[Contributing](../CONTRIBUTING.md#local-setup). Its shared validation block is
a manually maintained mirror of the machine-readable gate list, so it is not
duplicated here.

## What the Validator Checks

`scripts/validate_repository.py` is a policy checker, not an umbrella test
runner. Normal mode covers these domains:

| Domain | Guarded contract |
| --- | --- |
| Dependencies and Dockerfile | Runtime and CI requirement files contain the exact pinned packages; the Dockerfile copies the runtime requirements before installing them and does not inline those package names. |
| CI and Conductor policy | Required CI jobs, read-only permissions, SHA-pinned actions, Python versions, named steps, command shapes, and the ordered Conductor gate chain remain intact. |
| Repository and media hygiene | The prospective commit surface excludes generated `.gstack` state, `.DS_Store`, video renders, snapshots, and verification receipts; published GIF/MP4 files stay paired and have at least one corresponding path under `videos/<stem>/` on that surface. |
| Privacy, YAML, and assets | `.env` files and known private strings are rejected, required YAML parses, and the public favicon remains byte-identical to its canonical SVG without external content. |
| App configuration and startup | Required configuration keys, blank credential defaults, schema parity, the canonical MQTT node ID, the app changelog, and interruptible startup-failure cooldown behavior remain consistent. |
| Aqara regions and failure messages | Every `AREAS` row (server, app ID and key) matches a pinned fingerprint, so an edit fails until its fingerprint is updated, which is the prompt to check the row against its live host. Failure messages read what happened, then what to do, then the technical details, and Aqara's own text reaches them as one line of plain text. The notification adds no instruction of its own, and the messages the app can send match the entries under README "Login Fails" one to one. |
| Examples | Optional YAML uses placeholders for foreign entity IDs while the intentionally pre-wired SleepRadar files keep only canonical entities. |
| MQTT discovery and card entities | The app publishes the expected five discovery entities, includes `force_update: true`, avoids local naming, and stays aligned with card defaults and Recorder examples. |
| Sleep semantics | Phase labels stay synchronized across the card, README, sleep template, and dashboard; in-bed sets align between the card and template, asleep codes remain constrained in the template, and Recorder entity IDs stay canonical. |

Runtime dependency updates must change `aqara_fp2_sleep/requirements.txt` and
`EXPECTED_RUNTIME_REQUIREMENTS` together. Keep the independent exact allowlist:
deriving it from the requirements file would allow unreviewed dependency drift.
The runtime test runs in a separate process with installed dependencies. It
checks the real Aqara public key, decrypts synthetic login ciphertext to verify
the UTF-8/MD5/PKCS#1 v1.5 path, and checks MQTT VERSION2 construction, TLS
configuration, CONNECT credentials/will, QoS/retain flags, PUBACKs, and shutdown.
Its socket pair is a scripted protocol peer, not a complete MQTT broker; it
proves neither Aqara acceptance nor a production TLS handshake. HTTP and
external socket creation are blocked. CI runs this under Python 3.12; repeat it
under Python 3.13 for the add-on runtime. The Docker build remains separate.

The validator imports the poller with local dependency stubs to inspect MQTT
payloads and failure messages. It does not connect to Aqara, MQTT, or Home
Assistant.

## Validation Lanes

| Lane | What it runs | What it does not prove |
| --- | --- | --- |
| Conductor shared run | The ordered shared validation chain against the current workspace. Local `git diff --check` inspects unstaged changes to tracked files. | Whitespace errors in staged-only or untracked files, dependency auditing, Gitleaks scanning, Docker image construction, a running app, or Home Assistant behavior. |
| CI `validate` | The same shared gates under Python 3.12. Its whitespace step compares the committed base-to-head range when the base commit is available. | The separate `security` and `docker-build` jobs. |
| CI `security` | Runtime dependency audit, pinned and checksum-verified Gitleaks installation, scanner controls, and a current-tree secret scan. | Git-history scanning, Docker construction, or runtime behavior. |
| CI `docker-build` | Builds the app image with `BUILD_VERSION=ci`. | Starting the image, contacting external services, or changing Home Assistant. |

A green Conductor run means the shared `validate` lane passed locally. It does
not mean the full CI pipeline passed. Likewise, the repository validator
checks that external-tool steps are defined correctly; it does not itself run
yamllint, Node, the GIF validators, `pip-audit`, Gitleaks, Docker, or
production GIF/video rendering.

The shared `.conductor/settings.toml` file is repository configuration.
Conductor reflects changes to that shared configuration after they are merged
to the remote default branch. The validator can still inspect the version in a
feature workspace, and its run command can be executed there for pre-merge
proof.

## Sources of Truth and Synchronization

`CONDUCTOR_GATES` in `scripts/validate_repository.py` is the machine source for
the shared lane. Each entry owns the local command used by Conductor.
Non-whitespace entries also own:

- the matching CI `validate` step name;
- the purpose enforced by the validator.

CI's whitespace step is a special case because it normally checks a committed
base-to-head range instead of the local working-tree form.

`CI_KNOWN_RUN_STEPS` is the companion machine source for CI job structure: it
maps each known job (`validate`, `security`, `docker-build`) to the named
`run:` steps that job may contain, and `CI_JOB_NAMES` is derived from its keys.
Every per-job check iterates that mapping, so documenting a job there is what
brings it under the duplicate-name, SHA-pin, and unknown-step scans.

The validator derives fully anchored CI command patterns from the named
entries. Patterns allow only horizontal whitespace between tokens, so a step
cannot satisfy its guard by splitting one gate across lines, which the shell
would run as several commands. It also:

- requires each named runnable gate;
- rejects an undocumented top-level job — every check inspects jobs by name, so
  an unlisted job (say `jobs.deploy`) would otherwise run entirely unreviewed
  with its own unpinned actions and unvalidated steps;
- rejects an unknown named runnable step in any known job;
- rejects a duplicate step name within any job (named-step lookups only ever
  inspect the first match, so a duplicate could otherwise smuggle an
  unvalidated step past every check keyed on that name);
- rejects an unquoted `run:` scalar, because YAML types `on` and `123` as
  bool/int while GitHub Actions still executes them, which would skip every
  run-step check.

The validator strips full-line comments before checking three scripts.
`Check whitespace` requires both diff commands. `Self-test repo config detects
and excludes correctly` checks that each control is in place before its scan.
`Scan current tree for secrets` requires the poller test followed by the tree
scan. Some other checks still match raw script text. The remaining work is
tracked in [TODOs](../TODOS.md#extend-comment-stripped-matching-to-the-remaining-content-checked-ci-steps).

Coverage is deliberately incomplete in known ways. It does not enforce CI gate
order; it accepts additional SHA-pinned `uses:` steps without inspecting their
inputs; and it does not check step- or job-level execution-control properties or
per-job `permissions:` overrides. Treat a green validator run as evidence that
the documented gates are present and correctly shaped, not as proof that every
step executes or that a job holds no broader grant than intended. The open items
are tracked in
[TODOs](../TODOS.md#ci-workflow-validator-hardening). Separately, it requires Conductor to expose
exactly one run command with the same gates in the same order. Unrecognized
`scripts.run` shapes fail closed rather than being skipped, and a run entry
carrying `args`, `options`, or `available_in` is rejected because those change
what Conductor actually executes. Real TOML parsing prevents gate text in
comments or unrelated strings from satisfying the Conductor check.

The policy validator pins only `scripts.run`; sibling `[scripts]` keys,
including `setup`, are not pinned. The CLI regression suite separately tests
setup fallback behavior in isolated venvs without network access. Extending
the policy pin to sibling keys is tracked in
[TODOs](../TODOS.md#extend-step-validation-to-uses-steps-and-scriptssetup).

Three human-facing mirrors are not parsed into the machine contract:

- the command sequence in [Contributing](../CONTRIBUTING.md);
- the proof checklist in the
  [pull request template](../.github/PULL_REQUEST_TEMPLATE.md);
- this reference.

Update those mirrors in the same change whenever a gate or responsibility
changes. Do not describe them as mechanically synchronized.

## Changing a Gate

1. Decide which lane owns the check.
   - Put checks needed in every shared Conductor/CI validation run in
     `CONDUCTOR_GATES`.
   - Keep dependency auditing, secret scanning, and Docker-only checks in their
     dedicated CI jobs unless they are intentionally becoming shared gates.
2. For a shared gate, update `CONDUCTOR_GATES`, its exact named CI step, and the
   single Conductor run chain together. CI step names are contract keys.
3. Update the exact command in Contributing and the pull request proof
   checklist.
4. Update this reference if the check's purpose, ownership, or failure mode
   changed.
5. Add a positive control and a mutation or CLI regression that fails when the
   invariant is broken.
6. Run normal validation, validator self-test, CLI tests, and the complete
   shared pre-PR chain.
7. Run the relevant CI-only security or Docker proof locally when the tool is
   available. Otherwise, disclose the omission in the PR proof and rely on CI
   for that lane.

## Security Checks

The repository uses several independent layers:

- The validator's privacy scan rejects `.env` files and known private URLs,
  paths, subject IDs, entity names, email addresses, and token shapes in
  authored text.
- Prospective-path validation checks tracked files plus non-ignored new files.
  Generated `.gstack/` paths must never enter that surface.
- Shared `.config/` tooling, `.conductor/settings.toml`, and intentional
  `.impeccable/config.json` exceptions remain versioned and scanned. The exact
  local-only paths `.conductor/settings.local.toml` and
  `.impeccable/hook.cache.json` are ignored and excluded from authored-text
  scanning. Prospective-path validation runs first and rejects either file if
  force-added; ignoring them does not authorize tracking them.
- Gitleaks keeps its default rules and checks quoted app ID and key
  assignments. Only exact public constant lines in
  `aqara_fp2_sleep/aqara_fp2_sleep_poller.py` qualify for the Aqara exception.
  The exception applies to the app and generic key detectors. Scoping by
  detector keeps the scanner from skipping the entire file. The video
  validators have their own path and line checks.
- A separate path allowlist covers generated `.gstack/**.{log,jsonl,json}`
  files. Arbitrary `.env`, `.pem`, `.key`, and `.txt` files under `.gstack/`
  remain scannable.
- CI first proves the default scanner detects a planted `api_key`. A second
  control loads the repository config and proves that the same shape fails in
  a normal path while the named generated `.gstack` JSON file is excluded.
  The security job then runs `python3 tests/test_gitleaks_config.py`. It
  checks all regional constants, altered values, extra text on either side
  and assignments in a different path.
- `gitleaks dir` scans the current tree, not Git history, and does not rely on
  `.gitignore`. Run it from the repository root with `.` as the target so
  the repository-relative paths match the poller and generated state.
- Local Gitleaks must match the pinned `GITLEAKS_VERSION`. `.gitleaks.toml`
  uses the top-level `[[allowlists]]` array form, and older builds ignore
  unknown config keys instead of failing, which drops every exception and
  reports the public Aqara constants as leaks.
- `pip-audit` checks the runtime requirements only. CI installs the audit tool
  separately because it is not a project dependency.

Do not broaden a path allowlist to silence one local false positive. Narrow the
rule to the generated file shape and keep a positive detection control.

## Self-Test Design and Limits

The validator self-test uses current repository fixtures and in-memory
mutations. It verifies real inputs pass, then changes one invariant at a time
and requires `ValidationError`. It aggregates failures so one broken guard
does not hide the next: fixture builders that parse the real `ci.yml` and
`.conductor/settings.toml` record an unavailable fixture and skip the
mutations that depend on it, instead of raising and discarding the report.

Guards must be reachable from an injected fixture to be covered. The
workflow-level `permissions` grant moved into `validate_workflow_permissions()`,
and required-job presence moved from `workflow_jobs()` into
`validate_workflow()`, so both are now reachable from a mutated fixture. A guard
with no possible `expect_fail` case can decay without the drift check noticing.

The poller behavior test replaces MQTT, Aqara, logging, and sleep dependencies;
it makes no network call. Self-test coverage is intentionally separate from
normal validation and does not claim a mutation for every normal-mode branch.
Known lower-priority GIF-related gaps remain tracked in
[TODOs](../TODOS.md#gif-pipeline-hardening).

## Troubleshooting

### The validator requires Python 3.11 or newer

Check the interpreter inside the active environment:

```bash
python3 --version
```

Recreate an old venv with Python 3.11 or newer, then reinstall
`requirements-ci.txt`. CI pins Python 3.12. The shared Conductor setup tries
Python 3.12, 3.13, 3.11, 3.14, then bare `python3` — the last fallback covers
machines that expose a modern interpreter under no versioned name. Candidates
older than 3.11 are skipped before creating a venv. Each attempt clears `.venv`
so a failed attempt cannot leave stale interpreter links behind; setup accepts
a candidate only when `.venv/bin/python` runs Python 3.11+ and imports pip.
Rerunning setup replaces the workspace venv and reinstalls the CI requirements.

### A Conductor gate is missing, unexpected, or out of order

Treat the first Conductor-chain error as the synchronization list. Update
`CONDUCTOR_GATES`, the named CI step, `.conductor/settings.toml`,
Contributing, the pull request template, and `docs/repository-validation.md`
in one change. Run the failing command directly, then rerun the full chain.
Review CI order manually — the validator does not enforce it, though a
duplicate step name within a job is now rejected automatically.

### Validation reports an unexpected MQTT node or device name

The validator imports the poller, whose defaults can be changed by ambient
`MQTT_NODE_ID` and `DEVICE_NAME` variables. Clear them before validating the
repository defaults:

```bash
unset MQTT_NODE_ID DEVICE_NAME
python3 scripts/validate_repository.py
```

`tests/test_validate_repository_cli.py` strips both variables from the
subprocess environment, so it stays hermetic regardless of the shell it runs
in. Direct validator runs still read them.

### A Gitleaks control prints a detected secret

Detection of the deliberately planted value is the expected positive control.
The positive-control step fails if Gitleaks does not detect that value. The
final current-tree scan must still report no leaks.

If generated `.gstack` state triggers a finding, first confirm the file is a
generated `.log`, `.jsonl`, or `.json` file. Other extensions are
intentionally scanned. Do not add a directory-wide exception.

### Conductor is green but CI fails

Check which CI lane failed. Security and Docker are outside the shared
Conductor run. If the failure is whitespace-only, remember that Conductor
checks only unstaged tracked-file changes while CI normally checks the
committed base-to-head range.

### A shared settings change is not visible in Conductor

Shared repository settings are picked up after the change reaches the remote
default branch. A feature-workspace edit is valid pre-merge input for the
validator, but it does not update the shared project configuration by itself.

## Related

- [Validator source](../scripts/validate_repository.py)
- [Contributing](../CONTRIBUTING.md)
- [CI workflow](../.github/workflows/ci.yml)
- [Conductor settings](../.conductor/settings.toml)
- [Gitleaks configuration](../.gitleaks.toml)
- [Pull request template](../.github/PULL_REQUEST_TEMPLATE.md)
- [Security policy](../SECURITY.md)
- [Quiet Proof Loops validation](../videos/README.md#validate)
