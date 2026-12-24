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

## A live run

`loan/live/` is `loan.cbl` again, translated on 2026-12-22 by Claude Code
2.1.337 through `claude -p --safe-mode --tools ""`, with its default model.
It took three rounds:

1. The interest came out ten times too small. The fuzzer noticed at the third
   input and sent back three reduced cases.
2. That was fixed. clippy sent back one line.
3. Same behaviour on all 2,000 inputs, with 34 of 40 planted mistakes caught.

The three answers took 70 seconds together. Claude Code was signed in on a
machine without COBOL, so its prompts and answers were carried between that
machine and the one doing the fuzzing, and compared by hash. rustproof saw
the same command and the same text it would have on one machine.

Check it again:

```sh
python3 -m rustproof modernize examples/loan/loan.cbl --replay examples/loan/live/rounds -o /tmp/loan --mutants 100
```
