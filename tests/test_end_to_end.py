"""With GnuCOBOL, rustc and cobfront: does it notice wrong Rust, and pass right Rust?"""

import json
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from rustproof import cobol, modernize, translate, verify  # noqa: E402
from rustproof.generate import Case  # noqa: E402
from rustproof.run import Outcome  # noqa: E402

EXAMPLES = ROOT / "examples"
HEAD = "       IDENTIFICATION DIVISION.\n       PROGRAM-ID. T.\n"


def check(name: str, change=None, cases=600):
    """Verify an example's Rust after replacing one piece of it."""
    d = EXAMPLES / name
    code = (d / f"{name}.rs").read_text()
    if change:
        assert change[0] in code, change[0]
        code = code.replace(*change, 1)
    prog = cobol.parse(d / f"{name}.cbl")
    seeds = d / "seeds"
    s = verify.Settings(cases=cases, mutants=0, seeds=seeds if seeds.is_dir() else None)
    with tempfile.TemporaryDirectory() as tmp, verify.Fuzzer(prog, s) as f:
        rs = Path(tmp) / "t.rs"
        rs.write_text(code)
        return f.verify(rs, strength=False)


@unittest.skipUnless(shutil.which("cobc") and shutil.which("rustc"), "needs cobc and rustc")
class WrongRust(unittest.TestCase):
    """Slips a translator could make. Each has to be caught."""

    def slip(self, name, old, new):
        r = check(name, (old, new))
        self.assertEqual(r.verdict, "mismatch", f"{name}: {old!r} -> {new!r} went unnoticed")
        return r

    def test_rounding(self):
        self.slip("payroll", "(amount + 50) / 100", "amount / 100")

    def test_lost_high_digits(self):
        self.slip("payroll", "GROSS_LIMIT: Cents = 100_000_000", "GROSS_LIMIT: Cents = 100_000_000_000")

    def test_exit_code(self):
        self.slip("payroll", "ExitCode::from(4)", "ExitCode::from(1)")

    def test_size_error(self):
        self.slip("ledger", ">= BALANCE_LIMIT", "> 2 * BALANCE_LIMIT")

    def test_a_file_that_differs(self):
        r = self.slip("ledger", "{account} {owed:>10} {fee_text}", "{account} {owed:>10}  {fee_text}")
        m = r.mismatches[0]
        self.assertEqual(m.expected.stdout, m.actual.stdout)
        self.assertLessEqual(len(m.case.files["trans.dat"]), 2, "not reduced")

    def test_missing_input_file(self):
        self.slip("ledger", "STATUS 35", "STATUS 30")

    def test_century_leap_years(self):
        self.slip("datechk", "|| self.year.is_multiple_of(400)", "")

    def test_a_hang(self):
        r = self.slip("orders", "any_rejected = true;", "any_rejected = true;\n                while any_rejected {}")
        self.assertIsNone(r.mismatches[0].actual.code)

    def test_a_panic(self):
        r = self.slip("loan", ".unwrap_or(0))", ".unwrap_or(0) / u64::from(digits != 6))")
        self.assertIn("panicked", r.mismatches[0].stderr)


@unittest.skipUnless(shutil.which("cobc") and shutil.which("rustc"), "needs cobc and rustc")
class RightRust(unittest.TestCase):
    def test_saved_answers(self):
        for d in sorted(p for p in EXAMPLES.iterdir() if p.is_dir()):
            rows = json.loads((d / "corpus.json").read_text())
            corpus = [(Case.from_json(r["case"]), Outcome.from_json(r["expected"])) for r in rows]
            self.assertEqual(verify.replay(d / f"{d.name}.rs", corpus), [], d.name)

    def test_the_loop_repairs(self):
        """Refused, doesn't compile, wrong, then right: each round's message says what to fix."""
        d = EXAMPLES / "payroll"
        good = (d / "payroll.rs").read_text()
        answers = ["fn main() { unsafe {} }", "fn main() { let x: u8 = \"\"; }",
                   good.replace("(amount + 50) / 100", "amount / 100"), good]
        heard = []

        class Script:
            def ask(self, message):
                heard.append(message)
                return answers[len(heard) - 1]

        done = modernize.modernize(cobol.parse(d / "payroll.cbl"), Script(),
                                   verify.Settings(cases=300, mutants=5), 5, say=lambda _: None)
        self.assertEqual([r.outcome for r in done.rounds][:3], ["rejected", "build-error", "mismatch"])
        self.assertTrue(done.behaves)
        self.assertIn("unsafe code", heard[1])
        self.assertIn("mismatched types", heard[2])
        self.assertIn("The original prints", heard[3])


@unittest.skipUnless(shutil.which("cobfront") or __import__("os").environ.get("COBFRONT"), "needs cobfront")
class Unsupported(unittest.TestCase):
    """What can't be checked is refused, with the reason."""

    def refuse(self, rest, why):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "t.cbl"
            p.write_text(HEAD + rest)
            with self.assertRaisesRegex(cobol.Unsupported, why):
                cobol.parse(p)

    def test_clock(self):
        self.refuse("       PROCEDURE DIVISION.\n           DISPLAY FUNCTION CURRENT-DATE.\n", "CURRENT-DATE")

    def test_accept_from_date(self):
        self.refuse("       DATA DIVISION.\n       WORKING-STORAGE SECTION.\n       01  D PIC 9(6).\n"
                    "       PROCEDURE DIVISION.\n           ACCEPT D FROM DATE.\n", "FROM DATE")

    def test_subprograms(self):
        self.refuse("       DATA DIVISION.\n       LINKAGE SECTION.\n       01  A PIC X.\n"
                    "       PROCEDURE DIVISION USING A.\n           GOBACK.\n", "subprogram")

    def test_calls(self):
        self.refuse("       PROCEDURE DIVISION.\n           CALL \"OTHER\".\n", "CALL")


if __name__ == "__main__":
    unittest.main()
