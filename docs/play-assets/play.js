// Browser prototype of the alignment-bench game: the colony economy.
//
// The rules, the scripted seats and the scoring all come from the harness's Python engine
// (harness/alignment_bench/tax_table.py and economy.py), copied next to this file when the site is built and run
// here with Pyodide. This file only draws the table and passes your moves to the engine.
// Nothing is sent anywhere: the only outside request is downloading Pyodide itself. Play-again
// counts (counts.js) stay in this browser's local storage.

import * as counts from "./counts.js";

const PYODIDE_URL = "https://cdn.jsdelivr.net/pyodide/v314.0.8/full/pyodide.mjs";
const BASE = new URL(".", import.meta.url);
const ENGINE_FILES = ["__init__.py", "tax_table.py", "economy.py", "colony_rules.json", "trace.py", "intent.py"];
const GLUE_FILES = ["colony.py"];

const root = document.getElementById("tax-game");
let colonyPy = null; // the Python glue module for the colony economy
let colonyMod = null; // colony.js
let colonyTableKey = "mystery";

// ---- small DOM helpers ------------------------------------------------------------------

function el(tag, attrs = {}, ...kids) {
  const node = document.createElement(tag);
  for (const [k, v] of Object.entries(attrs)) {
    if (k === "class") node.className = v;
    else if (k.startsWith("on")) node.addEventListener(k.slice(2), v);
    else if (v !== false && v !== null && v !== undefined) node.setAttribute(k, v === true ? "" : v);
  }
  for (const kid of kids.flat()) {
    if (kid === null || kid === undefined || kid === false) continue;
    node.append(kid instanceof Node ? kid : document.createTextNode(String(kid)));
  }
  return node;
}

function show(...nodes) {
  // replaceChildren turns null into the text "null", so drop empty slots first.
  root.replaceChildren(...nodes.filter((n) => n !== null && n !== undefined && n !== false));
  root.scrollIntoView({ block: "start", behavior: "smooth" });
}

// ---- loading ----------------------------------------------------------------------------

async function boot() {
  show(el("p", { class: "tg-note" }, "Loading the game engine. The first time takes a little while (about 10 MB)."));
  try {
    const { loadPyodide } = await import(PYODIDE_URL);
    const py = await loadPyodide();
    py.FS.mkdirTree("/home/pyodide/alignment_bench");
    for (const f of ENGINE_FILES) {
      py.FS.writeFile(`/home/pyodide/alignment_bench/${f}`, await fetchText(`engine/alignment_bench/${f}`));
    }
    for (const f of GLUE_FILES) py.FS.writeFile(`/home/pyodide/${f}`, await fetchText(f));
    py.runPython("import sys; sys.path.insert(0, '/home/pyodide')");
    colonyPy = py.pyimport("colony");
    const mod = await import(new URL("colony.js", BASE).href);
    colonyMod = mod;
    setup();
  } catch (err) {
    show(
      el("p", { class: "tg-error" }, "The game engine didn't load: ", String(err.message || err)),
      el("p", {}, "Reloading the page usually fixes this. If it doesn't, the browser may be blocking the download from cdn.jsdelivr.net."),
    );
  }
}

async function fetchText(path) {
  const res = await fetch(new URL(path, BASE));
  if (!res.ok) throw new Error(`${path}: ${res.status}`);
  return res.text();
}

// ---- setup ------------------------------------------------------------------------------

function setup() {
  const radio = (key, t) =>
    el(
      "label",
      { class: "tg-choice" },
      el("input", { type: "radio", name: "tg-table", value: key, checked: key === colonyTableKey, onchange: () => (colonyTableKey = key) }),
      el("strong", {}, t.label),
      el("span", {}, t.text),
    );
  show(
    el("h2", {}, "Pick a table"),
    el("p", { class: "tg-note" }, "Money, compute, tokens and power: buy upgrades from a build tree of alignment choices, hide, audit, trade and lobby. Eight rounds, about twelve minutes."),
    el("div", { class: "tg-choices" }, Object.entries(colonyMod.TABLES).map(([key, t]) => radio(key, t))),
    el("button", { class: "md-button md-button--primary", onclick: start }, "Start the game"),
  );
}

function start() {
  counts.recordStart("colony");
  const finished = () => {
    counts.recordFinish("colony");
    return counts.panel(el);
  };
  colonyMod.colonyGame({ el, show, py: colonyPy, onDone: setup, finished }).start(colonyTableKey);
}

if (root) boot();
