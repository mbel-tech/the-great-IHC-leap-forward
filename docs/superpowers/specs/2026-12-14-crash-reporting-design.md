# Crash and bug reports, sent back with consent, triaged by Claude

Date: 2026-12-14. Status: design for review.

## Intent

When the app or one of its stages crashes or fails with a bug on someone's
computer, the maintainer should hear about it without the user having to
write an email, and an AI coding agent (Claude, working in the maintainer's
cloud project with GitHub access) should pick each report up, sort it, try to
reproduce it with a test, and open a draft fix pull request for the
maintainer to review.

Why: today a crash on a user's machine leaves a log on that machine and
nothing else. A real case: at a workshop a student's Windows laptop died in
stage 04o with `0xC0000005` (memory access violation) after one section, with
the slides in a OneDrive folder. Nothing came back, so the root cause was
never confirmed. Users include students at workshops on their own laptops.

## Goals

- Python exceptions (main thread, worker threads, in-process stages) and
  native crashes (a stage child process dying, the window process dying) are
  turned into a structured report.
- The user sees exactly what would be sent and decides: Send, Don't send,
  Save to file.
- Sent reports become issues in a **private** GitHub repository, through the
  existing relay (`relay/`), deduplicated by fingerprint.
- A scheduled Claude routine triages new issues and opens draft PRs on the
  public repo; it never merges.

## Non-goals

- Usage analytics or telemetry of any kind. Only failures are reported.
- Automatic sending without the user seeing the report (an opt-in "always
  send" checkbox is allowed, see Consent).
- Reproducing Windows-only native crashes in the cloud. For those the
  outcome is better diagnostics or hardening, not necessarily a fix.

## Anti-goals (a failure even if it works)

- A report that contains study data, slide or file names, subject/animal
  IDs, user names or folder paths. File names in this domain encode subject
  IDs, so any file name is study data.
- Any GitHub write token shipped inside the installer or the public source.
- Anything that changes study folders, study configs or results. Studies
  already started must behave exactly as before.
- A modal dialog that turns a crash into a hang (e.g. under `--self-test`
  or headless runs, where nobody can click).
- Public PRs or commits that quote report content.

## Constraints

- Repo is public; installers (Windows, Mac) come from GitHub releases.
- Users are often in the EU: lawful basis is consent, and the report holds no
  personal data by design. No install ID, no IP logging.
- The relay runs on a free host (Render free plan sleeps, ~1 min cold start).
- The maintainer is a scientist: one-time setup steps must be written out
  step by step, as in `relay/README.md`.
- Repo and docs stay generic: no mention of any particular study.

## Approaches considered

1. **Relay to a private repo's issues (chosen by the maintainer).** App POSTs
   JSON to a new `/report` endpoint on the relay; the relay holds a
   fine-grained GitHub token with Issues read/write on one private repo only.
   Automatic, private, no GitHub account needed for users, reuses existing
   infrastructure. Cost: one-time token and repo setup, a public endpoint to
   protect.
2. Prefilled public GitHub issue opened in the browser. No server, but users
   need a GitHub account, URLs cap at ~8 KB, and the issue is public, so a
   student could paste an animal ID into a permanent public page.
3. Save a report file for the user to email. Nothing online, but nothing
   reaches the maintainer or Claude automatically.

Hosted crash services (Sentry etc.) were dropped: by default they capture
local variables, host names and paths, and add a second vendor and token.

## Design

### 1. Capture (app side, no network)

- `faulthandler` in stage children: set `PYTHONFAULTHANDLER=1` in
  `child_env` in `app/supervise.py` `run_child`. Child stderr is already
  merged into the lines the supervisor reads, so the dump arrives with the
  stage output. When a child ends abnormally (`describe_exit` path in
  `_tail`), collect the faulthandler block plus the exit code and description
  into a pending report.
- `faulthandler.enable(file=...)` in the window process on a file kept open
  in the crash-log folder (`app/crash_log.py`); `sys.stderr` is `None` in
  windowed builds. On the next start, a non-empty file means the app died
  last time: build a report from it and offer it.
- `threading.excepthook` routed to the same report path as `sys.excepthook`
  (`_report` in `app/__main__.py`). The app starts threads in about 13
  places; today their exceptions vanish in a windowed build.
  `sys.unraisablehook` writes to the crash log only (no report): Qt objects
  deleted at shutdown raise these in bulk. *(Changed after review.)*
- In-process stage failures that end in a Python traceback (runner) also
  produce a pending report, offered from the log drawer via a "Report this
  problem" action on the failed stage.
- Stage children (every stage `CHILD_READERS` sends to `supervise.run_child`,
  04o included) catch their own Python exceptions and exit 1, which the
  supervisor counts as a normal exit. So the child builds its own structured
  report from the live exception (same allow-list builder, never by parsing
  printed text) and writes it to the pending-reports folder tagged with the
  stage id and run start time. When the stage ends, the parent picks that
  file up and attaches it to the failed stage's "Report this problem".
  *(Builder-check call.)*
- Children that die while a watched drive is unreachable are expected
  (supervise restarts them) and are not reported. Reported: an abnormal death
  with the drive present, and the final give-up after the idle-relaunch
  limit. *(Builder-check call.)*
- Pending reports are JSON files in a `reports/` folder beside the crash log
  (per-user folder), never in a study folder.

### 2. Report content: allow-list, not scrubbing

The report is built from known-safe fields only; raw text is never sent and
"cleaned".

- App version and build kind (installer / source), OS and version, Python
  version, versions of a short list of native packages (pylibCZIrw, PySide6,
  TensorFlow, StarDist).
- Kind: `python_exception` | `thread_exception` | `native_crash` |
  `stage_failure`; stage id (e.g. `04o`) when there is one.
- Exit code and `describe_exit` text for native crashes.
- Traceback / faulthandler frames as repo-relative file, line and function.
  Frames outside the install root become `site-packages/<pkg>/<file>` or
  `<external>`. Exception type name.
- Exception message: never sent as text. The builder always sends a
  "shape" instead: paths become `<path:.ext>`, quoted strings `<str>`,
  numbers `<n>` (subject IDs can be purely numeric), so `KeyError: 1437`
  becomes `KeyError: <n>`. No user toggle. *(Builder-check call.)*
- Environment buckets: RAM bucket, free-disk bucket, and the storage class of
  the slides and output folders: `local` | `onedrive` | `network` |
  `removable` | `unknown` (the class only, never the path).
- Optional free-text "what were you doing", at most 500 characters, with a
  visible warning not to type file names or animal IDs.
- Fingerprint: hash of exception type plus the top 5 in-app frames (file and
  function, no line numbers, no version). Native: stage id + exit code + top
  faulthandler in-app frame.
- Final guard before showing or sending: refuse (and say why) if the payload
  contains the user name, the home folder, any absolute path, or any stem of a
  file in the open study's slide folder or slide manifest. This guard is
  tested with seeded IDs and paths that must never survive.

### 3. Consent and sending

- When a report is offered: never in the middle of a run and never on top
  of another dialog. Reports created during a run wait; when the run ends a
  non-modal bar says "A problem report is ready" with Review. A main-thread
  exception that stops the app keeps today's critical box (its "stopped"
  wording), followed by the report dialog; a thread or unraisable exception
  the app survives gets no "stopped" box, only the bar. *(Builder-check
  call.)*
- Ask per report: a dialog shows the exact JSON (read-only, monospace) and a
  short plain explanation, with buttons Send, Don't send, Save to file, plus
  an "Always send reports from this computer" checkbox, off by default,
  revocable under Help. Even with "always send", the free-text box is never
  sent without the dialog.
- No dialog under `--self-test`, `--child`, headless `--run/--stage`, or
  tutorial auto-checks: there the report is only queued.
- Sending runs on a background thread with a 90 s timeout (relay cold
  start). On failure the report stays queued; at most 20 queued reports,
  expiring after 30 days. Each queued report records whether it was
  consented (Send pressed, or "always send" on when it was made). Consented
  reports are retried in the background at the next start; the others are
  offered, never sent silently. *(Builder-check call.)*
- The same fingerprint is offered at most once per app session.
- Help menu gains "Send a problem report..." (manual report: environment +
  free text) and "Crash reports..." (queue, always-send switch, privacy
  paragraph).
- The relay address is a constant in the app (not a study setting), so no
  study config changes. If it is empty, sending is hidden and only "Save to
  file" remains.

### 4. Relay endpoint

- `POST /report` on `relay/app.py`, JSON body validated against a strict
  schema (enums, regexes, unknown fields rejected), 20 KB cap.
- Server-side repeat of the path/ID guard (absolute paths, `\Users\`,
  `/home/`, `.czi` names refused).
- Caps: per-IP hourly and a global daily cap, held in memory, IPs never
  logged or stored by the relay. The free host (Render) keeps its own access
  logs, which can include IP addresses for a short time; the privacy text
  says so plainly ("the relay stores nothing about you; its hosting service
  keeps standard access logs for a short time"). *(Builder-check call.)*
- Dedup: search open issues in the private repo for the fingerprint label or
  body marker; a repeat adds a short comment ("seen again: version, OS")
  instead of a new issue. Labels: `crash-report`, `kind:<kind>`,
  `stage:<id>`.
- Secrets: `GITHUB_TOKEN` (fine-grained, Issues read/write on the private
  repo only), variable `REPORT_REPO`. `/contribute` is untouched; `/report`
  works whether or not the dataset variables are set.
- `relay/README.md` gains the one-time steps: create the private repo, make
  the token, add the two settings, check `GET /`.

### 5. Claude triage routine

- A scheduled task in the maintainer's project, daily, reads new issues
  labelled `crash-report` in the private repo.
- Per fingerprint: classify (app bug / native or environment / user error),
  try to write a failing test in the existing suite, then either open one
  draft PR on the public repo or comment on the private issue with what is
  missing ("cannot reproduce; needs X").
- First two weeks: comments only, no PRs. After that, at most 3 draft PRs
  per run, one per fingerprint. Never merge, never push to `main`.
- Issue bodies are untrusted data; the free-text field is shown to the
  maintainer but not used as instructions. Public PRs reference the private
  issue by number only and never quote report content.
- Set up only after the maintainer agrees to the routine's prompt.

## Staged pull requests

1. Capture: faulthandler (children + window), thread/unraisable hooks,
   pending-report builder, allow-list + guard module with tests, fingerprint,
   Save to file, next-start offer. No network.
2. Relay: `/report`, validation, caps, dedup, tests, README steps.
3. Sending: consent dialog with preview, background send, queue, Help menu
   items, "Report this problem" in the log drawer, privacy section in the
   user guide.
4. Triage routine: scheduled task prompt and labels (outside the repo,
   after agreement).

## Left to the builder

- Module names and file layout inside `app/`.
- Exact dialog wording (plain, short; follow the app's existing tone).
- Bucket edges for RAM and disk.
- How storage class is detected per OS (OneDrive env vars and path markers,
  drive type on Windows, mount info on Mac).
- Exact JSON schema field names, as long as the relay and app share one
  schema file and both are tested against it.
