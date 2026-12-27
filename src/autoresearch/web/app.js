import { drawCharacter, drawLetter } from "./characters.js";
import { element, entry, prose, withoutCd } from "./render.js";

const $ = id => document.getElementById(id);
const calm = matchMedia("(prefers-reduced-motion: reduce)");

async function api(path, body, method = body ? "POST" : "GET") {
  const response = await fetch("api/" + path, {
    method, headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) });
  if (!response.ok) throw new Error((await response.json()).detail);
  return response.json();
}

const lab = await api("lab");
const team = Object.keys(lab.agents).filter(name => name !== "master");
const figures = {}, wires = {}, spots = {};
let run = null, events = [], state = { status: {}, usage: {}, papers: {}, waiting: null };
let view = { kind: "talk" }; // talk | team | agent (name) | paper (path)
let opened = [], closed = {}; // agent tabs, and the version of each paper whose tab was closed

// --- the team ---

for (const [name, agent] of Object.entries(lab.agents)) {
  const figure = figures[name] = element("button", `agent ${name} idle`);
  figure.append(element("span", "lamp"), element("span", "bubble"));
  figure.insertAdjacentHTML("beforeend", drawCharacter(agent));
  figure.append(element("b", "", name));
  figure.title = agent.role;
  figure.onclick = () => show(view.name === name ? { kind: "talk" } : { kind: "agent", name });
  $("stage").append(figure);
  if (name !== "master") $("wires").append(wires[name] = document.createElementNS("http://www.w3.org/2000/svg", "line"));
}

/** The master stands in the middle of its team. */
function layout() {
  const { clientWidth: width, clientHeight: height } = $("stage");
  spots.human = [width, height / 2];
  spots.master = [width / 2, height / 2];
  team.forEach((name, i) => {
    const angle = Math.PI * (2 * i + 1) / team.length - Math.PI / 2;
    spots[name] = [width / 2 + (width / 2 - 72) * Math.cos(angle), height / 2 + 12 + (height / 2 - 92) * Math.sin(angle)];
  });
  for (const [name, figure] of Object.entries(figures)) [figure.style.left, figure.style.top] = spots[name].map(v => v + "px");
  for (const [name, wire] of Object.entries(wires)) {
    const [[x1, y1], [x2, y2]] = [spots.master, spots[name]];
    for (const [key, value] of Object.entries({ x1, y1, x2, y2 })) wire.setAttribute(key, value);
  }
}
new ResizeObserver(layout).observe($("stage"));

function flyLetter({ sender, to }, delay) {
  const [from, target] = [spots[sender], spots[to]];
  if (!from || !target || calm.matches) return;
  const letter = element("span", "letter");
  letter.innerHTML = drawLetter(lab.agents[sender]?.color ?? "#d9483b");
  $("stage").append(letter);
  const at = ([x, y], lift, scale) => ({ transform: `tranletter(${x}px, ${y - lift}px) scale(${scale})` });
  const middle = [(from[0] + target[0]) / 2, (from[1] + target[1]) / 2];
  letter.animate([at(from, 10, 0), at(from, 40, 1), at(middle, 60, 1.3), at(target, 40, 1), at(target, 10, 0)],
    { duration: 1700, delay, easing: "steps(28)", fill: "both" }).onfinish = () => letter.remove();
}

/** The last thing an agent did in its current turn, in a few words. */
function activity(name) {
  const mine = events.slice(events.findLastIndex(e => e.type === "start" && e.agent === name));
  const event = mine.findLast(e => e.type === "tool" && e.agent === name);
  if (!event) return "Thinking";
  const { tool, text } = event, file = text.split("/").pop();
  return { Read: `Reading ${file}`, Write: `Writing ${file}`, Edit: `Editing ${file}`, Glob: "Looking around", Grep: "Searching files",
    Bash: `Running ${withoutCd(text).match(/^[\w-]+(?=\s|$)/)?.[0] ?? "a command"}`, WebSearch: `Searching “${text}”`,
    WebFetch: "Reading a web page", Check: "Being checked" }[tool] ?? tool;
}

function drawTeam() {
  for (const [name, figure] of Object.entries(figures)) {
    const asking = name === "master" && state.waiting === "question" && state.status.master !== "running";
    const mood = asking ? "asking" : state.status[name] ?? "idle";
    figure.className = `agent ${name} ${mood} ${view.name === name ? "selected" : ""}`;
    figure.querySelector(".bubble").textContent =
      { asking: "I need your answer", running: mood === "running" ? activity(name) : "", queued: "Got a letter", idle: "" }[mood];
    figure.setAttribute("aria-label", `${name}, ${lab.agents[name].role}, ${mood}`);
    wires[name]?.setAttribute("class", mood);
  }
  const steps = events.findLast(e => e.type === "plan")?.steps ?? [];
  $("plan").replaceChildren(...steps.map(({ step, state }) => element("li", state, step)));
}

// --- the counters ---

const compact = new Intl.NumberFormat("en", { notation: "compact", maximumSignificantDigits: 3 });
const shown = { calls: 0, tokens: 0, cost: 0 };
const money = v => `$${v.toFixed(v < 1 ? 3 : 2)}`;
const summary = u => ({ calls: u.calls, tokens: u.input + u.output, cost: u.cost });

function drawCounters() {
  const all = Object.values(state.usage), sum = key => all.reduce((total, u) => total + u[key], 0);
  const target = { calls: sum("calls"), tokens: sum("input") + sum("output"), cost: sum("cost") };
  const exact = all.every(u => u.exact), format = {
    calls: v => Math.round(v).toLocaleString("en"), tokens: v => compact.format(Math.round(v)), cost: v => (exact ? "" : "≥ ") + money(v) };
  $("calls").parentElement.title = "Calls to the model";
  $("tokens").parentElement.title = `${sum("input").toLocaleString("en")} read (${sum("cached").toLocaleString("en")} from cache), ${sum("output").toLocaleString("en")} written`;
  $("cost").parentElement.title = "At API prices, as reported by Claude Code after each turn." + (exact ? "" : " Interrupted turns and Codex are not included.");
  const from = { ...shown }, start = performance.now();
  (function step(now) { // count up to the new value
    const t = calm.matches ? 1 : Math.min(1, Math.max(0, now - start) / 700);
    for (const key of Object.keys(shown)) $(key).textContent = format[key](shown[key] = from[key] + (target[key] - from[key]) * t);
    if (t < 1) requestAnimationFrame(step);
  })(start);
}

// --- the conversation ---

const speaker = event => event.sender ?? event.agent;
const visible = event => ({
  talk: event.type === "message" && [event.sender, event.to].includes("human"),
  team: event.type === "message" || event.type === "check" || event.type === "stop",
  agent: [event.agent, event.sender, event.to].includes(view.name),
})[view.kind];

function drawEntry(event, previous, fresh) {
  const body = entry(event);
  if (!body) return null;
  const name = speaker(event), row = element("article", "entry");
  if (fresh) row.classList.add("fresh");
  if (event.needs_answer) body.classList.add("question");
  if (previous && speaker(previous) === name && event.type !== "message" && previous.type !== "message") row.classList.add("same");
  else {
    const portrait = element("span", name === "human" ? "you" : "portrait", name === "human" ? "You" : "");
    if (lab.agents[name]) portrait.innerHTML = drawCharacter(lab.agents[name]);
    const who = element("div", "who");
    if (lab.agents[name]) who.style.setProperty("--who", `color-mix(in srgb, ${lab.agents[name].color} 55%, white)`);
    who.append(element("b", "", name === "human" ? "you" : name),
      `${event.to && event.to !== "human" ? `to ${event.to}, ` : ""}${event.time.slice(11, 16)}`);
    row.append(portrait, who);
  }
  row.append(body);
  return row;
}

let last = null; // the last event in the feed
function append(list, fresh) {
  const feed = $("feed"), atBottom = feed.scrollHeight - feed.scrollTop - feed.clientHeight < 80;
  for (const event of list.filter(visible)) {
    const row = drawEntry(event, last, fresh);
    if (row) { feed.append(row); last = event; }
  }
  if (atBottom || !fresh) feed.scrollTop = feed.scrollHeight;
}

function show(next) {
  view = next;
  if (view.kind === "agent" && !opened.includes(view.name)) opened.push(view.name);
  last = null;
  $("feed").replaceChildren();
  $("feed").hidden = view.kind === "paper";
  $("paper").hidden = view.kind !== "paper";
  if (view.kind === "paper") $("paper").src = `api/runs/${run}/papers/${view.path}?${state.papers[view.path]}`;
  else append(events, false);
  draw();
}

function close({ kind, name, path }) {
  if (kind === "agent") opened = opened.filter(other => other !== name);
  else closed[path] = state.papers[path]; // it comes back when the paper is compiled again
  if (view.kind === kind && view.name === name && view.path === path) show({ kind: "talk" });
  else drawTabs();
}

function drawTabs() {
  const tabs = [["You and the master", { kind: "talk" }], ["Whole team", { kind: "team" }]];
  for (const name of opened) tabs.push([name, { kind: "agent", name }]);
  for (const [path, version] of Object.entries(state.papers)) if (closed[path] !== version) tabs.push([path.split("/").pop(), { kind: "paper", path }]);
  const key = JSON.stringify([tabs, view]);
  if ($("tabs").dataset.key === key) return;
  $("tabs").dataset.key = key;
  $("tabs").replaceChildren(...tabs.map(([label, target]) => {
    const tab = element("span", JSON.stringify(target) === JSON.stringify(view) ? "active" : ""), open = element("button", "", label);
    open.onclick = () => show(target);
    tab.append(open);
    if (target.kind === "agent" || target.kind === "paper") {
      const cross = element("button", "close", "×");
      cross.ariaLabel = cross.title = `Close ${label}`;
      cross.onclick = () => close(target);
      tab.append(cross);
    }
    return tab;
  }));
}

function drawProfile() {
  const agent = lab.agents[view.name];
  if (!agent) return $("profile").replaceChildren();
  const used = summary(state.usage[view.name] ?? { calls: 0, input: 0, output: 0, cost: 0 });
  const model = agent.model[agent.backend ?? events[0]?.backend ?? lab.backend] ?? "default model";
  const about = element("div"), portrait = element("span", "portrait");
  about.append(element("b", "", view.name), element("p", "", `${agent.role}, ${model}${agent.tools.length ? `, uses ${agent.tools.join(" and ")}` : ""}`),
    element("p", "", `${used.calls} ${used.calls === 1 ? "call" : "calls"}, ${compact.format(used.tokens)} tokens, ${used.calls && !used.cost ? "cost not reported yet" : money(used.cost)}`));
  portrait.innerHTML = drawCharacter(agent);
  $("profile").replaceChildren(portrait, about);
}

function drawNotice() {
  const reason = events.at(-1)?.reason, busy = Object.values(state.status).filter(s => s === "running").length;
  $("composer").className = state.waiting === "question" ? "question" : "";
  $("notice").textContent = state.waiting === "question" ? "The master needs your answer"
    : state.waiting === "idle" ? (reason === "waiting for the human" ? "Everyone is resting. What next?" : `The run stopped: ${reason}`)
    : run ? `${busy} working. A message interrupts the master.` : "Start a run to wake the team.";
  document.title = (state.waiting === "question" ? "❗ " : "") + "auto-research";
  $("pause").disabled = !run || state.waiting === "idle";
}

function draw() {
  drawTeam();
  drawTabs();
  drawProfile();
  drawNotice();
}

// --- following a run ---

async function refresh() {
  if (run) {
    const current = run, first = events.length === 0;
    const news = await api(`runs/${current}?after=${events.length}`);
    if (current !== run) return;
    events.push(...news.events);
    state = news;
    if (first) $("title").replaceChildren(prose(events[0].hypothesis ?? "Untitled run"));
    if (view.kind !== "paper") append(news.events, !first);
    if (!first) news.events.filter(e => e.type === "message").forEach((e, i) => flyLetter(e, i * 250));
    if (first || news.events.length) drawCounters();
  }
  draw();
}

function select(id) {
  [run, events, state] = [id, [], { status: {}, usage: {}, papers: {}, waiting: null }];
  [opened, closed] = [[], {}];
  if (!run) { $("title").textContent = "auto-research"; drawCounters(); }
  show({ kind: "talk" });
}

// --- the list of runs ---

const day = new Intl.DateTimeFormat("en", { dateStyle: "medium", timeStyle: "short" });

function drawRun({ id, created, hypothesis, waiting, cost, exact }) {
  const row = element("li", id === run ? "active" : ""), open = element("button", "open"), remove = element("button", "remove", "Delete");
  const mood = { question: "needs your answer", idle: "resting" }[waiting] ?? "working";
  const about = element("p", "", `${day.format(new Date(created))}, ${exact ? "" : "≥ "}${money(cost)}, `);
  about.append(element("span", waiting ?? "working", mood));
  open.append(prose(hypothesis ?? "Untitled run"), about);
  open.onclick = () => { select(id); $("library").close(); };
  remove.onclick = () => {
    const ask = element("div", "ask"), sure = element("button", "sure", "Delete"), keep = element("button", "", "Keep");
    const words = element("p", "", "Delete this run with its proofs and papers? This cannot be undone.");
    keep.onclick = () => { ask.remove(); row.append(remove); remove.focus(); };
    sure.onclick = async () => {
      sure.disabled = true;
      try { await api(`runs/${id}`, undefined, "DELETE"); } catch (error) { words.textContent = error.message; return sure.remove(); }
      const left = await drawRuns();
      if (id === run) select(left[0]?.id ?? null);
    };
    ask.append(words, sure, keep);
    remove.replaceWith(ask);
    keep.focus();
  };
  row.append(open, remove);
  return row;
}

async function drawRuns() {
  const runs = await api("runs");
  $("runs").replaceChildren(...runs.map(drawRun));
  if (!runs.length) $("runs").append(element("li", "none", "No runs yet."));
  search();
  return runs;
}
function search() {
  const words = $("search").value.toLowerCase();
  for (const row of $("runs").children) row.hidden = !row.textContent.toLowerCase().includes(words);
}
$("search").oninput = search;
$("browse").onclick = async () => { $("search").value = ""; await drawRuns(); $("library").showModal(); $("runs").querySelector(".active")?.scrollIntoView({ block: "nearest" }); };
$("leave").onclick = () => $("library").close();
$("library").onclick = e => { if (e.target === $("library")) $("library").close(); }; // a click beside it

async function sendMessage(event) {
  event?.preventDefault();
  const text = $("text").value.trim();
  if (!run || !text) return;
  await api(`runs/${run}/messages`, { text });
  $("text").value = "";
  if (view.kind !== "talk") show({ kind: "talk" });
}
$("composer").onsubmit = sendMessage;
$("text").onkeydown = e => { if (e.key === "Enter" && !e.shiftKey && !e.isComposing) sendMessage(e); };
$("pause").onclick = () => api(`runs/${run}/pause`, {});
$("new").onclick = () => { $("dialog").returnValue = ""; $("dialog").showModal(); };
$("dialog").onclose = async () => {
  const hypothesis = $("hypothesis").value.trim();
  if ($("dialog").returnValue !== "start" || !hypothesis) return;
  select((await api("runs", { hypothesis, backend: $("backend").value })).id);
  $("hypothesis").value = "";
};

$("backend").value = lab.backend;
layout();
select((await api("runs"))[0]?.id ?? null);
while (true) {
  try { await refresh(); } catch (error) { $("notice").textContent = `No connection to the lab: ${error.message}`; }
  await new Promise(resolve => setTimeout(resolve, 1000));
}
