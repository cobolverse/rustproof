"""Input data for the program under test.

Three sources, mixed:

- the record layouts: every field gets a value its PICTURE allows, biased to
  the values programs get wrong (0, 1, the maximum, one either side of every
  number the program mentions, its level 88 values, the previous record's key);
- mutation of inputs that reached new statements earlier (coverage guidance);
- seeds: sample inputs someone supplies for formats a PICTURE can't describe,
  such as CSV in a PIC X(80).

Everything comes from one random.Random, so a seed number replays a run.
"""

from __future__ import annotations

import json
import random
import re
from dataclasses import dataclass, field
from decimal import Decimal
from pathlib import Path

from .cobol import Field, InputFile, Program


@dataclass
class Case:
    """One complete input: standard input and the data files, as records without newlines."""

    files: dict[str, list[str]] = field(default_factory=dict)  # "" is standard input
    raw: frozenset[str] = frozenset()  # files whose records have no newline between them

    def contents(self, name: str) -> bytes:
        end = "" if name in self.raw else "\n"
        return "".join(r + end for r in self.files[name]).encode("latin-1")

    def key(self) -> str:
        return json.dumps(self.files, sort_keys=True)

    def copy(self) -> "Case":
        return Case({k: list(v) for k, v in self.files.items()}, self.raw)

    def to_json(self) -> dict:
        return {"files": self.files, "raw": sorted(self.raw)}

    @staticmethod
    def from_json(d: dict) -> "Case":
        return Case({k: list(v) for k, v in d["files"].items()}, frozenset(d["raw"]))


WORDS = ["A", "SMITH", "O'BRIEN", "ACME CO", "x", "Zz", "0", "12", "-", "N/A", "THE QUICK BROWN FOX"]
LETTERS = "ABCDEFGHIJKLMNOPQRSTUVWXYZ"


class Generator:
    def __init__(self, prog: Program, rng: random.Random, seeds: list[Case] = ()):
        self.prog, self.rng = prog, rng
        self.seeds = list(seeds)
        self.pool: list[Case] = list(seeds)  # inputs worth mutating
        self.raw = frozenset(f.path for f in prog.inputs if not f.line_sequential)
        self.fresh = 0
        self.heavy = 0  # see make(): +1 or -1 while building an overflow case

    def next(self) -> Case:
        """The next input. Seeds go first, unchanged."""
        if self.fresh < len(self.seeds):
            self.fresh += 1
            return self.seeds[self.fresh - 1].copy()
        # With seeds the layouts are usually too vague to be worth much.
        mutate = 0.85 if self.seeds else 0.45
        if self.pool and self.rng.random() < mutate:
            return self.mutate(self.rng.choice(self.pool))
        return self.make()

    # ---- from the layouts

    def make(self) -> Case:
        case = Case(raw=self.raw)
        # Now and then, every number is huge, of one sign and on one key, so that
        # the totals overflow. Random values cancel out and never get there.
        self.heavy = self.rng.choice([1, -1]) if self.rng.random() < 0.12 else 0
        for f in self.prog.inputs:
            if f.may_be_missing and self.rng.random() < 0.02:
                continue
            case.files[f.path] = self.records(f)
        if self.prog.accepts:
            case.files[""] = self.answers()
        self.heavy = 0
        return case

    def records(self, f: InputFile) -> list[str]:
        r = self.rng
        count = r.choice([0, 1, 1, 2, 3, 3, 5, 8, 8, 13, 20, 20, 60])
        if self.heavy:
            count = r.choice([15, 40, 90])
        out: list[str] = []
        previous: list[str] | None = None
        for _ in range(count):
            layout = r.choice(f.records)
            if previous and len(previous) == len(layout) and (self.heavy or r.random() < 0.6):
                # Keep most of the last record: control breaks and duplicate keys.
                keep = r.choice([0.3, 0.6, 0.9])
                if self.heavy:
                    keep = 0.97
                values = [p if r.random() < keep and not (self.heavy and x.numeric) else self.value(x)
                          for p, x in zip(previous, layout)]
            else:
                values = [self.value(x) for x in layout]
            previous = values
            out.append("".join(values))
        if r.random() < 0.25:
            out.sort()
        if f.line_sequential and out and r.random() < 0.08:
            i = r.randrange(len(out))  # a short or an empty line
            out[i] = out[i][: r.randrange(len(out[i]) + 1)]
        # Line sequential files drop trailing spaces, as editors and COBOL's own WRITE do.
        if f.line_sequential and r.random() < 0.5:
            out = [x.rstrip(" ") for x in out]
        return out

    def answers(self) -> list[str]:
        r = self.rng
        lines: list[str] = []
        for _ in range(r.choice([1, 1, 2, 3, 5, 10])):
            for layout in self.prog.accepts:
                v, a = "".join(self.value(f) for f in layout), layout[0]
                if len(layout) == 1 and a.numeric and r.random() < 0.5:
                    n = self.number(a)  # as a person would type it
                    v = str(abs(n)) if a.scale == 0 else f"{abs(n) / Decimal(10 ** a.scale):.{a.scale}f}"
                lines.append(v.rstrip(" "))
        # Most programs stop on a particular answer. Without one they'd read past the end.
        for end in self.prog.accept_ends or ["0"]:
            lines += [end] * max(1, len(self.prog.accepts))
        return lines

    def value(self, f: Field) -> str:
        return self.encode(f, self.number(f)) if f.numeric else self.text(f)

    def number(self, f: Field) -> int:
        """A value for a numeric field, scaled to an integer."""
        r, top = self.rng, 10 ** f.digits - 1
        roll = r.random()
        if self.heavy and roll < 0.9:
            return (top - r.choice([0, 0, 1, r.randrange(top // 10 + 1)])) * (self.heavy if f.signed else 1)
        if f.values and roll < 0.5:
            low, high = r.choice(f.values)
            n = self.scaled(low, f)
            if high is not None:
                n = r.randint(min(n, self.scaled(high, f)), max(n, self.scaled(high, f)))
            n += r.choice([0, 0, 0, 1, -1])
        elif roll < 0.12:
            n = r.choice([0, 0, 1, top, top - 1])
        elif roll < 0.4 and f.name.upper() in self.prog.compared:
            n = self.scaled(r.choice(self.prog.compared[f.name.upper()]), f) + r.choice([0, 0, 0, 1, -1])
        elif roll < 0.5 and self.prog.numbers:
            n = self.scaled(r.choice(self.prog.numbers), f) + r.choice([0, 0, 1, -1])
        elif roll < 0.6 and self.prog.numbers:  # a multiple: leap years, dozens, full weeks
            step = max(1, abs(self.scaled(r.choice(self.prog.numbers), f)))
            n = step * r.randint(0, max(1, min(top // step, 10 ** 6)))
        elif roll < 0.75:
            n = r.randrange(10 ** r.randint(1, f.digits))
        else:
            n = r.randint(0, top)
        n = min(abs(n), top) * (-1 if n < 0 else 1)
        if f.signed:
            return -abs(n) if r.random() < 0.4 else n
        return abs(n)

    @staticmethod
    def scaled(value, f: Field) -> int:
        try:
            return int(Decimal(value) * 10 ** f.scale)
        except ArithmeticError:
            return 0

    @staticmethod
    def encode(f: Field, n: int) -> str:
        digits = str(abs(n)).zfill(f.digits)
        if not f.signed:
            return digits
        if f.sign_separate:
            sign = "-" if n < 0 else "+"
            return sign + digits if f.sign_leading else digits + sign
        if n >= 0:
            return digits
        # GnuCOBOL's sign overpunch in ASCII: 0x70 + the digit.
        at = 0 if f.sign_leading else len(digits) - 1
        return digits[:at] + chr(0x70 + int(digits[at])) + digits[at + 1:]

    def text(self, f: Field) -> str:
        r, roll = self.rng, self.rng.random()
        if f.values and roll < 0.75:
            low, high = r.choice(f.values)
            if high and len(low) == len(high) == 1:
                low = chr(r.randint(ord(low), ord(high)))
            s = low
        elif roll < 0.1:
            s = ""
        elif roll < 0.3 and f.name.upper() in self.prog.compared:
            s = r.choice(self.prog.compared[f.name.upper()])
        elif roll < 0.35 and any(len(t) <= f.size for t in self.prog.texts):
            s = r.choice([t for t in self.prog.texts if len(t) <= f.size])
        elif roll < 0.6:
            s = r.choice(WORDS)
        else:
            s = "".join(r.choice(LETTERS) for _ in range(r.randint(1, f.size)))
        return s[: f.size].ljust(f.size)

    # ---- from inputs that did something interesting

    def mutate(self, case: Case) -> Case:
        r, case = self.rng, case.copy()
        for _ in range(r.choice([1, 1, 2, 4])):
            names = [n for n in case.files if case.files[n]]
            if not names:
                return self.make()
            name = r.choice(sorted(names))
            lines = case.files[name]
            layouts = next((f.records for f in self.prog.inputs if f.path == name), None)
            i, op = r.randrange(len(lines)), r.random()
            if not name and self.prog.accepts:
                self.change_answers(lines, i, op)
                continue
            if op < 0.04:  # pile up one record, for totals and tables that overflow
                lines[i:i] = [lines[i]] * r.choice([5, 12, 30])
            elif op < 0.15:
                lines.insert(r.randrange(len(lines) + 1), lines[i])
            elif op < 0.3 and len(lines) > 1:
                del lines[i]
            elif op < 0.4:
                j = r.randrange(len(lines))
                lines[i], lines[j] = lines[j], lines[i]
            elif layouts and r.random() < 0.7 and not self._free_text(layouts):
                lines[i] = self.refield(lines[i], r.choice(layouts))
            else:
                lines[i] = self.retoken(lines[i], layouts, name in case.raw)
        return case

    def change_answers(self, lines: list[str], i: int, op: float) -> None:
        """Change what is typed at an ACCEPT, keeping an answer that ends the program.

        A number is asked for, so a number is typed: what GnuCOBOL makes of letters
        in a numeric ACCEPT isn't behaviour anyone wants carried over.
        """
        r = self.rng
        layout = r.choice(self.prog.accepts)
        if op < 0.2:
            lines.insert(i, "".join(self.value(f) for f in layout))
        elif op < 0.35 and len(lines) > 1:
            del lines[i]
        elif op < 0.6 and len(layout) > 1:
            lines[i] = self.refield(lines[i], layout)
        elif op < 0.8 or any(len(a) == 1 and a[0].numeric for a in self.prog.accepts):
            lines[i] = "".join(self.value(f) for f in layout).rstrip(" ")
        else:
            lines[i] = self.retoken(lines[i], self.prog.accepts, False)
        ends = self.prog.accept_ends or ["0"]
        if lines[-1] not in ends:
            lines += [r.choice(ends)] * len(self.prog.accepts)

    @staticmethod
    def _free_text(layouts) -> bool:
        """A record that is one long PIC X: its real format is inside the text."""
        return all(len(l) == 1 and not l[0].numeric for l in layouts)

    def refield(self, line: str, layout: list[Field]) -> str:
        """Give one or two fields of a record new values."""
        width = sum(f.size for f in layout)
        short = len(line) < width
        line = line.ljust(width)
        for _ in range(self.rng.choice([1, 1, 2])):
            k = self.rng.randrange(len(layout))
            at = sum(f.size for f in layout[:k])
            line = line[:at] + self.value(layout[k]) + line[at + layout[k].size:]
        return line.rstrip(" ") if short else line

    def retoken(self, line: str, layouts, raw: bool) -> str:
        """Change one word, number or delimiter of a line of text."""
        r = self.rng
        width = max((sum(f.size for f in l) for l in layouts), default=80) if layouts else 80
        parts = re.findall(r"[A-Za-z0-9]+|[^A-Za-z0-9]", line)
        if not parts:
            parts = [r.choice(self.prog.texts or WORDS)]
        k, op = r.randrange(len(parts)), r.random()
        if op < 0.2:
            del parts[k]
        elif op < 0.3:
            parts.insert(k, parts[k])
        elif parts[k].isdigit() and op < 0.8:
            n = int(parts[k])
            near = int(abs(r.choice(self.prog.numbers)))
            new = str(r.choice([0, 1, n + 1, max(0, n - 1), n * 10, near, near + 1, 10 ** len(parts[k]) - 1,
                                r.randrange(10 ** r.randint(1, 6))]))
            parts[k] = new.zfill(len(parts[k])) if r.random() < 0.5 else new
        elif op < 0.7:
            short = [t for t in self.prog.texts if len(t) <= 12]
            parts[k] = r.choice(short or WORDS)
        elif op < 0.85:
            parts[k] = r.choice([parts[k].lower(), parts[k].upper(), parts[k][:-1], parts[k] * 2])
        else:
            parts[k] = r.choice(WORDS + [" ", ",", ".", "-"])
        new = "".join(parts)
        return new.ljust(len(line))[: len(line)] if raw else new[:width]


def load_seeds(folder: Path, prog: Program) -> list[Case]:
    """Each subfolder is one sample input: the data files by name, and `stdin`."""
    raw = frozenset(f.path for f in prog.inputs if not f.line_sequential)
    cases = []
    for d in sorted(p for p in folder.iterdir() if p.is_dir()) if folder.is_dir() else []:
        case = Case(raw=raw)
        for f in sorted(d.iterdir()):
            text = f.read_text(encoding="latin-1")
            name = "" if f.name == "stdin" else f.name
            if name in raw:
                layout = next(x for x in prog.inputs if x.path == name).records[0]
                size = sum(x.size for x in layout)
                case.files[name] = [text[i:i + size] for i in range(0, len(text), size)]
            else:
                case.files[name] = text.splitlines()
        cases.append(case)
    return cases
