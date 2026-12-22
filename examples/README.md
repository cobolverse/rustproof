# Examples

Five COBOL programs written for this repository, with Claude's Rust.

| Program | What it exercises | Rounds |
|---|---|---|
| `payroll` | fixed-width records, rounding, edited output | 2: clippy sent the first back |
| `ledger` | files in and out, running totals, overflow | 1 |
| `datechk` | `ACCEPT`, leap years, tables | 2: clippy sent the first back |
| `orders` | `UNSTRING` of CSV lines | 1 |
| `loan` | decimal interest, loops, `ACCEPT` of decimals | 2: the first was wrong |

Claude Opus 5.6 wrote the translations in the Claude Code session that built
rustproof, following the prompt in `rustproof/translate.py`. They were not
made by an API run. `rounds/` holds every answer and what came back.

The `loan` bug is the reason to fuzz. Typing `99.999` at a `PIC 99V999` item
gives 99.99: `ACCEPT` keeps only as many characters as the item has digits,
and the point is one of them. The first Rust kept all three decimals. The
prompt has explained that rule since, so a new translation starts ahead of
this one.

`make examples` puts the saved answers through every check again and rewrites
`report.json` and `corpus.json`. It never calls a model.
