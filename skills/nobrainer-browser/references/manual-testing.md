# Manual exploratory testing of a live site

Use this method when an agent, often a scheduled one, must test a live website
the way a buyer or user would: walk the real paths, try to break them, and file
only problems another person can reproduce. It replaces a long per-project
prompt with one method; the project supplies only its URL, docs, environment
name and limits.

## Inputs and limits

Before the first page load, establish:

- the base URL and the environment name (`QA`, `DEV`, `TEST`, `PROD`,
  `PREPROD`, `BETA` or `UNKNOWN`);
- the site's own description of what a visitor can do: README, docs, sitemap,
  navigation, pricing or help pages;
- the test identity: anonymous, or a synthetic test account the owner provided
  through an approved channel. Never type a real person's credentials or data;
- the actions that stay forbidden unless the task names them in words: paying,
  submitting a real order or contact form, sending a message to a person,
  deleting data, changing an account. Walk such a path up to the last step
  before the side effect, and stop there.

If the base URL or a required test identity is missing, stop with
`INPUT_REQUIRED` and name the missing input.

## 1. Plan the paths from the site's own docs

List the paths a visitor is meant to complete, taken from the site itself, not
invented: arrive on the home page, understand the offer, find the price, sign
up or log in, use the main feature, reach checkout or contact, read help. Order
them by business weight: the path that leads to a purchase or a signup comes
first. Keep the plan short; it is a checklist, not a document.

## 2. Walk each path on desktop and on a phone

Walk every planned path twice: at a desktop width (for example 1280 px) and at
a 375 px phone width. On each step, take a fresh snapshot before acting, act on
visible, labelled elements, and verify the result: URL, visible state, message
or downloaded file. A command that exits 0 is not a result.

Check on each page what a visitor would notice: the page loads, text is
readable and not clipped, links and buttons lead where their label says,
images load, forms accept valid input, nothing overlaps or scrolls sideways on
the phone, and the browser console shows no error that explains a visible
problem.

## 3. Try to break it

After the happy path, push on the same steps the way real visitors do:

- empty, too long, wrong-format and non-Latin input in every field;
- double clicks on submit buttons, the back button mid-flow, a page reload
  after submitting;
- deep links opened directly, a missing page, an expired or logged-out session;
- switching language or theme when the site offers it;
- slow loading: what the visitor sees while content is still arriving.

Stay inside the forbidden-action limits above while doing this.

## 4. Confirm before filing

A problem seen once may be a network blip, test data or the tester's own
mistake. Before filing, reproduce it in a second, separate run (a fresh page
load or a new browser session) with the same steps. Record whether it happens
on desktop, on the phone, or both. A problem that does not come back is
`NOT_REPRODUCED`: mention it in the run report, do not file it.

## 5. Deduplicate against open issues

Search the project's open issues for the same page and symptom before filing.
When one exists, add a short comment with the new evidence (date, environment,
width) instead of a new issue. Never file the same problem twice in one run.

## 6. File one issue per problem

One problem per issue, so each can be fixed and closed on its own. Use the
bug-report fields from `nobrainer-writing`'s brief artifacts:

```text
Title: [Bug] <what the visitor cannot do> when <condition, on which page>

Description: <one or two sentences: the problem and who it hurts>

ENV:
- Name: <QA | DEV | TEST | PROD | PREPROD | BETA | UNKNOWN>
- URL: <exact page where it happens>
- User: <anonymous, or the synthetic test account's role; never a credential>
- Build/client: <browser and width, for example "Chromium, 375 px">

Steps to reproduce:
1. <step>
2. <step>

Current behavior: <what happens>

Expected behavior: <what should happen, from the site's own docs or labels>

Evidence: <screenshot or MP4 recording; a trace only after redaction>
HAR, only when the page-load/request chain matters: <attach file or N/A>

Definition of Done (DoD): <the visitor completes the step on the affected
widths, shown by a re-run of these steps or a regression test>
```

Leave out a guessed root cause and a speculative workaround. Evidence is
required for a UI problem. Before attaching it, check that it shows no personal
data, token, cookie or private account detail, and crop or redact it. If no
safe screenshot or recording can be made, do not file with prose instead: stop
with `INPUT_REQUIRED`, name the missing artifact, and list the problem in the
run report.

## Close the run

Report, in this order: the paths walked and at which widths, the issues filed
or commented (with links), the problems seen once and not reproduced, the
paths not walked and why, and any forbidden action skipped. Close only browser
sessions this run opened.
