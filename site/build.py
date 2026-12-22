#!/usr/bin/env python3
"""Build the page: site/ plus data.json, made from the reports in examples/.

Nothing on the page is typed in by hand: the numbers are those of the last
`rustproof modernize --replay`, which CI runs just before this.
"""

import hashlib
import json
import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from rustproof import gate  # noqa: E402

ORDER = {
    "loan": "Loan schedule",
    "payroll": "Weekly payroll",
    "ledger": "Account ledger",
    "orders": "CSV orders",
    "datechk": "Date checker",
}


def example(name: str, title: str) -> dict:
    d = ROOT / "examples" / name
    report = json.loads((d / "report.json").read_text())
    for kind, f in (("cobol", d / f"{name}.cbl"), ("rust", d / f"{name}.rs")):
        if hashlib.sha256(f.read_bytes()).hexdigest() != report[f"{kind}_sha256"]:
            raise SystemExit(f"{f} changed after its report was made: run make examples")
    rounds = []
    for n, outcome in enumerate(report["rounds"], 1):
        said = d / "rounds" / f"{n}.md"
        code = (d / "rounds" / f"{n}.rs").read_text()
        rounds.append({"outcome": outcome, "code": code, "said": said.read_text() if said.exists() else "",
                       **gate.measure(code)})
    return {
        "name": name, "title": title, "cobol": (d / f"{name}.cbl").read_text(), "rounds": rounds,
        "verdict": report["verdict"], "cases": report["cases"], "statements": report["statements"],
        "planted": report["planted_mistakes"], "tools": report["tools"],
    }


def main():
    out = ROOT / "build" / "site"
    shutil.rmtree(out, ignore_errors=True)
    out.mkdir(parents=True)
    for f in ("index.html", "style.css", "app.js", "favicon.svg"):
        shutil.copy(ROOT / "site" / f, out / f)
    data = [example(n, t) for n, t in ORDER.items()]
    (out / "data.json").write_text(json.dumps(data))
    print(f"{out}: {len(data)} examples")


if __name__ == "__main__":
    main()
