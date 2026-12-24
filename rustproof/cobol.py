"""What rustproof needs to know about a COBOL program, read from cobfront's AST.

The fuzzer has to know which files the program reads, how their records are
laid out, what it ACCEPTs, and which literals it compares against. The coverage
report has to know where the statements are. Everything comes from
`cobfront parse`, the family's shared COBOL front end, so there is no second
COBOL parser here.
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
from dataclasses import dataclass, field
from decimal import Decimal, InvalidOperation
from pathlib import Path


class Unsupported(Exception):
    """The program does something rustproof can't check yet. Said out loud, never guessed."""


@dataclass
class Field:
    """One elementary item of an input record, or one ACCEPTed item."""

    name: str
    numeric: bool
    size: int  # bytes in the record
    digits: int = 0
    scale: int = 0
    signed: bool = False
    sign_separate: bool = False
    sign_leading: bool = False
    values: list = field(default_factory=list)  # from its level 88s: (low, high or None)


@dataclass
class InputFile:
    path: str  # as the program opens it; "" is standard input
    records: list[list[Field]]  # one layout per 01 under the FD
    line_sequential: bool
    may_be_missing: bool  # SELECT has FILE STATUS, so the program can cope


@dataclass
class Program:
    path: Path
    name: str
    inputs: list[InputFile]
    outputs: list[str]
    accepts: list[list[Field]]  # one layout per ACCEPT, in source order
    accept_ends: list[str]  # literals an ACCEPTed item is compared with: likely "stop" answers
    compared: dict[str, list[str]]  # item name -> literals it is compared with
    numbers: list[Decimal]
    texts: list[str]
    statements: set[tuple[str, int]]  # (source file name, line) of every executable statement
    source: str
    copybooks: dict[str, str]


# Statements that `cobc -ftraceall` doesn't report, so they can't count as missed.
UNTRACED = {"NextSentence", "Continue", "Exit", "Entry"}

CLOCK_AND_CHANCE = {
    "CURRENT-DATE", "RANDOM", "WHEN-COMPILED", "SECONDS-PAST-MIDNIGHT",
    "FORMATTED-CURRENT-DATE", "MODULE-DATE", "MODULE-TIME",
}


def find_cobfront() -> str:
    exe = os.environ.get("COBFRONT") or shutil.which("cobfront")
    if not exe:
        raise SystemExit(
            "rustproof: cobfront not found. Build it (scripts/get-deps.sh) and put it on PATH, "
            "or set COBFRONT=/path/to/cobfront"
        )
    return exe


def walk(node):
    """Every dict in the tree, outermost first."""
    stack = [node]
    while stack:
        n = stack.pop()
        if isinstance(n, dict):
            yield n
            stack.extend(reversed(list(n.values())))
        elif isinstance(n, list):
            stack.extend(reversed(n))


def literal_value(node) -> str | None:
    lit = node.get("lit") if isinstance(node, dict) else None
    return lit["value"] if lit and lit.get("value") is not None else None


def _elementary(item: dict, sign: dict | None = None) -> list[Field]:
    """The elementary items under `item`, in record order, OCCURS unrolled."""
    if item["level"] in (66, 78, 88):
        return []
    sign = item.get("sign") or sign
    kids = [c for c in item["children"] if c["level"] not in (66, 78, 88)]
    if kids:
        # A REDEFINES is a second view of bytes that are generated already.
        fields = [f for c in kids if not c.get("redefines") for f in _elementary(c, sign)]
    else:
        fields = [_field(item, sign)]
    occurs = [item.get("occurs"), *item.get("inner_occurs", [])]
    for occ in filter(None, occurs):
        if occ.get("depending_on"):
            raise Unsupported(f"{item['name']}: OCCURS DEPENDING ON in an input record")
        fields = fields * occ["max"]
    return fields


def _field(item: dict, sign: dict | None) -> Field:
    name = item.get("name") or "FILLER"
    pic = item.get("picture")
    usage = item.get("usage")
    if usage and usage.get("type") != "Display":
        raise Unsupported(f"{name}: only DISPLAY items can be generated in input data, not {usage}")
    if not pic:
        raise Unsupported(f"{name}: no PICTURE")
    values = []
    for cond in item["children"]:
        if cond["level"] != 88:
            continue
        for v in cond["condition_values"]:
            low = literal_value(v["from"])
            if low is not None:
                values.append((low, literal_value(v["thru"]) if v.get("thru") else None))
    numeric = pic["category"] == "Numeric"
    separate = bool(sign and sign["separate"] and pic["signed"])
    size = pic["size"]
    if separate and size == pic["digits"]:
        size += 1
    return Field(
        name=name, numeric=numeric, size=size,
        digits=pic["digits"] if numeric else 0,
        scale=pic["scale"] if numeric else 0,
        signed=pic["signed"], sign_separate=separate,
        sign_leading=bool(sign and sign["leading"]),
        values=values,
    )


def parse(path: str | Path, include: list[str] = ()) -> Program:
    """Read a COBOL program. Raises Unsupported when its inputs can't be generated."""
    path = Path(path)
    cmd = [find_cobfront(), "parse", "--compact"]
    for d in include:
        cmd += ["-I", str(d)]
    out = subprocess.run([*cmd, str(path)], capture_output=True, text=True)
    if not out.stdout.strip():
        raise SystemExit(f"rustproof: cobfront could not read {path}:\n{out.stderr}")
    tree = json.loads(out.stdout)
    errors = [d for d in tree["diagnostics"] if d.get("severity", "").lower() == "error"]
    if out.returncode or errors:
        raise SystemExit(f"rustproof: cobfront can't parse {path}:\n{out.stderr or errors}")
    if len(tree["programs"]) != 1:
        raise Unsupported("more than one program in the source file")
    prog = tree["programs"][0]
    if prog["nested"]:
        raise Unsupported("nested programs")
    if prog["procedure"]["using"]:
        raise Unsupported(
            "a subprogram (PROCEDURE DIVISION USING). rustproof checks whole programs: "
            "write a small driver that reads the parameters from a file and CALLs it"
        )
    data, proc = prog["data"], prog["procedure"]
    if data["screen"]:
        raise Unsupported("SCREEN SECTION")

    stmts = [n for n in walk(proc) if "stmt" in n]
    kinds: dict[str, list[dict]] = {}
    for s in stmts:
        kinds.setdefault(s["stmt"]["type"], []).append(s["stmt"])
    for bad in ("Call", "Exec", "Unparsed", "Start", "Rewrite", "Delete"):
        if bad in kinds:
            raise Unsupported(f"{bad.upper()} statements")
    for n in walk(proc):
        if n.get("type") == "Function":
            fn = n["call"]["name"].upper()
            if fn in CLOCK_AND_CHANCE:
                raise Unsupported(f"FUNCTION {fn}: two runs would not give the same output")

    items = {}
    for section in ("working_storage", "local_storage", "linkage"):
        for n in walk(data[section]):
            if n.get("level") and n.get("name"):
                items.setdefault(n["name"].upper(), n)
    for f in data["files"]:
        for n in walk(f["records"]):
            if n.get("level") and n.get("name"):
                items.setdefault(n["name"].upper(), n)

    inputs, outputs = _files(prog, kinds)

    accepts, accept_names = [], set()
    for a in kinds.get("Accept", []):
        if a["from"]:
            raise Unsupported(f"ACCEPT ... FROM {' '.join(a['from'])}")
        name = a["target"]["name"].upper()
        accept_names.add(name)
        accepts.append(_elementary(items[name]))

    ends, compared = [], {}
    numbers, texts = {Decimal(0), Decimal(1)}, set()
    for n in walk([proc, data]):
        lit = n.get("lit")
        if isinstance(lit, dict):
            if lit["kind"] == "Numeric":
                try:
                    numbers.add(Decimal(lit["value"]))
                except InvalidOperation:
                    pass
            elif lit["kind"] == "Alphanumeric" and lit["value"]:
                texts.add(lit["value"])
        if n.get("type") == "Relation":
            sides = [_operand(n["left"]), _operand(n["right"])]
            for one, other in (sides, sides[::-1]):
                if one[0] and other[1] is not None:
                    compared.setdefault(one[0], set()).add(other[1])
                    if one[0] in accept_names:
                        ends.append(other[1])

    files = [Path(f).name for f in tree["files"]]
    statements = {
        (files[s["pos"]["file"]], s["pos"]["line"])
        for s in stmts if s["stmt"]["type"] not in UNTRACED
    }
    return Program(
        path=path, name=prog["name"].upper(), inputs=inputs, outputs=outputs,
        accepts=accepts, accept_ends=sorted(set(ends)),
        compared={k: sorted(v) for k, v in compared.items()},
        numbers=sorted(numbers), texts=sorted(texts), statements=statements,
        source=path.read_text(encoding="latin-1"),
        copybooks={Path(f).name: Path(f).read_text(encoding="latin-1") for f in tree["files"][1:]},
    )


def _operand(expr: dict) -> tuple[str | None, str | None]:
    """(identifier, None) or (None, literal) for a plain operand, else (None, None)."""
    op = expr.get("operand") or {}
    if op.get("type") == "Ident":
        return op["ident"]["name"].upper(), None
    if op.get("type") == "Literal":
        return None, op["lit"]["value"]
    return None, None


def _files(prog: dict, kinds: dict) -> tuple[list[InputFile], list[str]]:
    modes: dict[str, set[str]] = {}
    for o in kinds.get("Open", []):
        for e in o["entries"]:
            for f in e["files"]:
                modes.setdefault(f.upper(), set()).add(e["mode"])
    for s in kinds.get("Sort", []) + kinds.get("Merge", []):
        source = s["input"].get("files", []) if "input" in s else s["using"]
        for f in source:
            modes.setdefault(f.upper(), set()).add("Input")
        for f in s["output"].get("files", []):
            modes.setdefault(f.upper(), set()).add("Output")

    selects = {f["name"].upper(): f for f in prog["environment"]["files"]}
    inputs, outputs = [], []
    for fd in prog["data"]["files"]:
        name = fd["name"].upper()
        used = modes.get(name)
        if fd["sort"] or not used:
            continue
        select = selects[name]
        org = select["organization"]
        if org not in ("LineSequential", "Sequential", "Unspecified"):
            raise Unsupported(f"{name}: ORGANIZATION {org}")
        assign = select["assign"][0] if select["assign"] else ""
        if assign[:1] in "\"'":
            target = assign[1:-1]
            if not target or "/" in target or "\\" in target or target.startswith("."):
                raise Unsupported(f"{name}: ASSIGN TO {assign}: use a plain file name")
        elif assign.upper() in ("KEYBOARD", "DISPLAY"):
            target = ""
        else:
            raise Unsupported(f"{name}: ASSIGN TO {assign}: use a literal file name")
        if used & {"InputOutput", "Extend"}:
            raise Unsupported(f"{name}: opened I-O or EXTEND")
        if "Output" in used:
            if target:
                outputs.append(target)
            continue
        inputs.append(InputFile(
            path=target,
            records=[_elementary(r) for r in fd["records"]],
            line_sequential=org == "LineSequential" or not target,
            may_be_missing=bool(select["file_status"]) and bool(target),
        ))
    return inputs, outputs
