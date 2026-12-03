# Independent review fixes: safety and consent gates — 2026-12-02

Source: an independent review of `v2.13.1..41a8ea1` (22 findings). This record covers
the gates that protect people: secrets, consent for writes outside the working copy,
and the merge and push base checks. The DoD and the other non-security gates are not
made stricter here.

Each finding got a test in `tests/test_safety_gates.py` first. All nine tests failed on
`origin/main` (run in a detached worktree with only the test file and the two new
helper modules copied in: 5 failures, 4 errors where the old gate returned no denial),
and pass after the fix.

| Finding | Scenario that failed | Fix |
|---|---|---|
| 1 (P0) | an issue by a `MEMBER` with read access had its DoD commands run | `flow_dod.issue_source` asks GitHub for the author's repository permission; only write, maintain or admin is trusted |
| 3 (P0) | a grant saved an old snapshot over a concurrent revoke | `consent_store` holds an OS lock on a per-project file across each read-modify-write (`flow_lock.py`) |
| 4 (P0) | merge consent for `main` let a PR into `release` through | the gate reads the PR's own base and repository with `gh pr view` |
| 5 (P0) | a feature branch whose upstream is `main` pushed without `push_base` | `flow_targets.push_branches` resolves refspecs, `remote.<name>.push`, `push.default` and the upstream; `--all` counts as the base; an unresolved push is denied only when `project.base_branch` is set |
| 6 (P0) | `git commit -am` committed a credential that was not staged | the guard also scans `git diff HEAD` for `-a` and for pathspecs |
| 7 (P0) | `curl -u user:password` was stored in plain text | `-u`/`-U` after `curl`, `--user`, `--proxy-user` and their inline forms are redacted |
| 9 (P0) | a claim label was written without the `issues` consent | labels need the consent; without it the claim stays local and a note says so |
| 16 (P1) | a quoted example `echo '...; gh issue create'` was denied | quote-aware splitting; `$(...)` and backticks outside single quotes still count |

`nobrainer-tech-flow` references: `tools.md` (guards), `config.md` (consents).

Bot review of the first push found two gaps in these fixes, each with a failing test
first: `gh -R other/repo pr merge 5` (repository before the subcommand), `--repo=` and
`GH_REPO=` were checked against the checkout's repository, and commands chained inside
a substitution (`"$(true; gh pr merge 5)"`) were one segment the anchored patterns
missed. The PR lookup now takes the repository from anywhere in the command or
`GH_REPO`, and substitutions are split recursively.


The second bot review found three more, again each with a failing test first: a shell
comment with an apostrophe (`# Don't merge`) opened a quote that hid the next line's
merge; apostrophes inside double quotes were taken for single quotes and dropped a live
`$(...)`; and `git commit -S<key>` with an `a` in the key was read as `-a`. `segments`
is now one scanner that follows the shell's quote context (comments run nothing,
substitutions are found inside double quotes and split again), and `-S` ends a flag
bundle.

The third review found two more, again failing first: a comment inside `$(...)` and an
apostrophe in a here-document body hid the command after them. One scanner now reads
substitution bodies, comments and here-documents (quoted bodies are text, unquoted ones
run their substitutions), and when a command is not well formed (an open quote,
substitution or here-document) the gates also split it plainly on every separator, so
they fail closed.

The fourth review found two more, again failing first: a substitution spanning lines in an
unquoted here-document was read line by line and lost its second command, and a push's own
`git -c push.default=...` was ignored when resolving where it writes. Here-document bodies
are now read whole, and the command's own Git options apply to every lookup.

The fifth review found two forms this scanner did not model, again failing first: a `case`
pattern's `)` inside `$(...)` and a `#` after an escaped space. An escaped space no longer
starts a comment, and a command with `case` or escaped whitespace also gets the plain split,
so the gates fail closed for those forms rather than trying to model all of the shell.

The sixth review found two more of the same kind (ANSI-C quotes `$'...\'...'` and a
here-document delimiter with a hyphen). The fail-closed rule is now one list of forms
(`UNMODELLED`: `$'`, `$"`, any `<<`, `case`, any backslash): with any of them the plain
split is always added. Plain quoting, separators, comments and substitutions keep the
precise reading, so quoted examples (finding 16) stay allowed.

The seventh review found two narrow misreadings, each failing first. With
`push.default=upstream`, no upstream and `push.autoSetupRemote=true`, Git pushes the
current branch (as with `-u`), so a bare `git push` on the protected base now needs
`push_base`. And `-u<mode>` in a commit bundle (`-uall`) is an attached value, so its `a`
no longer reads as `-a`.

The eighth review found quotes nested in a parameter expansion (`"${x:-"don't"}"`), which
start a new quoting context. Parameter and arithmetic expansions (`${`, `$((`) joined the
`UNMODELLED` list, so they also get the plain split (test failing first).

## Results

SAFETY_GATES_RESULT: PASS (16 new tests, the last extended failed before and pass after; `tests/test_flow_tools.py` unchanged in intent, label tests now mock the consent)

Not checked here: a live `gh pr view` against GitHub inside the hook (mocked), and
Windows locking (`msvcrt`) in CI.
