# Conversational init and the 48-hour wiki tidy — 2026-12-02

The question: can a person who is not technical set up Flow in a project by saying
"yes" to safe recommendations, in chat or in a terminal, with one shared contract; does
Flow find the wiki in a fixed order; and does the wiki get tidied when more than 48
hours passed, once, without a scheduler and without content rewrites?

What changed:

- `nobrainer-tech-flow`: `scripts/flow_init.py` (contract, terminal wizard, `apply`
  from chat answers or defaults, wiki detection, status) and `references/init.md`; the
  entry skill runs init once when no config exists. The opt-in guard gains a sixth
  hook (SessionStart at startup) that starts a due tidy in the background.
- `nobrainer-wiki`: `scripts/wiki_tidy.py` (`due`, `run` with lock, stamp, report and
  mechanical fixes only) replaces the daily-tidy idea with the 48-hour rule; the skill
  text says so.

## Method

`tests/test_flow_init.py`:

- every question's default is one of its choices, maps to a real v2 key and needs no
  consent; `questions` prints the same list the wizard uses;
- `apply --defaults` previews without writing, then saves with `--yes`, reads back
  `init ready`, connects the wiki and keeps `.nobrainer/` out of Git;
- chat answers that switch on issues, priorities or auto-merge print `CONSENT_NEEDED`
  for each; an invalid answer is refused;
- the wizard without a terminal saves nothing (`INIT_PENDING`);
- detection order: user path, saved `wiki.path`, `AGENTS.md`, repository `docs/wiki`;
  no wiki leaves `wiki.state` pending with no invented path;
- tidy: due with no stamp, audit writes only `.okf/`, not due after a run, due after
  49 hours, refused while locked; mechanical mode makes a broken index and log
  conformant, adds one dated `* **Tidy**` entry and leaves pages untouched; the hook
  starts one background run, downgrades `mechanical` to `audit` without the
  `wiki_write` consent, and is quiet once stamped.

`tests/test_install_guards.py` now expects six hooks and still proves exact undo.

## Results

INIT_CONTRACT_RESULT: PASS (deterministic)
WIKI_TIDY_48H_RESULT: PASS (deterministic)

Not checked here: a person going through the chat flow in a live client, and the
rendered wizard in a narrow terminal.
