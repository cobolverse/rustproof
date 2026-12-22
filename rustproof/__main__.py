"""rustproof: the command line."""

from __future__ import annotations

import argparse
import json
import shlex
import sys
from pathlib import Path

from . import __version__, cobol, gate, modernize, translate, verify
from .generate import Case
from .run import BuildError, Outcome


def settings(a) -> verify.Settings:
    seeds = Path(a.seeds) if a.seeds else Path(a.cobol).parent / "seeds"
    return verify.Settings(cases=a.cases, seed=a.seed, mutants=a.mutants, include=a.include,
                           seeds=seeds if seeds.is_dir() else None)


def cmd_verify(a) -> int:
    prog = cobol.parse(a.cobol, a.include)
    problems = gate.check(Path(a.rust).read_text())
    if problems:
        print("rustproof: not run:\n" + "\n".join(f"  {p}" for p in problems), file=sys.stderr)
        return 2
    with verify.Fuzzer(prog, settings(a)) as fuzzer:
        try:
            result = fuzzer.verify(Path(a.rust))
        except BuildError as e:
            print(f"rustproof: rustc rejects {a.rust}:\n{e}", file=sys.stderr)
            return 2
    print(modernize.summary(result.report))
    for m in result.mismatches:
        print("\n" + translate.show(m))
    details(result.report)
    if a.json:
        Path(a.json).write_text(json.dumps(result.report, indent=1) + "\n")
    return {"match": 0, "thin": 3, "mismatch": 1}[result.verdict]


def details(rep: dict) -> None:
    for why, n in rep["cases"]["excluded"].items():
        print(f"  not compared, {n} inputs: {why}")
    if rep["statements"]["missed"]:
        print("  never reached: " + ", ".join(rep["statements"]["missed"]))
    for m in rep.get("planted_mistakes", {}).get("missed", []):
        print(f"  not noticed, line {m['line']}: {m['before']}  ->  {m['after']}")


def cmd_modernize(a) -> int:
    prog = cobol.parse(a.cobol, a.include)
    if a.replay:
        translator = translate.Replay(Path(a.replay))
    elif a.claude_code:
        translator = translate.Command(translate.CLAUDE_CODE)
    elif a.command:
        translator = translate.Command(shlex.split(a.command))
    else:
        translator = translate.ClaudeAPI(a.max_usd, a.model, a.effort)
    done = modernize.modernize(prog, translator, settings(a), a.rounds)
    modernize.save(Path(a.out), prog, done)
    if translator.spent():
        print(f"spent {translator.spent()}")
    if not done.behaves:
        print(f"rustproof: no translation: {done.gave_up}. The rounds are in {a.out}/rounds", file=sys.stderr)
        return 1
    details(done.last.result.report)
    print(f"wrote {a.out}/{prog.path.stem}.rs")
    return 0 if done.last.outcome == "match" else 3


def cmd_replay(a) -> int:
    rows = json.loads(Path(a.corpus).read_text())
    corpus = [(Case.from_json(r["case"]), Outcome.from_json(r["expected"])) for r in rows]
    wrong = verify.replay(Path(a.rust), corpus)
    print(f"{len(corpus) - len(wrong)}/{len(corpus)} saved inputs give the original's answer")
    return 1 if wrong else 0


def cmd_prompt(a) -> int:
    print(translate.SYSTEM + "\n\n" + translate.request(cobol.parse(a.cobol, a.include)))
    return 0


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="rustproof", description="Claude turns COBOL into readable Rust, "
                                 "and differential fuzzing checks that it behaves like the original.")
    ap.add_argument("--version", action="version", version=__version__)
    sub = ap.add_subparsers(required=True, metavar="COMMAND")

    source = argparse.ArgumentParser(add_help=False)
    source.add_argument("cobol", help="the COBOL program")
    source.add_argument("-I", dest="include", action="append", default=[], metavar="DIR", help="copybook folder")
    fuzz = argparse.ArgumentParser(add_help=False)
    fuzz.add_argument("--cases", type=int, default=2000, help="inputs to try (2000)")
    fuzz.add_argument("--seed", type=int, default=1, help="random seed (1)")
    fuzz.add_argument("--mutants", type=int, default=60, help="mistakes to plant (60)")
    fuzz.add_argument("--seeds", metavar="DIR", help="sample inputs (default: seeds/ beside the program)")

    p = sub.add_parser("modernize", parents=[source, fuzz], help="translate with Claude until the behaviour matches")
    p.add_argument("-o", "--out", required=True, metavar="DIR")
    p.add_argument("--rounds", type=int, default=5, help="most attempts (5)")
    who = p.add_mutually_exclusive_group(required=True)
    who.add_argument("--max-usd", type=float, metavar="N", help="use the Claude API, spending at most N dollars")
    who.add_argument("--claude-code", action="store_true", help="use Claude Code (claude -p) and your own plan")
    who.add_argument("--command", metavar="CMD", help="use a command that reads the prompt and prints the answer")
    who.add_argument("--replay", metavar="DIR", help="use saved answers (1.rs, 2.rs, ...)")
    p.add_argument("--model", default=translate.MODEL)
    p.add_argument("--effort", default="high", choices=["low", "medium", "high", "xhigh", "max"])
    p.set_defaults(run=cmd_modernize)

    p = sub.add_parser("verify", parents=[source, fuzz], help="fuzz a translation you already have")
    p.add_argument("rust")
    p.add_argument("--json", metavar="FILE", help="write the report")
    p.set_defaults(run=cmd_verify)

    p = sub.add_parser("replay", help="check a translation against saved answers (needs no COBOL compiler)")
    p.add_argument("rust")
    p.add_argument("corpus")
    p.set_defaults(run=cmd_replay)

    p = sub.add_parser("prompt", parents=[source], help="print what Claude would be asked")
    p.set_defaults(run=cmd_prompt)

    a = ap.parse_args(argv)
    try:
        return a.run(a)
    except cobol.Unsupported as e:
        print(f"rustproof: can't check this program yet: {e}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
