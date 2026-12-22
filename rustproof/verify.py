"""Fuzz the original and the translation side by side."""

from __future__ import annotations

import hashlib
import os
import random
import tempfile
import time
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from pathlib import Path

from . import gate, mutants
from .cobol import Program
from .generate import Case, Generator, load_seeds
from .run import Outcome, Reference, Runner, rustc, versions

BATCH = 64
SAVED = 40  # random cases kept with a translation, beside those that reached something new


@dataclass
class Settings:
    cases: int = 2000
    seed: int = 1
    mutants: int = 60
    min_coverage: float = 0.95
    min_caught: float = 0.80
    max_mismatches: int = 3
    timeout: float = 1.0
    jobs: int = os.cpu_count() or 2
    include: list[str] = field(default_factory=list)
    seeds: Path | None = None


@dataclass
class Mismatch:
    case: Case
    expected: Outcome
    actual: Outcome
    found_at: int  # which case it was
    stderr: str = ""

    def to_json(self) -> dict:
        return {"case": self.case.to_json(), "expected": self.expected.to_json(),
                "actual": self.actual.to_json(), "found_at": self.found_at, "stderr": self.stderr}


@dataclass
class Result:
    verdict: str  # match, thin or mismatch
    report: dict
    mismatches: list[Mismatch]
    corpus: list[tuple[Case, Outcome]]


class Fuzzer:
    """One original, fuzzed against any number of attempts at translating it."""

    def __init__(self, prog: Program, settings: Settings):
        self.prog, self.set = prog, settings
        self._tmp = tempfile.TemporaryDirectory(prefix="rustproof-build-")
        self.build = Path(self._tmp.name)
        self.ref = Reference(prog, self.build, settings.include)
        self.seeds = load_seeds(settings.seeds, prog) if settings.seeds else []

    def close(self):
        self._tmp.cleanup()

    def __enter__(self):
        return self

    def __exit__(self, *_):
        self.close()

    def verify(self, rust: Path, strength: bool = True) -> Result:
        """Compare on fresh inputs. Raises BuildError if rustc refuses the code."""
        exe = self.build / "translation"
        rustc(rust, exe)
        with Runner(self.set.timeout) as runner, ThreadPoolExecutor(self.set.jobs) as ex:
            return self._verify(rust, exe, runner, ex, strength)

    def _verify(self, rust, exe, runner, ex, strength) -> Result:
        s, started = self.set, time.monotonic()
        gen = Generator(self.prog, random.Random(s.seed), self.seeds)
        reached: set[tuple[str, int]] = set()
        corpus: list[tuple[Case, Outcome]] = []
        notable: list[tuple[Case, Outcome]] = []  # those that reached something new
        excluded: Counter[str] = Counter()
        bad: list[Mismatch] = []
        seen: set[str] = set()
        tried = 0

        def one(case: Case):
            out, lines, error = runner.trace(self.ref.traced, case)
            if not out.finished:
                return lines, "the original did not finish", None, None, ""
            if error:
                return lines, "the original stops with a runtime error under cobc -debug: " + _kind(error), None, None, ""
            want = runner.run(self.ref.exe, case)
            if not want.finished:
                return lines, "the original did not finish", None, None, ""
            got = runner.run(exe, case)
            return lines, "", want, got, "" if got == want else runner.stderr()

        while tried < s.cases and len(bad) < s.max_mismatches:
            batch = []
            for _ in range(min(BATCH, s.cases - tried) * 3):
                case = gen.next()
                if case.key() not in seen:
                    seen.add(case.key())
                    batch.append(case)
                if len(batch) == min(BATCH, s.cases - tried):
                    break
            if not batch:
                break  # nothing new to try: a program with very little input
            for case, (lines, why, want, got, err) in zip(batch, ex.map(one, batch)):
                tried += 1
                if why:
                    excluded[why] += 1
                    continue  # and its coverage doesn't count: nothing was compared
                new = lines - reached
                reached |= lines
                corpus.append((case, want))
                if new:
                    gen.pool.append(case)
                    notable.append((case, want))
                if got != want:
                    bad.append(Mismatch(case, want, got, tried, err))

        bad = [self._shrink(m, runner, exe) for m in bad[: s.max_mismatches]]
        bad = list({m.case.key(): m for m in bad}.values())
        statements = self.prog.statements
        hit = statements & reached
        report = {
            "program": self.prog.name,
            "cobol_sha256": _sha(self.prog.path), "rust_sha256": _sha(rust),
            "tools": versions(), "seed": s.seed,
            "cases": {"tried": tried, "compared": len(corpus), "excluded": dict(excluded.most_common())},
            "statements": {
                "total": len(statements), "reached": len(hit),
                "missed": [f"{f}:{n}" for f, n in sorted(statements - hit)],
            },
            "rust": gate.measure(rust.read_text()),
            "mismatches": [m.to_json() for m in bad],
        }
        if bad:
            verdict = "mismatch"
        else:
            thin = not corpus or len(hit) < s.min_coverage * len(statements)
            if strength and corpus:
                sample = notable + random.Random(s.seed).sample(corpus, min(250, len(corpus)))
                m = mutants.score(self.prog, sample, self.build, runner, s.mutants,
                                  random.Random(s.seed), s.include, s.jobs)
                report["planted_mistakes"] = m
                thin = thin or m["caught"] < s.min_caught * m["total"]
            verdict = "thin" if thin else "match"
        report["verdict"] = verdict
        report["seconds"] = round(time.monotonic() - started, 1)
        extra = random.Random(s.seed).sample(corpus, min(SAVED, len(corpus)))
        saved = {case.key(): (case, want) for case, want in notable + extra}
        return Result(verdict, report, bad, list(saved.values()))

    # ---- making a counterexample small enough to read

    def _shrink(self, m: Mismatch, runner: Runner, exe: Path) -> Mismatch:
        best = m
        budget = [400]

        def still_wrong(case: Case) -> bool:
            nonlocal best
            if budget[0] <= 0:
                return False
            budget[0] -= 1
            out, _, error = runner.trace(self.ref.traced, case)
            if error or not out.finished:
                return False
            want = runner.run(self.ref.exe, case)
            got = runner.run(exe, case)
            if want.finished and got != want:
                best = Mismatch(case, want, got, m.found_at, runner.stderr())
                return True
            return False

        for name in sorted(m.case.files):
            size = max(1, len(best.case.files[name]) // 2)
            while size:  # drop runs of records, shorter and shorter
                i = 0
                while i < len(best.case.files[name]):
                    smaller = best.case.copy()
                    del smaller.files[name][i:i + size]
                    if not still_wrong(smaller):
                        i += size
                size //= 2
            for f in (x for x in self.prog.inputs if x.path == name):
                self._plain_fields(f, name, lambda: best.case, still_wrong)
        return best

    @staticmethod
    def _plain_fields(f, name, current, still_wrong):
        """Try zeros and spaces for each field of each record that's left."""
        for i in range(len(current().files[name])):
            layout = f.records[0]
            if len(layout) < 2:
                return
            at = 0
            for fld in layout:
                line = current().files[name][i]
                if at + fld.size <= len(line):
                    plain = Generator.encode(fld, 0) if fld.numeric else "A".ljust(fld.size)
                    if line[at:at + fld.size] != plain:
                        simpler = current().copy()
                        simpler.files[name][i] = line[:at] + plain + line[at + fld.size:]
                        still_wrong(simpler)
                at += fld.size


def _kind(error: str) -> str:
    """A runtime error without the particular value in it."""
    import re
    return re.sub(r"\s*\(.*?\)|: ?'.*?'|\b\d+\b", "", error).strip()


def _sha(path: Path) -> str:
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def replay(rust: Path, corpus: list[tuple[Case, Outcome]], timeout: float = 2.0) -> list[int]:
    """Run saved inputs against saved answers. Needs rustc, not GnuCOBOL."""
    with tempfile.TemporaryDirectory() as d, Runner(timeout) as runner:
        exe = Path(d) / "translation"
        rustc(rust, exe)
        return [i for i, (case, want) in enumerate(corpus) if runner.run(exe, case) != want]
