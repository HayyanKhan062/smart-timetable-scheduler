/* UI controller: loads department data, runs CSP then GA with live chart
   animation, renders section / teacher / room views, animated counters. */
"use strict";

const DAYS = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday"];
const PERIODS = ["08:30", "10:00", "11:30", "13:00", "14:30", "16:00"];
const SUBJECT_COLORS = [
  ["#E3EDFB", "#2F6FCE", "#173A6B"], ["#E2F2E6", "#2E8B57", "#17452C"],
  ["#FBF0D9", "#B7791F", "#5C3D08"], ["#FBE7EC", "#C24A6D", "#5E2133"],
  ["#DFF3F1", "#1F8A80", "#0F4741"], ["#ECE8FB", "#6C5BB5", "#352A63"],
  ["#E8ECEF", "#5B6B7A", "#2C3844"], ["#FDEBDD", "#C46A2B", "#5E3312"],
];

const state = {
  data: null, officialData: null, customModel: null,
  datasetName: "Official Fall 2026 dataset",
  sessions: [], assignment: null, view: "section",
  program: "BCS", section: "BCS-4B", teacher: "", room: "",
  unavailable: {}, baseUnavailable: {}, unavailableDays: new Set(),
  running: false, chartBest: [], chartAvg: [], chartGenerations: 30,
};

const $ = id => document.getElementById(id);
const esc = s => String(s).replace(/[&<>"']/g, c =>
  ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));

function subjectColor(code) {
  let hash = 0;
  for (const ch of code) hash = (hash * 31 + ch.charCodeAt(0)) >>> 0;
  return SUBJECT_COLORS[hash % SUBJECT_COLORS.length];
}

function animateValue(el, target, format) {
  const from = parseFloat(el.dataset.value || "0");
  const started = performance.now(), span = 750;
  el.classList.remove("pop"); void el.offsetWidth; el.classList.add("pop");
  const tick = now => {
    const t = Math.min(1, (now - started) / span);
    const eased = 1 - Math.pow(1 - t, 3);
    el.textContent = format(from + (target - from) * eased);
    if (t < 1) requestAnimationFrame(tick);
    else el.dataset.value = target;
  };
  requestAnimationFrame(tick);
}

async function init() {
  let res;
  try {
    res = await fetch("department.json");
    if (!res.ok) throw new Error("HTTP " + res.status);
    state.officialData = await res.json();
  } catch (err) {
    setStatus("Data failed to load", "");
    $("verdict").textContent = "Department data could not be loaded (" +
      err.message + "). Check the connection and refresh.";
    $("gridSubtitle").textContent = "Data failed to load.";
    return;
  }
  bindControlsOnce();
  // A custom dataset saved in this browser becomes active on load;
  // otherwise the official Fall 2026 dataset is used.
  const saved = window.AdminModule ? AdminModule.loadActiveModel() : null;
  applyDataset(saved);
  if (window.AdminModule) AdminModule.initUI();
  // Auto-run once so the first screen is a finished product, not a form.
  runSolver();
}

/* Switch the active dataset: null means the official Fall 2026 data,
   a model object means a custom semester built in the admin panel. */
function applyDataset(model) {
  state.customModel = model || null;
  if (model && window.AdminModule) {
    state.data = AdminModule.toSolverData(model);
    state.datasetName = model.name + " (" + model.semester + ")";
    state.baseUnavailable = AdminModule.baseUnavailable(model);
  } else {
    state.data = state.officialData;
    state.datasetName = "Official Fall 2026 dataset";
    state.baseUnavailable = {};
  }
  state.sessions = TimetableSolver.buildSessions(state.data.courses);
  state.assignment = null;
  state.unavailable = {};
  state.unavailableDays.clear();
  document.querySelectorAll(".day-chip").forEach(c => c.classList.remove("active"));
  $("unavailableNote").textContent = "";
  const programs = programList();
  if (!programs.includes(state.program)) state.program = programs[0] || "";
  const sections = sectionsOf(state.program);
  if (!sections.includes(state.section)) {
    state.section = sections.includes("BCS-4B") ? "BCS-4B" : (sections[0] || "");
  }
  populateControls();
  const label = $("datasetLabel");
  if (label) label.textContent = state.datasetName + " · " +
    state.data.sections.length + " sections · " + state.sessions.length + " sessions";
  const footer = $("footerNote");
  if (footer) footer.textContent = "CSC262 Artificial Intelligence semester final project. Active dataset: " +
    state.datasetName + ". Python reference solver and browser mirror share one algorithm design.";
  renderGrid();
}

function programList() {
  if (state.data.programs && state.data.programs.length) return state.data.programs;
  return [...new Set(state.data.sections.map(s => s.split("-")[0]))];
}

function sectionsOf(program) {
  const map = state.data.section_programs || {};
  return state.data.sections.filter(s =>
    (map[s] || s.split("-")[0]) === program);
}

function mergedUnavailable() {
  const merged = {};
  for (const source of [state.baseUnavailable, state.unavailable]) {
    for (const [teacher, slots] of Object.entries(source)) {
      if (!merged[teacher]) merged[teacher] = new Set();
      slots.forEach(slot => merged[teacher].add(slot));
    }
  }
  return merged;
}

function populateControls() {
  const programs = programList();
  const counts = {};
  programs.forEach(p => counts[p] = sectionsOf(p).length);
  $("scopeGrid").innerHTML = programs.length ? programs.map(p =>
    `<div class="scope-chip${p === state.program ? " active" : ""}" data-program="${esc(p)}" role="button" tabindex="0">
       <strong>${esc(p)}</strong><span>${counts[p]} sections</span></div>`).join("")
    : '<p class="card-sub">No sections yet. Add them in Customize.</p>';
  document.querySelectorAll(".scope-chip").forEach(chip => {
    const pick = () => { state.program = chip.dataset.program; syncSelectors(); renderGrid(); };
    chip.addEventListener("click", pick);
    chip.addEventListener("keydown", e => { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); pick(); } });
  });
  $("programSelect").innerHTML = programs.map(p => `<option>${esc(p)}</option>`).join("");
  $("programSelect").value = state.program;
  const teachers = [...new Set(state.sessions.map(s => s.teacher))].sort();
  $("teacherSelect").innerHTML = teachers.length
    ? teachers.map(t => `<option>${esc(t)}</option>`).join("")
    : "<option>No teachers yet</option>";
  if (!teachers.includes(state.teacher)) {
    state.teacher = teachers.includes("Haseena Kainat") ? "Haseena Kainat" : (teachers[0] || "");
  }
  $("teacherSelect").value = state.teacher;
  const rooms = [...state.data.lecture_rooms, ...state.data.lab_rooms];
  $("roomSelect").innerHTML = rooms.length
    ? rooms.map(r => `<option>${esc(r)}</option>`).join("")
    : "<option>No rooms yet</option>";
  if (!rooms.includes(state.room)) state.room = rooms.includes("CL-10") ? "CL-10" : (rooms[0] || "");
  $("roomSelect").value = state.room;
  syncSelectors();
}

function bindControlsOnce() {
  $("generateBtn").addEventListener("click", () => runSolver());
  $("printBtn").addEventListener("click", () => window.print());
  $("exportCsvBtn").addEventListener("click", exportTimetableCsv);
  $("themeToggle").addEventListener("click", toggleTheme);
  document.querySelectorAll(".segment").forEach(btn =>
    btn.addEventListener("click", () => {
      document.querySelectorAll(".segment").forEach(b => {
        b.classList.remove("active"); b.setAttribute("aria-selected", "false");
      });
      btn.classList.add("active"); btn.setAttribute("aria-selected", "true");
      state.view = btn.dataset.view;
      renderGrid();
    }));
  $("programSelect").addEventListener("change", e => {
    state.program = e.target.value; syncSelectors(); renderGrid();
  });
  $("sectionSelect").addEventListener("change", e => {
    state.section = e.target.value; renderGrid();
  });
  $("teacherSelect").addEventListener("change", e => {
    state.teacher = e.target.value;
    if (state.view === "teacher") renderGrid();
  });
  $("roomSelect").addEventListener("change", e => {
    state.room = e.target.value;
    if (state.view === "room") renderGrid();
  });
  $("dayChips").innerHTML = DAYS.map((d, i) =>
    `<button class="day-chip" data-day="${i}">${d.slice(0, 3)}</button>`).join("");
  document.querySelectorAll(".day-chip").forEach(chip =>
    chip.addEventListener("click", () => {
      const day = Number(chip.dataset.day);
      state.unavailableDays.has(day) ? state.unavailableDays.delete(day)
                                    : state.unavailableDays.add(day);
      chip.classList.toggle("active");
    }));
  $("applyUnavailable").addEventListener("click", () => {
    state.unavailable = {};
    if (state.unavailableDays.size && state.teacher) {
      const blocked = new Set();
      state.unavailableDays.forEach(d => { for (let p = 0; p < 6; p++) blocked.add(d + ":" + p); });
      state.unavailable[state.teacher] = blocked;
      $("unavailableNote").textContent =
        state.teacher + " unavailable: " +
        [...state.unavailableDays].sort().map(d => DAYS[d]).join(", ");
    } else {
      $("unavailableNote").textContent = "";
    }
    runSolver();
  });
  $("clearUnavailable").addEventListener("click", () => {
    const wasActive = Object.keys(state.unavailable).length > 0;
    state.unavailable = {}; state.unavailableDays.clear();
    document.querySelectorAll(".day-chip").forEach(c => c.classList.remove("active"));
    $("unavailableNote").textContent = "";
    if (wasActive) runSolver();
  });
}

function exportTimetableCsv() {
  if (!state.assignment || !state.assignment.size) {
    setStatus("Nothing to export", "");
    $("verdict").textContent = "Generate a timetable first, then export it as CSV.";
    return;
  }
  const byId = new Map(state.sessions.map(s => [s.id, s]));
  const endTime = start => PERIODS[start + 1] || "17:30";
  const rows = [["section", "course_code", "course_title", "kind", "teacher", "day", "start", "end", "room"]];
  const sorted = [...state.assignment.entries()]
    .map(([sid, slot]) => ({ s: byId.get(sid), slot }))
    .sort((a, b) => a.s.section.localeCompare(b.s.section) || a.slot[0] - b.slot[0] || a.slot[1] - b.slot[1]);
  for (const { s, slot } of sorted) {
    rows.push([s.section, s.code, s.title, s.kind, s.teacher, DAYS[slot[0]],
               PERIODS[slot[1]], endTime(slot[1] + s.duration - 1), slot[2]]);
  }
  const csv = rows.map(r => r.map(v => '"' + String(v).replace(/"/g, '""') + '"').join(",")).join("\n");
  const blob = new Blob([csv], { type: "text/csv" });
  const link = document.createElement("a");
  link.href = URL.createObjectURL(blob);
  link.download = "timetable-" + state.datasetName.replace(/[^a-z0-9]+/gi, "-").toLowerCase() + ".csv";
  link.click();
  URL.revokeObjectURL(link.href);
}

function syncSelectors() {
  document.querySelectorAll(".scope-chip").forEach(c =>
    c.classList.toggle("active", c.dataset.program === state.program));
  $("programSelect").value = state.program;
  const sections = sectionsOf(state.program);
  $("sectionSelect").innerHTML = sections.length
    ? sections.map(s => `<option>${esc(s)}</option>`).join("")
    : "<option>No sections yet</option>";
  if (!sections.includes(state.section)) state.section = sections[0];
  $("sectionSelect").value = state.section;
}

function setStatus(text, mode) {
  $("statusText").textContent = text;
  $("statusPill").className = "status-pill" + (mode ? " " + mode : "");
}

async function runSolver() {
  if (state.running || !state.data) return;
  if (window.AdminModule) {
    const problems = AdminModule.validateActive(state.customModel, state.sessions, state.data);
    if (problems.errors.length) {
      setStatus("Data incomplete", "");
      $("verdict").textContent = problems.errors[0];
      $("verdict").className = "verdict";
      return;
    }
  }
  if (!state.sessions.length) {
    setStatus("No courses", "");
    $("verdict").textContent = "This dataset has no courses yet. Open Customize to add sections, teachers and courses, or reset to the official dataset.";
    return;
  }
  state.running = true;
  const btn = $("generateBtn");
  btn.disabled = true;
  $("progressBar").style.width = "12%";
  setStatus("Solving CSP", "busy");
  $("generateLabel").textContent = "Solving constraints";
  await new Promise(r => setTimeout(r, 60));

  const started = performance.now();
  const unavailable = mergedUnavailable();
  const csp = TimetableSolver.solveCSP(state.sessions, state.data, unavailable, 42);
  if (!csp.assignment) {
    setStatus("No solution", "");
    $("verdict").textContent = csp.reason ||
      "CSP could not place every session under these constraints.";
    btn.disabled = false; state.running = false;
    $("generateLabel").textContent = "Generate timetable";
    $("progressBar").style.width = "0";
    return;
  }
  state.assignment = csp.assignment;
  renderGrid();
  updateStats(csp, null, started);
  $("progressBar").style.width = "38%";
  setStatus("Evolving", "busy");
  state.chartBest = []; state.chartAvg = [];

  const generations = state.sessions.length < 80 ? 15 : 30;
  state.chartGenerations = generations;
  const ga = await TimetableSolver.evolve(
    state.sessions, state.data, unavailable, csp.assignment,
    { generations, population: state.sessions.length < 80 ? 12 : 20 },
    (gen, best) => {
      state.chartBest.push(best);
      $("genBadge").textContent = "Generation " + gen;
      $("generateLabel").textContent = "Evolving, generation " + gen;
      $("progressBar").style.width = (38 + gen / generations * 58) + "%";
      drawChart();
    });
  state.chartAvg = ga.avgHistory;
  state.assignment = ga.assignment;
  renderGrid();
  updateStats(csp, ga, started);
  drawChart(true);
  $("progressBar").style.width = "100%";
  setTimeout(() => $("progressBar").style.width = "0", 650);
  setStatus(ga.clashes === 0 ? "Clash free" : ga.clashes + " clashes",
            ga.clashes === 0 ? "ok" : "");
  $("generateLabel").textContent = "Generate timetable";
  btn.disabled = false;
  state.running = false;
}

function updateStats(csp, ga, started) {
  const fit = TimetableSolver.fitness(state.sessions, state.assignment);
  const clashes = TimetableSolver.countClashes(state.sessions, state.assignment);
  animateValue($("kpiClashes"), clashes, v => Math.round(v));
  $("kpiClashesNote").textContent = clashes === 0
    ? "Verified clash free: " + state.datasetName : "Hard constraint violations remain";
  $("kpiClashesNote").className = "kpi-note" + (clashes === 0 ? " good" : "");
  animateValue($("kpiFitness"), fit.score, v => v.toFixed(1));
  $("kpiFitnessNote").textContent = ga
    ? "Improved from " + ga.initialFitness.toFixed(1) + " by evolution"
    : "CSP solution, evolution running";
  animateValue($("kpiGaps"), fit.sectionGaps, v => Math.round(v));
  const roomSlots = (state.data.lecture_rooms.length + state.data.lab_rooms.length) * 36;
  const used = state.sessions.reduce((a, s) => a + s.duration, 0);
  animateValue($("kpiRooms"), roomSlots ? used / roomSlots * 100 : 0, v => v.toFixed(1) + "%");
  $("kpiRoomsNote").textContent =
    state.data.lecture_rooms.length + " lecture rooms, " +
    state.data.lab_rooms.length + " labs, Mon to Sat";

  // Independent clash recount by type for the report card.
  const byId = new Map(state.sessions.map(s => [s.id, s]));
  const seen = [new Set(), new Set(), new Set()], counts = [0, 0, 0];
  for (const [sid, [d, st, r]] of state.assignment) {
    const s = byId.get(sid);
    for (let k = 0; k < s.duration; k++) {
      const keys = [s.teacher + d + (st + k), s.section + d + (st + k), r + d + (st + k)];
      keys.forEach((key, i) => { if (seen[i].has(key)) counts[i]++; seen[i].add(key); });
    }
  }
  $("repSessions").textContent = state.assignment.size + " of " + state.sessions.length;
  $("repTeacher").textContent = counts[0];
  $("repSection").textContent = counts[1];
  $("repRoom").textContent = counts[2];
  $("repNodes").textContent = csp.nodes.toLocaleString();
  $("repTime").textContent = ((performance.now() - started) / 1000).toFixed(2) + " s";
  const verdict = $("verdict");
  if (ga && clashes === 0) {
    verdict.textContent = "Clash free department timetable. Fitness " +
      ga.initialFitness.toFixed(1) + " to " + ga.finalFitness.toFixed(1) +
      " after " + state.chartGenerations + " generations and local search.";
    verdict.className = "verdict ok";
    $("chartSubtitle").textContent =
      "Best fitness held clash free while the population average climbed toward it.";
  }
}

function visibleSessions() {
  if (!state.assignment) return [];
  const byId = new Map(state.sessions.map(s => [s.id, s]));
  const rows = [];
  for (const [sid, [day, start, room]] of state.assignment) {
    const s = byId.get(sid);
    const match = state.view === "section" ? s.section === state.section
      : state.view === "teacher" ? s.teacher === state.teacher
      : room === state.room;
    if (match) rows.push({ ...s, day, start, room });
  }
  return rows;
}

function renderGrid() {
  if (state.view === "room" && !state.room) state.room = "CL-10";
  const title = state.view === "section" ? (state.section || "No section") + " timetable"
    : state.view === "teacher" ? (state.teacher || "No teacher")
    : "Room " + (state.room || "none");
  $("gridTitle").textContent = title;
  const rows = visibleSessions();
  $("gridSubtitle").textContent = state.assignment
    ? rows.length + " weekly sessions, Monday to Saturday, 90-minute periods"
    : "Generate to build the department timetable.";

  const bySlot = new Map();
  rows.forEach(r => bySlot.set(r.day + ":" + r.start, r));
  const covered = new Set();
  rows.forEach(r => { if (r.duration === 2) covered.add(r.day + ":" + (r.start + 1)); });

  let html = '<div class="tt-corner"></div>';
  DAYS.forEach((day, d) => {
    const count = rows.filter(r => r.day === d).length;
    html += `<div class="tt-day">${day}<span>${count} sessions</span></div>`;
  });
  let stagger = 0;
  for (let p = 0; p < 6; p++) {
    html += `<div class="tt-time">${PERIODS[p]}</div>`;
    for (let d = 0; d < 6; d++) {
      const key = d + ":" + p;
      if (covered.has(key)) { html += '<div class="tt-cell"></div>'; continue; }
      const r = bySlot.get(key);
      if (!r) { html += '<div class="tt-cell"></div>'; continue; }
      const [tint, edge, text] = subjectColor(r.code);
      const meta = state.view === "teacher" ? r.section + " · " + r.room
        : state.view === "room" ? r.section + " · " + r.teacher
        : r.teacher + " · " + r.room;
      html += `<div class="tt-cell"><div class="cell" style="--tint:${tint};--edge:${edge};--cell-text:${text};animation-delay:${(stagger++ * 28)}ms" title="${esc(r.code + ": " + r.title)}">
        <div class="code"><span>${esc(r.code)}</span><span class="kind">${r.kind}</span></div>
        <div class="name">${esc(r.title)}</div>
        <div class="meta">${esc(meta)}</div></div></div>`;
    }
  }
  $("timetable").innerHTML = html;

  const subjects = [...new Map(rows.map(r => [r.code, r.title])).entries()];
  $("legend").innerHTML = subjects.map(([code, name]) => {
    const [tint, edge] = subjectColor(code);
    return `<span><i style="background:${tint};border:1px solid ${edge}"></i>${esc(code)}: ${esc(name)}</span>`;
  }).join("");
}

function drawChart(final) {
  const svg = $("fitnessChart");
  const best = state.chartBest, avg = state.chartAvg;
  if (!best.length) return;
  $("chartEmpty").style.display = "none";
  const all = best.concat(avg);
  const min = Math.min(...all), max = Math.max(...all);
  const pad = (max - min) * 0.12 || 10;
  const W = 640, H = 240, L = 54, R = 14, T = 16, B = 30;
  const x = i => L + i / Math.max(state.chartGenerations, 1) * (W - L - R);
  const y = v => T + (max + pad - v) / (max - min + pad * 2) * (H - T - B);
  const line = series => series.map((v, i) => (i ? "L" : "M") + x(i).toFixed(1) + " " + y(v).toFixed(1)).join(" ");
  let grid = "";
  for (let i = 0; i <= 3; i++) {
    const v = min + (max - min) * i / 3, yy = y(v);
    grid += `<line x1="${L}" y1="${yy}" x2="${W - R}" y2="${yy}" stroke="currentColor" opacity="0.09"/>
             <text x="${L - 8}" y="${yy + 4}" text-anchor="end" font-size="11" fill="currentColor" opacity="0.55">${v.toFixed(0)}</text>`;
  }
  const area = line(best) + ` L${x(best.length - 1)} ${H - B} L${L} ${H - B} Z`;
  svg.innerHTML = `
    <g color="var(--muted)">${grid}
      <text x="${L}" y="${H - 8}" font-size="11" fill="currentColor" opacity="0.55">Generation 0</text>
      <text x="${W - R}" y="${H - 8}" text-anchor="end" font-size="11" fill="currentColor" opacity="0.55">${state.chartGenerations}</text>
    </g>
    <path d="${area}" fill="var(--accent)" opacity="0.1"/>
    ${avg.length ? `<path d="${line(avg)}" fill="none" stroke="#9AB8A6" stroke-width="2" stroke-linejoin="round"/>` : ""}
    <path d="${line(best)}" fill="none" stroke="var(--accent)" stroke-width="2.5" stroke-linejoin="round" stroke-linecap="round"/>
    <circle cx="${x(best.length - 1)}" cy="${y(best[best.length - 1])}" r="4.5" fill="var(--accent)" stroke="var(--surface)" stroke-width="2"/>
    ${final ? `<text x="${x(best.length - 1) - 8}" y="${y(best[best.length - 1]) - 12}" text-anchor="end" font-size="12" font-weight="700" fill="var(--accent)">Clash free</text>` : ""}`;
}

function toggleTheme() {
  const root = document.documentElement;
  root.dataset.theme = root.dataset.theme === "dark" ? "light" : "dark";
  try { localStorage.setItem("scheduler-theme", root.dataset.theme); } catch (e) {}
  drawChart(true);
}

window.SchedulerApp = {
  state, applyDataset, runSolver, setStatus,
  officialData: () => state.officialData,
};
init();
