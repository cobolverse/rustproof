"""Compile and run both programs, and say what each one did.

The reference is GnuCOBOL. The original is compiled twice: once the way it
would be in production, whose behaviour the Rust has to match, and once with
`-debug -ftraceall`. The second build says which statements ran, and it stops
with an error where the first silently carries on after reading outside a table
or doing arithmetic on letters. What a program does after that is an accident
of the compiler, so those inputs are set aside and counted, not compared.
"""

from __future__ import annotations

import os
import re
import resource
import shutil
import subprocess
import tempfile
import threading
from dataclasses import dataclass
from pathlib import Path

from .cobol import Program
from .generate import Case

MAX_OUTPUT = 1_000_000  # bytes per file; a program writing more is running away, and is killed
EDITION = "2021"


class BuildError(Exception):
    """A compiler said no; the message is what it said."""


@dataclass(frozen=True)
class Outcome:
    code: int | None  # None: still running at the time limit
    stdout: bytes
    files: tuple[tuple[str, bytes], ...]  # files it wrote or changed

    @property
    def finished(self) -> bool:
        """It ended by itself: not at the time limit, nor killed by a signal."""
        return self.code is not None and self.code >= 0

    def to_json(self) -> dict:
        return {
            "code": self.code, "stdout": self.stdout.decode("latin-1"),
            "files": {n: b.decode("latin-1") for n, b in self.files},
        }

    @staticmethod
    def from_json(d: dict) -> "Outcome":
        return Outcome(d["code"], d["stdout"].encode("latin-1"),
                       tuple((n, t.encode("latin-1")) for n, t in sorted(d["files"].items())))


def _compile(cmd: list[str], cwd: Path | None = None) -> str:
    p = subprocess.run(cmd, capture_output=True, text=True, errors="replace", cwd=cwd)
    said = "\n".join(l for l in p.stderr.splitlines() if "_FORTIFY_SOURCE" not in l and
                     "previous definition" not in l)
    if p.returncode:
        raise BuildError(said or p.stdout)
    return said


def cobc(source: Path, exe: Path, include: list[str] = (), instrumented: bool = False) -> None:
    cmd = ["cobc", "-x", "-o", str(exe)]
    if instrumented:
        cmd += ["-debug", "-ftraceall"]
    for d in [source.parent, *include]:
        cmd += ["-I", str(d)]
    _compile([*cmd, str(source)])


def rustc(source: Path, exe: Path) -> None:
    """Overflow checks stay on: wrapping quietly would be a new way to be wrong."""
    _compile(["rustc", "--edition", EDITION, "-O", "-C", "overflow-checks=on", "-F", "unsafe-code",
              "-D", "warnings", "--crate-name", "translated", "-o", str(exe), str(source)])


def _limits(size: int):
    resource.setrlimit(resource.RLIMIT_FSIZE, (size, size))
    resource.setrlimit(resource.RLIMIT_CORE, (0, 0))
    resource.setrlimit(resource.RLIMIT_AS, (2 << 30, 2 << 30))


class Runner:
    """Runs programs on cases, each in an emptied scratch directory of its own thread."""

    def __init__(self, timeout: float = 2.0):
        self.timeout = timeout
        self.root = Path(tempfile.mkdtemp(prefix="rustproof-"))
        self._local = threading.local()

    def close(self):
        shutil.rmtree(self.root, ignore_errors=True)

    def __enter__(self):
        return self

    def __exit__(self, *_):
        self.close()

    def _scratch(self) -> Path:
        d = getattr(self._local, "dir", None)
        if d is None:
            d = self._local.dir = Path(tempfile.mkdtemp(dir=self.root))
            (d / "work").mkdir()
        for f in (d / "work").iterdir():
            shutil.rmtree(f) if f.is_dir() else f.unlink()
        return d

    def run(self, exe: Path, case: Case, env: dict[str, str] | None = None,
            max_file: int = MAX_OUTPUT) -> Outcome:
        d = self._scratch()
        work = d / "work"
        given = {n: case.contents(n) for n in case.files}
        for name, data in given.items():
            if name:
                (work / name).write_bytes(data)
        (d / "stdin").write_bytes(given.get("", b""))
        # Files, not pipes: a runaway program hits the size limit instead of filling memory.
        with open(d / "stdin", "rb") as i, open(d / "stdout", "wb") as o, open(d / "stderr", "wb") as e:
            try:
                p = subprocess.run([str(exe)], cwd=work, stdin=i, stdout=o, stderr=e, timeout=self.timeout,
                                   env={"PATH": "/usr/bin:/bin", **(env or {})}, preexec_fn=lambda: _limits(max_file))
                code = p.returncode
            except subprocess.TimeoutExpired:
                code = None
        files = []
        for f in sorted(work.iterdir()):
            data = f.read_bytes()
            if given.get(f.name) != data:
                files.append((f.name, data))
        return Outcome(code, (d / "stdout").read_bytes(), tuple(files))

    def stderr(self) -> str:
        """What the last program run on this thread wrote to standard error."""
        return (self._local.dir / "stderr").read_text(errors="replace")

    def trace(self, exe: Path, case: Case) -> tuple[Outcome, set[tuple[str, int]], str]:
        """Run the instrumented build: outcome, statements reached, runtime error if any."""
        log = self._scratch() / "trace"
        log.unlink(missing_ok=True)
        out = self.run(exe, case, {"COB_SET_TRACE": "Y", "COB_TRACE_FILE": str(log)}, 20 * MAX_OUTPUT)
        seen, source = set(), ""
        if log.exists():
            with open(log, errors="replace") as f:
                last = None
                for line in f:
                    if line == last:
                        continue
                    last = line
                    if line.startswith("Source:"):
                        source = os.path.basename(line.split("'")[1]) if "'" in line else ""
                    elif not any(x in line for x in ("Entry:", "Paragraph:", "Section:")):
                        m = re.search(r"Line:\s+(\d+)\s*$", line)
                        if m:
                            seen.add((source, int(m.group(1))))
        error = ""
        if out.code not in (0, None):
            m = re.search(r"(?:libcob: )?(?:[^\n]*?:\d+: )?error: ([^\n]*)", self.stderr())
            error = m.group(1) if m else ""
        return out, seen, error


def versions() -> dict[str, str]:
    def first(cmd):
        try:
            return subprocess.run(cmd, capture_output=True, text=True).stdout.splitlines()[0]
        except (OSError, IndexError):
            return "not installed"
    return {"cobc": first(["cobc", "--version"]), "rustc": first(["rustc", "--version"])}


class Reference:
    """The original program, built both ways."""

    def __init__(self, prog: Program, build: Path, include: list[str] = ()):
        self.exe, self.traced = build / "original", build / "original-traced"
        try:
            cobc(prog.path, self.exe, include)
            cobc(prog.path, self.traced, include, instrumented=True)
        except BuildError as e:
            raise SystemExit(f"rustproof: GnuCOBOL rejects {prog.path}:\n{e}")
