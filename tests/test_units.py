"""Everything that needs neither a COBOL compiler nor the network."""

import random
import sys
import unittest
from decimal import Decimal
from pathlib import Path
from types import SimpleNamespace as NS

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from rustproof import gate, mutants, translate  # noqa: E402
from rustproof.cobol import Field, InputFile, Program  # noqa: E402
from rustproof.generate import Case, Generator  # noqa: E402
from rustproof.run import Outcome  # noqa: E402
from rustproof.verify import Mismatch  # noqa: E402

KEY = Field("KEY", False, 3, values=[("ABC", None), ("XYZ", None)])
AMOUNT = Field("AMOUNT", True, 5, digits=5, scale=2, signed=True)


def program(source="", **changes) -> Program:
    p = Program(path=Path("t.cbl"), name="T", inputs=[InputFile("in.dat", [[KEY, AMOUNT]], True, False)],
                outputs=[], accepts=[], accept_ends=[], compared={}, numbers=[Decimal("40")], texts=[],
                statements=set(), source=source, copybooks={})
    for k, v in changes.items():
        setattr(p, k, v)
    return p


class Inputs(unittest.TestCase):
    def test_negative_numbers_are_overpunched(self):
        self.assertEqual(Generator.encode(AMOUNT, -120), "0012p")
        self.assertEqual(Generator.encode(AMOUNT, -99999), "9999y")
        self.assertEqual(Generator.encode(AMOUNT, 7), "00007")

    def test_separate_signs(self):
        lead = Field("N", True, 4, digits=3, signed=True, sign_separate=True, sign_leading=True)
        self.assertEqual(Generator.encode(lead, -5), "-005")
        lead.sign_leading = False
        self.assertEqual(Generator.encode(lead, 5), "005+")

    def test_records_fit_the_layout(self):
        g = Generator(program(), random.Random(3))
        lines = [l for _ in range(200) for l in g.make().files["in.dat"]]
        self.assertGreater(len(lines), 500)
        self.assertLessEqual(max(map(len, lines)), 8)
        self.assertTrue(any(l.startswith("ABC") for l in lines))

    def test_a_seed_replays_a_run(self):
        def run(seed):
            g = Generator(program(), random.Random(seed), [Case({"in.dat": ["ABC00001"]})])
            return [g.next().key() for _ in range(100)]
        self.assertEqual(run(1), run(1))
        self.assertNotEqual(run(1), run(2))

    def test_totals_get_the_chance_to_overflow(self):
        g = Generator(program(), random.Random(1))
        def total(case):
            return sum(int(l[3:8]) for l in case.files["in.dat"] if l[3:8].isdigit())
        self.assertGreater(max(total(g.make()) for _ in range(300)), 3_000_000)

    def test_answers_end_the_program(self):
        date = [Field("D", False, 8)]
        g = Generator(program(inputs=[], accepts=[date], accept_ends=["STOP"]), random.Random(1))
        for _ in range(100):
            g.pool.append(g.next())
            self.assertEqual(g.pool[-1].files[""][-1], "STOP")

    def test_cases_survive_json(self):
        c = Case({"": ["a"], "b": ["\xe9"]}, frozenset(["b"]))
        self.assertEqual(Case.from_json(c.to_json()), c)
        self.assertEqual(c.contents("b"), b"\xe9")


GOOD = 'use std::fs;\nfn main() {\n    println!("{:?}", fs::read("in.dat"));\n}\n'


class Gate(unittest.TestCase):
    def test_plain_code_passes(self):
        self.assertEqual(gate.check(GOOD), [])

    def test_what_is_refused(self):
        for bad in ["unsafe { }", "static mut X: u8 = 0;", "std::process::Command::new(\"sh\");",
                    "use std::{net::TcpStream};", "std::env::var(\"HOME\");", "include_str!(\"/etc/passwd\");",
                    "#![allow(dead_code)]", "extern \"C\" {}", "std::fs::remove_file(\"x\");",
                    "use std as s;", "let ws_total = 1;"]:
            self.assertTrue(gate.check(GOOD + bad), bad)

    def test_words_in_comments_and_strings_are_fine(self):
        self.assertEqual(gate.check(GOOD + '// unsafe Command\nconst A: &str = "unsafe env::var";\n'), [])

    def test_exit_codes_are_allowed(self):
        self.assertEqual(gate.check(GOOD + "use std::process::ExitCode;"), [])

    def test_a_quote_cannot_hide_code(self):
        self.assertTrue(gate.check(GOOD + "const Q: char = '\"'; fn f() { unsafe {} } const R: char = '\"';"))
        self.assertTrue(gate.check(GOOD + "fn f<'a>(x: &'a str) { unsafe {} }"))

    def test_long_functions(self):
        body = "    a();\n" * gate.LONGEST_FUNCTION
        self.assertIn("fn big is", gate.check(f"fn big() {{\n{body}}}\n")[0])


class PlantedMistakes(unittest.TestCase):
    SOURCE = "\n".join([
        "       PROCEDURE DIVISION.",
        "      * IF A > 1 in a comment",
        "           IF A > 10 AND B = \"X > 1\"",
        "               ADD 1 TO TOTAL",
        "               COMPUTE C ROUNDED = A * 1.5",
        "           END-IF.",
    ])

    def test_each_is_one_token(self):
        after = [m.after for m in mutants.candidates(program(self.SOURCE))]
        self.assertIn('IF A >= 10 AND B = "X > 1"', after)
        self.assertIn('IF A > 11 AND B = "X > 1"', after)
        self.assertIn('IF A > 10 OR B = "X > 1"', after)
        self.assertIn("SUBTRACT 1 FROM TOTAL", after)
        self.assertIn("COMPUTE C = A * 1.5", after)

    def test_comments_and_literals_are_left_alone(self):
        for m in mutants.candidates(program(self.SOURCE)):
            self.assertIn("* IF A > 1 in a comment", m.text)
            self.assertIn('"X > 1"', m.text)


class FakeClient:
    """Stands in for anthropic.Anthropic()."""

    def __init__(self, answers, tokens_in=2000, tokens_out=5000, stop="end_turn"):
        self.answers, self.sent = list(answers), []
        self.tokens_in, self.tokens_out, self.stop = tokens_in, tokens_out, stop
        self.messages = self

    def count_tokens(self, **_):
        return NS(input_tokens=self.tokens_in)

    def stream(self, **kw):
        self.sent.append({**kw, "messages": list(kw["messages"])})
        return self

    def __enter__(self):
        return self

    def __exit__(self, *_):
        pass

    def get_final_message(self):
        usage = NS(input_tokens=self.tokens_in, output_tokens=self.tokens_out,
                   cache_creation_input_tokens=0, cache_read_input_tokens=None)
        return NS(usage=usage, stop_reason=self.stop, content=[NS(type="text", text=self.answers.pop(0))])


ANSWER = f"Here it is.\n\n```rust\n{GOOD}```"


class Asking(unittest.TestCase):
    def test_the_last_program_is_taken(self):
        self.assertEqual(translate.extract("```rust\nfn main() { 1 }\n```\nBetter:\n" + ANSWER), GOOD)
        with self.assertRaises(translate.NoTranslation):
            translate.extract("I can't.")

    def test_spending_never_passes_the_limit(self):
        client = FakeClient([ANSWER] * 50, tokens_out=0)
        # The worst case: every answer uses all the room it is given.
        client.get_final_message = lambda f=client.get_final_message: self._full(client, f())
        api = translate.ClaudeAPI(3.0, client=client)
        with self.assertRaisesRegex(translate.NoTranslation, r"\$3.00 limit"):
            for _ in range(50):
                api.ask("again")
        self.assertGreater(api.dollars, 2.5)
        self.assertLessEqual(api.dollars, 3.0)

    @staticmethod
    def _full(client, message):
        message.usage.output_tokens = client.sent[-1]["max_tokens"]
        message.usage.cache_creation_input_tokens, message.usage.input_tokens = message.usage.input_tokens, 0
        return message

    def test_no_money_no_request(self):
        client = FakeClient([ANSWER])
        with self.assertRaises(translate.NoTranslation):
            translate.ClaudeAPI(0.05, client=client).ask("x")
        self.assertEqual(client.sent, [])

    def test_the_conversation_only_grows(self):
        client = FakeClient([ANSWER, ANSWER])
        api = translate.ClaudeAPI(5, client=client)
        api.ask("one")
        api.ask("two")
        first, second = (s["messages"] for s in client.sent)
        self.assertEqual(second[:1], first)
        self.assertEqual([m["role"] for m in second], ["user", "assistant", "user"])

    def test_a_cut_off_answer_is_not_used(self):
        with self.assertRaisesRegex(translate.NoTranslation, "max_tokens"):
            translate.ClaudeAPI(5, client=FakeClient([ANSWER], stop="max_tokens")).ask("x")

    def test_any_command_can_answer(self):
        echo = translate.Command([sys.executable, "-c", "import sys; sys.stdout.write(sys.stdin.read()[-200:])"])
        self.assertEqual(echo.ask(ANSWER), GOOD)

    def test_a_difference_is_shown_whole(self):
        m = Mismatch(Case({"in.dat": ["ABC"]}), Outcome(0, b"1\n", (("o", b"x"),)), Outcome(101, b"2\n", ()), 9,
                     "panicked")
        text = translate.about_mismatches([m])
        for part in ("in.dat", "ABC", "Exit code: the original's is 0, yours is 101", "(not written)", "panicked"):
            self.assertIn(part, text)


if __name__ == "__main__":
    unittest.main()
