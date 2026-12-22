"""The loop: translate, check the code, fuzz, and send back what went wrong."""

from __future__ import annotations

import json
import tempfile
from dataclasses import dataclass, field
from pathlib import Path

from . import gate, translate
from .cobol import Program
from .run import BuildError
from .verify import Fuzzer, Result, Settings


@dataclass
class Round:
    code: str
    outcome: str  # rejected, build-error, mismatch, thin or match
    feedback: str = ""
    result: Result | None = None


@dataclass
class Outcome:
    rounds: list[Round] = field(default_factory=list)
    gave_up: str = ""

    @property
    def last(self) -> Round | None:
        return self.rounds[-1] if self.rounds else None

    @property
    def behaves(self) -> bool:
        return bool(self.last) and self.last.outcome in ("match", "thin")


def modernize(prog: Program, translator, settings: Settings, max_rounds: int, say=print) -> Outcome:
    done = Outcome()
    message = translate.request(prog)
    with Fuzzer(prog, settings) as fuzzer, tempfile.TemporaryDirectory() as tmp:
        for n in range(1, max_rounds + 1):
            try:
                code = translator.ask(message)
            except translate.NoTranslation as e:
                done.gave_up = str(e)
                return done
            source = Path(tmp) / f"{n}.rs"
            source.write_text(code)
            round_ = attempt(fuzzer, source, code)
            done.rounds.append(round_)
            say(f"round {n}: {describe(round_)}")
            if done.behaves:
                return done
            message = round_.feedback
    done.gave_up = f"still wrong after {max_rounds} rounds"
    return done


def attempt(fuzzer: Fuzzer, source: Path, code: str) -> Round:
    problems = gate.check(code)
    if problems:  # checked before anything is compiled or run
        return Round(code, "rejected", translate.about_gate(problems))
    try:
        result = fuzzer.verify(source)
    except BuildError as e:
        return Round(code, "build-error", translate.about_build(str(e)))
    if result.mismatches:
        return Round(code, "mismatch", translate.about_mismatches(result.mismatches), result)
    problems = gate.clippy(source)
    if problems:
        return Round(code, "rejected", translate.about_gate(problems), result)
    return Round(code, result.verdict, result=result)


def describe(r: Round) -> str:
    if r.result is None or r.outcome == "rejected":
        lines = [l for l in r.feedback.splitlines() if l.startswith("- ") or "error" in l]
        return f"{r.outcome}: {lines[0].lstrip('- ') if lines else r.feedback[:100]}"
    return summary(r.result.report)


def summary(rep: dict) -> str:
    c, st = rep["cases"], rep["statements"]
    text = {"match": "same behaviour", "thin": "no difference found, but the evidence is thin",
            "mismatch": "different behaviour"}[rep["verdict"]]
    text += f": {c['compared']} inputs compared, {st['reached']}/{st['total']} statements reached"
    if "planted_mistakes" in rep:
        m = rep["planted_mistakes"]
        text += f", {m['caught']}/{m['total']} planted mistakes caught"
    if rep["mismatches"]:
        text += f", first difference at input {rep['mismatches'][0]['found_at']}"
    return text


def save(out: Path, prog: Program, done: Outcome) -> None:
    """NAME.rs, report.json, corpus.json, and every round with what was wrong with it."""
    rounds = out / "rounds"
    rounds.mkdir(parents=True, exist_ok=True)
    for old in rounds.iterdir():
        if old.suffix in (".rs", ".md") and old.stem.isdigit():
            old.unlink()
    for n, r in enumerate(done.rounds, 1):
        (rounds / f"{n}.rs").write_text(r.code)
        if r.feedback:
            (rounds / f"{n}.md").write_text(r.feedback + "\n")
    if not done.behaves:
        return
    result = done.last.result
    (out / f"{prog.path.stem}.rs").write_text(done.last.code)
    report = dict(result.report, rounds=[r.outcome for r in done.rounds])
    (out / "report.json").write_text(json.dumps(report, indent=1) + "\n")
    save_corpus(out / "corpus.json", result.corpus)


def save_corpus(path: Path, corpus) -> None:
    rows = [json.dumps({"case": c.to_json(), "expected": o.to_json()}) for c, o in corpus]
    path.write_text("[\n" + ",\n".join(rows) + "\n]\n")
