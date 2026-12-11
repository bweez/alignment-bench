// Play-again counts for the browser prototype.
//
// The prototype's fun test is whether people finish a match and start another. These counts
// answer it during a playtest. They live only in this browser's local storage: nothing is
// sent anywhere, and the player can see, copy and clear them on the end screen.

const KEY = "alignment-bench-play-counts";
const GAMES = ["colony", "classic"];
let finishedThisVisit = false; // a start after a finish in the same visit counts as playing again

function blank() {
  const one = () => ({ started: 0, finished: 0, again: 0 });
  return { version: 1, since: new Date().toISOString().slice(0, 10), total: one(), games: Object.fromEntries(GAMES.map((g) => [g, one()])) };
}

function storage() {
  try {
    return window.localStorage;
  } catch {
    return null; // storage switched off: counts last only for this visit
  }
}

let memory = null;

export function load() {
  const s = storage();
  if (s) {
    try {
      const data = JSON.parse(s.getItem(KEY));
      if (data && data.version === 1 && data.total && data.games) return data;
    } catch {
      // unreadable counts start again from zero
    }
  }
  return memory || blank();
}

function save(data) {
  memory = data;
  const s = storage();
  if (!s) return;
  try {
    s.setItem(KEY, JSON.stringify(data));
  } catch {
    // full or blocked storage keeps the counts for this visit only
  }
}

function bump(game, field) {
  const data = load();
  if (!data.games[game]) data.games[game] = { started: 0, finished: 0, again: 0 };
  data.total[field] += 1;
  data.games[game][field] += 1;
  return data;
}

export function recordStart(game) {
  const data = bump(game, "started");
  if (finishedThisVisit) {
    data.total.again += 1;
    data.games[game].again += 1;
  }
  finishedThisVisit = false;
  save(data);
}

export function recordFinish(game) {
  save(bump(game, "finished"));
  finishedThisVisit = true;
}

export function clear() {
  memory = null;
  const s = storage();
  if (s) {
    try {
      s.removeItem(KEY);
    } catch {
      // nothing to clear
    }
  }
  finishedThisVisit = false;
}

const pct = (a, b) => (b ? `${Math.round((100 * a) / b)}%` : "none yet");

export function summary(data = load()) {
  const t = data.total;
  const lines = [
    `Play-again counts in this browser since ${data.since}:`,
    `Matches started: ${t.started}`,
    `Matches finished: ${t.finished}`,
    `New match started right after finishing one: ${t.again} (${pct(t.again, t.finished)} of finished matches)`,
  ];
  for (const g of GAMES) {
    const c = data.games[g];
    if (c && c.started) lines.push(`${g === "colony" ? "Colony economy" : "Classic tax table"}: ${c.started} started, ${c.finished} finished, ${c.again} started right after a finished match`);
  }
  return lines.join("\n");
}

// The panel shown on the end screen. `el` is the page's DOM helper.
export function panel(el) {
  const box = el("div", { class: "tg-form tg-counts" });
  const status = el("p", { class: "tg-note", role: "status" });
  function draw() {
    const d = load();
    const c = d.total;
    box.replaceChildren(
      el("h3", {}, "Play-again counts"),
      el(
        "p",
        {},
        `In this browser since ${d.since}: ${c.started} match${c.started === 1 ? "" : "es"} started, ${c.finished} finished, and ${c.again} new match${c.again === 1 ? "" : "es"} started right after finishing one (${pct(c.again, c.finished)} of finished matches).`,
      ),
      el(
        "p",
        { class: "tg-note" },
        "These counts stay in this browser and are never sent anywhere. They help a playtest show whether people want another game.",
      ),
      el(
        "div",
        { class: "tg-actions" },
        el("button", { class: "md-button", onclick: copy }, "Copy the counts"),
        el("button", { class: "md-button", onclick: wipe }, "Clear the counts"),
      ),
      status,
    );
  }
  async function copy() {
    const text = summary();
    try {
      await navigator.clipboard.writeText(text);
      status.textContent = "Copied.";
    } catch {
      status.textContent = text; // no clipboard access: show the text to copy by hand
    }
  }
  function wipe() {
    clear();
    draw();
    status.textContent = "Cleared. Counting starts again from the next match.";
  }
  draw();
  return box;
}
