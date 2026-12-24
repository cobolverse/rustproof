"use strict";
const $ = (id) => document.getElementById(id);
const el = (tag, props = {}, ...kids) => {
  const e = Object.assign(document.createElement(tag), props);
  e.append(...kids);
  return e;
};

const COBOL = /(^.{6}\*.*$)|("[^"]*")|\b(IDENTIFICATION|ENVIRONMENT|DATA|PROCEDURE|DIVISION|SECTION|PROGRAM-ID|FD|SELECT|ASSIGN|PIC|VALUES?|OCCURS|REDEFINES|IF|ELSE|END-[A-Z]+|EVALUATE|WHEN|PERFORM|UNTIL|VARYING|MOVE|TO|FROM|BY|GIVING|REMAINDER|COMPUTE|ROUNDED|ADD|SUBTRACT|MULTIPLY|DIVIDE|DISPLAY|ACCEPT|READ|WRITE|OPEN|CLOSE|INPUT|OUTPUT|STOP|RUN|GO|EXIT|SEARCH|STRING|UNSTRING|INSPECT|SET|AND|OR|NOT)\b(?!-)/g;
const RUST = /(\/\/.*$)|("(?:\\.|[^"\\])*"|b?'(?:\\.|[^'\\])')|\b(fn|let|mut|const|struct|enum|impl|use|match|if|else|for|in|while|loop|return|break|continue|as|self|Self|pub|true|false|type|static)\b|\b([A-Z][A-Za-z0-9]*[a-z][A-Za-z0-9]*|u8|u32|u64|i64|usize|str|bool|char)\b/g;

function rows(into, text, pattern, missed = new Map()) {
  into.replaceChildren(...text.replace(/\n$/, "").split("\n").map((line, n) => {
    // The code gets its own box: a flex row would drop the spaces between tokens.
    const code = el("span");
    const row = el("div", { className: "row" }, el("i", { textContent: n + 1 }), code);
    let at = 0;
    for (const m of line.matchAll(pattern)) {
      code.append(line.slice(at, m.index));
      code.append(el("span", { className: m[1] ? "c" : m[2] ? "s" : m[3] ? "k" : "t", textContent: m[0] }));
      at = m.index + m[0].length;
    }
    code.append(line.slice(at));
    if (missed.has(n + 1)) {
      row.classList.add("missed");
      row.title = "A mistake planted here went unnoticed: " + missed.get(n + 1).join("; ");
    }
    return row;
  }));
  into.scrollTop = 0;
}

const NAMES = {
  rejected: "sent back by the code check", "build-error": "didn’t compile",
  mismatch: "behaved differently", thin: "no difference, thin evidence", match: "same behaviour",
};

function stat(value, of, label) {
  const dd = el("dd", {}, value);
  if (of !== null) dd.append(el("span", { className: "of", textContent: " of " + of }));
  return el("div", {}, el("dt", { textContent: label }), dd);
}

/** What Claude was told after a round: the first counterexample, or the list of complaints. */
function feedback(round) {
  if (!round.said) return "";
  const box = el("div", { className: "said" });
  if (round.outcome !== "mismatch") {
    box.append(el("p", { textContent: "Sent back before it was accepted:" }),
      el("pre", { textContent: round.said.split("\n").filter((l) => l.startsWith("- ")).join("\n") || round.said }));
    return box;
  }
  const first = round.said.split(/^## Difference \d+$/m)[1];
  const blocks = [...first.matchAll(/^(.*?):?\n```\n([\s\S]*?)\n```/gm)].map((m) => ({ title: m[1], text: m[2] }));
  box.append(el("p", { textContent: "The fuzzer found inputs where the two disagree. The first one, reduced:" }));
  const cols = el("div", { className: "cols" });
  const theirs = blocks.find((b) => /original/.test(b.title));
  for (const b of blocks) {
    const pre = el("pre");
    const other = /^Yours|yours/.test(b.title) && theirs ? theirs.text.split("\n") : null;
    b.text.split("\n").forEach((line, i) => {
      pre.append(other && other[i] !== line ? el("mark", { textContent: line }) : line, "\n");
    });
    const title = b.title.replace("The original prints", "COBOL prints").replace("Yours prints", "This Rust prints");
    cols.append(el("div", {}, el("h4", { textContent: title }), pre));
  }
  box.append(cols);
  return box;
}

function showRound(ex, n) {
  const r = ex.rounds[n];
  [...$("rounds").children].forEach((b, i) => b.setAttribute("aria-pressed", i === n));
  $("said").replaceChildren(feedback(r));
  $("rust-name").textContent = `Rust from Claude: ${r.lines} lines of code, ${r.functions} functions`;
  rows($("rust"), r.code, RUST);
}

function show(ex) {
  for (const b of $("tabs").children) {
    const on = b.dataset.name === ex.name;
    b.setAttribute("aria-selected", on);
    b.tabIndex = on ? 0 : -1;
  }
  const { cases, statements, planted } = ex;
  $("result").replaceChildren(
    stat(cases.compared.toLocaleString("en"), null, "inputs, same answer on all"),
    stat(statements.reached, statements.total, "COBOL statements reached"),
    stat(planted.caught, planted.total, "planted mistakes caught"),
  );
  $("rounds").replaceChildren(...ex.rounds.map((r, i) =>
    el("button", { type: "button", textContent: `Round ${i + 1}: ${NAMES[r.outcome]}`, onclick: () => showRound(ex, i) })));

  const missed = new Map();
  for (const m of planted.missed) missed.set(m.line, [...(missed.get(m.line) || []), m.after]);
  $("cobol-name").textContent = `COBOL: ${ex.name}.cbl`;
  rows($("cobol"), ex.cobol, COBOL, missed);
  // Skip the banner comment and the declarations: the logic is what people compare.
  const start = ex.cobol.split("\n").findIndex((l) => /PROCEDURE DIVISION/.test(l));
  $("cobol").scrollTop = start * 20;

  const legend = $("legend");
  if (planted.missed.length) {
    legend.replaceChildren(el("b", { textContent: "Marked lines" }),
      ` are where a planted mistake went unnoticed. These inputs couldn’t tell the original from:`);
    const list = el("ul", { className: "unnoticed" },
      ...planted.missed.map((m) => el("li", { textContent: `${String(m.line).padStart(4)}  ${m.after}` })));
    legend.nextElementSibling?.remove();
    legend.after(list);
  } else {
    legend.textContent = "Every planted mistake was caught.";
    legend.nextElementSibling?.remove();
  }
  showRound(ex, ex.rounds.length - 1);
}

fetch("data.json").then((r) => r.json()).then((examples) => {
  $("tabs").append(...examples.map((ex) => {
    const b = el("button", { type: "button", textContent: ex.title, onclick: () => pick(ex) });
    b.setAttribute("role", "tab");
    b.setAttribute("aria-controls", "panel");
    b.dataset.name = ex.name;
    return b;
  }));
  const pick = (ex) => { history.replaceState(null, "", "#" + ex.name); show(ex); };
  $("tabs").onkeydown = (e) => {
    const step = { ArrowRight: 1, ArrowLeft: -1 }[e.key];
    if (!step) return;
    const all = [...$("tabs").children];
    const next = all[(all.indexOf(document.activeElement) + step + all.length) % all.length];
    next.focus();
    next.click();
  };
  show(examples.find((ex) => "#" + ex.name === location.hash) || examples[0]);
  $("tools").textContent = `Measured with ${examples[0].tools.cobc} and ${examples[0].tools.rustc.replace(/ \(.*/, "")}.`;
});
