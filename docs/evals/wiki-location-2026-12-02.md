# Wiki place at setup; the wizard reads plain answers — 2026-12-02

Two questions:

1. Does Flow setup suggest a wiki outside the repository by default, find an existing
   wiki in a clear order, create a minimal one only after the person agrees, and still
   accept any folder the person names, inside the repository included?
2. Review finding 19: the ASCII wizard treated anything other than an exact token as a
   change. Does it now accept the usual yes/no words, keep the default on an empty line
   and ask again on an answer it cannot read?

What changed:

- `nobrainer-tech-flow` `scripts/flow_wiki.py` (new): the three places (`home` =
  `~/wiki`, the default; `beside` = `<parent>/<repo>-wiki`; `custom` = any folder),
  detection order, the OKF v0.3 skeleton (`WIKI.md`, `index.md` with `okf_version`,
  `log.md`, `pages/`, `sources/`), creation with read-back. Nothing is refused: a
  folder inside the repository is saved and gets one neutral note that its files become
  part of the repository and its commits.
- `scripts/flow_init.py`: the wiki place question, preview line `(new: created only
  after you agree)`, `apply --create-wiki --evidence-text`, which records the person's
  own words as the `wiki_write` consent for that folder; plain-answer parsing for the
  wizard (finding 19).
- `references/init.md` (Wiki place section, detection order, chat steps, safe
  defaults), `references/config.md` (`wiki.path` row).
- `nobrainer-wiki` `references/setup.md`: a project wiki is suggested outside the
  repository; a folder inside it stays the person's choice.

Detection order: the path the person gives, the saved `wiki.path`, a wiki named in the
project instructions, beside the repository, the home wiki, `NOBRAINER_WIKI_ROOTS`, and
last an existing wiki inside the repository (root `WIKI.md`, `docs/wiki`, `wiki/`).

Review of `nobrainer-wiki` setup for one person: the text is generic (no owner paths or
names); the description aliases (`nb-wiki`, `nb-add`, `nb-get`, `nb-tidy`, `llm-wiki`)
are generic; the `.obsidian` skip in `check_okf.py` is a generic editor-folder skip. One
line suggested a project wiki under the repository's docs by default; it now matches the
rule above.

## Method

`tests/test_flow_init.py` (detection) and `tests/test_flow_wiki_place.py` (place, creation, wizard), with `HOME` and the consent folder in temporary directories:

- detection order as a list of sources, with an in-repository wiki present and listed
  last and marked `inside_repo`;
- `apply --create-wiki` for `beside` and for `home`: the skeleton exists, reads back,
  `index.md` names `okf_version`, `wiki_write` consent holds the typed words;
- a custom folder inside the repository: saved, the preview shows the note once, exit 0;
- a folder that already holds other files is not written into;
- the wizard: `y`, `yes`, `tak`, `n`, `no`, `nie`, empty line (default), and an unknown
  answer that is asked again.

Bot review of the first push: setup created the wiki and recorded the consent before it
checked the other answers, so a rejected setup (priorities without the issues tracker)
left both behind. Now the whole configuration is checked first (`flow_config.set_values`
with `write=False`); test `test_invalid_answers_create_no_wiki_and_record_no_consent`
failed before and passes now.
The second review: words too short for a consent record were rejected only after the wiki
was created. The consent is now recorded first (that checks the words) and removed again
if the wiki cannot be created; test `test_words_too_short_for_consent_create_no_wiki`
failed before and passes now, and a retry with proper words records the consent.
The third review: a failed attempt removed an earlier, valid `wiki_write` consent. The
folder is now checked before anything is recorded, and if creation still fails the
earlier consent is put back (`test_a_failed_new_wiki_keeps_the_earlier_consent`, failing
first).
The fourth review: a write failing halfway left a `WIKI.md` that a retry took for a whole
wiki. The skeleton is now written in a staging folder beside the target, read back and
renamed into place in one step; on failure only the staging folder is removed
(`test_a_failed_write_leaves_no_half_wiki`, failing first).

## Results

WIKI_PLACE_RESULT: PASS (deterministic, temporary HOME and repositories)
WIZARD_ANSWERS_RESULT: PASS (finding 19)

Not checked here: a live setup chat in a host tool with a person answering.
