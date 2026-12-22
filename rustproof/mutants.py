"""Would the fuzzing have noticed?

No mismatch means little if the inputs never get near the interesting cases.
So rustproof makes small mistakes in the original on purpose, the kind a
translator makes (`>` for `>=`, a lost ROUNDED, a constant off by one), and
runs each wrong program on the same inputs. A mistake whose output never
differs is one the inputs would also have missed in the Rust.
"""

from __future__ import annotations

import random
import re
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from pathlib import Path

from .cobol import Program
from .generate import Case
from .run import BuildError, Outcome, Runner, cobc


@dataclass
class Mutant:
    line: int
    before: str
    after: str
    text: str  # the whole program


SWAPS = [
    (r"(?<= )>=(?= )", ">"), (r"(?<= )<=(?= )", "<"),
    (r"(?<= )>(?= )", ">="), (r"(?<= )<(?= )", "<="),
    (r"(?<=[\w)] )=(?= )", "NOT ="), (r"\bNOT =", "="),
    (r"\bGREATER THAN\b(?! OR)", "NOT LESS THAN"), (r"\bLESS THAN\b(?! OR)", "NOT GREATER THAN"),
    (r"(?<= )\+(?= )", "-"), (r"(?<=[\w)] )-(?= )", "+"),
    (r"(?<= )\*(?= )", "+"), (r"(?<= )/(?= )", "*"),
    (r" ROUNDED\b", ""), (r"\bAND\b", "OR"), (r"\bOR\b(?! EQUAL)", "AND"),
    (r"\bZEROS?\b", "1"), (r"\bNOT (?=[A-Z])", ""),
]


def _blank_literals(line: str) -> str:
    return re.sub(r'"[^"]*"|\'[^\']*\'', lambda m: '"' * len(m.group(0)), line)


def candidates(prog: Program) -> list[Mutant]:
    """Every single-token mistake in the PROCEDURE DIVISION."""
    lines = prog.source.split("\n")
    fixed = not re.search(r">>\s*SOURCE\s+(?:FORMAT\s+)?(?:IS\s+)?FREE", prog.source, re.I)
    start = next(i for i, l in enumerate(lines) if re.search(r"\bPROCEDURE\s+DIVISION\b", l, re.I))
    out = []
    for i in range(start + 1, len(lines)):
        line = lines[i].rstrip("\r")
        if fixed and line[6:7] in ("*", "/", "-") or line.lstrip().startswith("*>"):
            continue
        body = _blank_literals(line).upper()
        edits = [(m.start(), m.end(), new) for pat, new in SWAPS for m in re.finditer(pat, body)]
        # Numbers, but not the digits inside names, pictures or column areas.
        for m in re.finditer(r"(?<![\w.\-(:])\d+(?![\w\-])(?!\.\d)", body):
            if not fixed or m.start() >= 7:
                edits.append((m.start(), m.end(), str(int(m.group(0)) + 1)))
        for m in re.finditer(r"\bADD (\S+) TO\b", body):
            edits.append((m.start(), m.end(), f"SUBTRACT {line[m.start(1):m.end(1)]} FROM"))
        for m in re.finditer(r"\bSUBTRACT (\S+) FROM\b", body):
            edits.append((m.start(), m.end(), f"ADD {line[m.start(1):m.end(1)]} TO"))
        for a, b, new in edits:
            changed = line[:a] + new + line[b:]
            if fixed and len(changed.rstrip()) > 72:
                changed = changed[:7] + changed[7:].replace("  ", "", 2)
                if len(changed.rstrip()) > 72:
                    continue
            text = "\n".join([*lines[:i], changed, *lines[i + 1:]])
            out.append(Mutant(i + 1, line.strip(), changed.strip(), text))
    return out


def score(prog: Program, corpus: list[tuple[Case, Outcome]], build: Path, runner: Runner,
          limit: int, rng: random.Random, include: list[str], jobs: int) -> dict:
    """How many of `limit` random mistakes the corpus exposes."""
    pool = candidates(prog)
    chosen = pool if len(pool) <= limit else rng.sample(pool, limit)
    chosen.sort(key=lambda m: m.line)

    def attempt(k: int) -> bool | None:
        src, exe = build / f"m{k}.cbl", build / f"m{k}"
        src.write_text(chosen[k].text, encoding="latin-1")
        try:
            cobc(src, exe, [str(prog.path.parent), *include])
        except BuildError:
            return None  # not a program; doesn't count
        try:
            return any(runner.run(exe, case) != want for case, want in corpus)
        finally:
            exe.unlink()
            src.unlink()

    with ThreadPoolExecutor(jobs) as ex:
        results = list(ex.map(attempt, range(len(chosen))))
    tried = [(m, r) for m, r in zip(chosen, results) if r is not None]
    return {
        "total": len(tried),
        "caught": sum(r for _, r in tried),
        "missed": [{"line": m.line, "before": m.before, "after": m.after} for m, r in tried if not r],
    }
