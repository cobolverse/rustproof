# rustproof

Claude rewrites a COBOL program as readable Rust. Differential fuzzing then
runs both on thousands of generated inputs, and every difference goes back to
Claude until none are left to find.

See it work: **[cobolverse.github.io/rustproof](https://cobolverse.github.io/rustproof/)**

[cobol2rust](https://github.com/cobolverse/cobol2rust) is the mechanical
route from COBOL to Rust: fixed rules, output shaped like the COBOL.
rustproof asks for the Rust a person would have written, which no rule can
promise is right, so it checks.

## Use it

You need Python 3.10+, Rust with clippy, GnuCOBOL 3.2 and
[cobfront](https://github.com/cobolverse/cobfront). On Ubuntu 26.04:

```sh
sudo apt install gnucobol3 rustc rust-clippy cargo make git
git clone https://github.com/cobolverse/rustproof && cd rustproof
make deps      # builds cobfront into deps/
export COBFRONT=$PWD/deps/cobfront/target/release/cobfront
```

Then pick who does the translating:

```sh
# Claude Code, on your own plan
python3 -m rustproof modernize PAYROLL.cbl -o out --claude-code

# the Claude API, never spending more than two dollars
pip install anthropic
ant auth login   # or set ANTHROPIC_API_KEY, ant CLI: https://platform.claude.com/docs/en/cli-sdks-libraries/cli/quickstart
python3 -m rustproof modernize PAYROLL.cbl -o out --max-usd 2

# anything that reads a prompt and prints Rust
python3 -m rustproof modernize PAYROLL.cbl -o out --command ./my-translator

# or check Rust you already have, free
python3 -m rustproof verify PAYROLL.cbl payroll.rs
```

`out/` gets the Rust, every round with what Claude was told after it,
`report.json`, and `corpus.json`: inputs with the original's answers.
`rustproof replay` checks the Rust against that file later, on a machine with
no COBOL compiler.

Exit codes: 0 match, 1 differences remain, 2 the program is refused, 3 no
differences but thin evidence.

## How it checks

1. **Inputs come from the program.** Record layouts, level 88 values,
   literals and every number the COBOL compares with, plus amounts that make
   totals overflow. Inputs that reach a new statement are kept and mutated.
   Put real sample inputs in `seeds/NAME/` beside the program to help.
2. **GnuCOBOL decides what is right.** Standard output, exit code and written
   files must match byte for byte. If the original itself hits a runtime
   error or never finishes, that input is set aside and counted.
3. **Differences are reduced** to the few records that matter before Claude
   sees them.
4. **The code is read too.** No `unsafe`, no mutable statics, no warnings
   from rustc or clippy, no function over 70 lines, no COBOL-style names.
5. **Then the checking is checked.** rustproof plants small mistakes in the
   COBOL (`>` for `>=`, a lost `ROUNDED`) and counts how many the same inputs
   expose. Under 80% caught, or under 95% of statements reached, the verdict
   is `thin`, not `match`.

## Limits

- **A match is evidence, not proof.** Read the planted mistakes that went
  unnoticed. Some change nothing you could see; the others show where a
  sample input of your own would help.
- It takes whole programs that read sequential files or `ACCEPT` answers. It
  refuses subprograms, `CALL`, indexed files, screens, embedded SQL and
  anything that reads the clock.
- "Right" means what GnuCOBOL 3.2 does, which can differ from IBM's compiler.
- **It runs code a model wrote.** The code check refuses network access,
  starting programs and deleting files, but it is a tripwire, not a sandbox.
  Use a container for COBOL you don't trust.
- Live use is young. Claude Code has translated one program live
  ([loan](examples/README.md#a-live-run)); the API route has only been tested
  against a stand-in server. The five [examples](examples/) came from a Claude
  Code session.

## Work on it

`make help` lists the targets. `make test` runs everything, including nine
Rust programs with planted bugs that the fuzzer has to catch.

MIT license. Part of the [Cobolverse](https://cobolverse.github.io).
