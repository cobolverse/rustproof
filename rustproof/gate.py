"""What the Rust has to look like before it is run.

Two reasons to refuse a translation. It isn't what was asked for: readable,
safe Rust, not COBOL spelled in Rust. Or it reaches for something no batch
program translation needs, such as starting processes or opening sockets: the
code was written by a model from input nobody vetted, and it is about to run
on this machine. This is a tripwire, not a sandbox; run untrusted COBOL in a
container.
"""

from __future__ import annotations

import re
import shutil
import subprocess
import tempfile
from pathlib import Path

LONGEST_FUNCTION = 70  # lines

FORBIDDEN = [
    (r"\bunsafe\b", "unsafe code"),
    (r"\bstatic\s+mut\b", "a mutable static: pass state in a struct instead"),
    (r"\bstd\s*::\s*net\b|\bTcp\w+|\bUdp\w+|\bUnix(?:Stream|Listener|Datagram)\b", "network access"),
    (r"\bCommand\b", "starting other programs"),
    (r"\binclude(?:_str|_bytes)?\s*!", "include macros"),
    (r"\b(?:option_)?env\s*!|\benv\s*::", "the environment: the original doesn't read it"),
    (r"#\s*!?\s*\[\s*(?:path|link|no_mangle|export_name|allow)\b", "this attribute"),
    (r"\bextern\b", "extern"),
    (r"\b(?:asm|global_asm)\s*!", "inline assembly"),
    (r"\bstd\s*::\s*\{[^}]*\b(?:net|env)\b", "network or environment access"),
    (r"\bstd\s+as\b|\buse\s+std\s*::\s*\*", "renaming or globbing std"),
    (r"\bremove_dir_all\b|\bremove_file\b|\brename\s*\(|\bfs\s*::\s*(?:copy|rename)\b", "deleting or moving files"),
]


def strip(code: str) -> str:
    """The code with comments and the insides of literals blanked, newlines kept."""
    token = re.compile(
        r'//[^\n]*|/\*.*?\*/|b?r(#*)".*?"\1|b?"(?:\\.|[^"\\])*"|b?\'(?:\\.[^\']*|[^\'\\])\'', re.S)

    def blank(m):
        t = m.group(0)
        if t.startswith("/"):
            return re.sub(r"[^\n]", " ", t)
        return '"' + re.sub(r"[^\n]", " ", t[1:-1]) + '"'
    return token.sub(blank, code)


def functions(code: str) -> list[tuple[str, int, int]]:
    """(name, first line, number of lines) of every function."""
    bare, found = strip(code), []
    for m in re.finditer(r"\bfn\s+(\w+)", bare):
        start = bare.find("{", m.end())
        semi = bare.find(";", m.end())
        if start < 0 or 0 <= semi < start and "[" not in bare[m.end():semi]:
            continue
        depth = 0
        for i in range(start, len(bare)):
            depth += (bare[i] == "{") - (bare[i] == "}")
            if depth == 0:
                first = bare.count("\n", 0, m.start()) + 1
                found.append((m.group(1), first, bare.count("\n", m.start(), i) + 1))
                break
    return found


def check(code: str) -> list[str]:
    """Reasons to send the code back. Empty when it's acceptable."""
    bare, problems = strip(code), []
    for pattern, what in FORBIDDEN:
        m = re.search(pattern, bare)
        if m:
            problems.append(f"line {bare.count(chr(10), 0, m.start()) + 1}: not allowed: {what}")
    for name, line, length in functions(code):
        if length > LONGEST_FUNCTION:
            problems.append(f"line {line}: fn {name} is {length} lines long; the limit is {LONGEST_FUNCTION}")
    names = sorted(set(re.findall(r"\b(?:ws|wk|fd|ls)_\w+", bare, re.I)))
    if names:
        problems.append("names copied from COBOL's sections instead of saying what they mean: " + ", ".join(names[:5]))
    return problems


def clippy(source: Path) -> list[str]:
    """What clippy, Rust's own style checker, has to say. Nothing if it isn't installed."""
    if not shutil.which("clippy-driver"):
        return []
    with tempfile.TemporaryDirectory() as d:
        p = subprocess.run(["clippy-driver", "--edition", "2021", "--emit=metadata", "--crate-name", "translated",
                            "--out-dir", d, "-W", "clippy::all", "--error-format=short", str(source)],
                           capture_output=True, text=True)
    said = (re.match(r".*?:(\d+):\d+: warning: (.*)", l) for l in p.stderr.splitlines())
    return [f"line {m.group(1)}: clippy: {m.group(2)}" for m in said if m]


def measure(code: str) -> dict:
    lines = [l for l in strip(code).splitlines() if l.strip()]
    fns = functions(code)
    return {
        "lines": len(lines),
        "functions": len(fns),
        "longest_function": max((n for _, _, n in fns), default=0),
    }
