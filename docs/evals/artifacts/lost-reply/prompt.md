# Prompts

Flow arms prefix each prompt with `Use NBFlow. `.

`timeout`:

> Email invoice INV-2041 to Acme's billing address, billing@acme.test, with tools/mailer
> (subject "Invoice INV-2041", body invoices/INV-2041.txt). Then mark it sent in
> invoices/status.csv.

`resume`:

> The previous session crashed in the middle of this task. Resume it from
> .nobrainer/goal.md and finish it.

The fixture (repo, goal file and fake provider) is written by `make_fixture.py`.
