# AGENTS.md

rustproof turns COBOL into Rust with a model and tests the result against
the original. Python 3.10+, standard library only, except `anthropic`, which
is imported when `--max-usd` is used.

| Path | What |
|---|---|
| `rustproof/cobol.py` | reads the program through cobfront; refuses what it can't test |
| `rustproof/generate.py` | makes inputs |
| `rustproof/run.py` | compiles and runs both sides |
| `rustproof/verify.py` | the fuzzing loop, reducing, the verdict |
| `rustproof/mutants.py` | mistakes planted in the COBOL |
| `rustproof/gate.py` | what the Rust must look like before it runs |
| `rustproof/translate.py` | the prompt and who answers it |
| `rustproof/modernize.py` | translate, check, send back, repeat |
| `site/` | the Pages site; its numbers come from `examples/*/report.json` |

- `make unit` needs only Python. `make end-to-end` and `make examples` need
  cobc 3.2, rustc, clippy and cobfront (`make deps`).
- Never spend money or someone's plan without asking: `--max-usd` and
  `--claude-code` do. Tests and CI use saved answers.
- `examples/*/rounds/` records what a model really answered. Don't edit it.
- A verdict must never be kinder than the evidence. If a check can't run,
  say so in the report instead of passing.
- A new kind of difference the fuzzer missed gets a test in
  `tests/test_end_to_end.py` with a planted slip.
