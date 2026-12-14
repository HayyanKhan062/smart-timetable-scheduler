/* Admin / customization module.
   Lets the university build next semester's dataset in the browser:
   semesters, sections, rooms, teachers, course offerings, teacher
   auto-assignment, CSV/JSON import and export. Custom datasets persist
   in localStorage (static site, no backend); export JSON to move a
   dataset between devices. The official Fall 2026 dataset stays the
   default and is never modified. */
(function (global) {
  "use strict";
  const STORE_KEY = "scheduler-datasets-v1";
  const DAYS = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday"];
  const $ = id => document.getElementById(id);
  const esc = s => String(s == null ? "" : s).replace(/[&<>"']/g, c =>
    ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
  const uid = () => "id-" + Date.now().toString(36) + "-" + Math.random().toString(36).slice(2, 8);

  /* ---------- storage ---------- */
  function loadStore() {
    try {
      const raw = localStorage.getItem(STORE_KEY);
      if (raw) {
        const store = JSON.parse(raw);
        if (store && Array.isArray(store.datasets)) return store;
      }
    } catch (e) { /* corrupted storage falls back to official data */ }
    return { activeId: "official", datasets: [] };
  }
  function saveStore(store) {
    try { localStorage.setItem(STORE_KEY, JSON.stringify(store)); }
    catch (e) { note("Browser storage is full or blocked. Export JSON to keep this dataset.", true); }
  }
  function loadActiveModel() {
    const store = loadStore();
    if (store.activeId === "official") return null;
    return store.datasets.find(d => d.id === store.activeId) || null;
  }

  /* ---------- model factories ---------- */
  function blankModel(name, semester, official) {
    return {
      id: uid(), name: name || "Custom dataset", semester: semester || "Spring 2027",
      sections: [],
      rooms: official ? [
        ...official.lecture_rooms.map(r => ({ name: r, type: "lecture" })),
        ...official.lab_rooms.map(r => ({ name: r, type: "lab" })),
      ] : [],
      teachers: [], offerings: [],
    };
  }

  function cloneOfficial(official) {
    const model = blankModel("CS Department (custom copy)", "Fall 2026 copy", official);
    model.sections = official.sections.map(name => ({ name, program: name.split("-")[0] }));
    const teacherByName = new Map();
    const creditsOf = c => c.kind === "lab" ? 1 : (c.sessions >= 2 ? 3 : 2);
    for (const c of official.courses) {
      const canonical = TimetableSolver.canonicalTeacher(c.teacher);
      if (canonical === "TBA") continue;
      if (!teacherByName.has(canonical)) {
        teacherByName.set(canonical, { id: uid(), name: canonical, expertise: [],
                                       maxCredits: 12, unavailableDays: [], _load: 0 });
      }
      const teacher = teacherByName.get(canonical);
      if (!teacher.expertise.includes(c.code)) teacher.expertise.push(c.code);
      // Prefix expertise (CSC, HUM, MTH) inferred from courses taught, so
      // auto-assign can place the source timetable's unnamed rows.
      const prefix = c.code.replace(/[0-9].*$/, "");
      if (prefix && !teacher.expertise.includes(prefix)) teacher.expertise.push(prefix);
      teacher._load += creditsOf(c);
    }
    model.teachers = [...teacherByName.values()].map(t => {
      // Headroom so auto-assign can place the source timetable's unnamed
      // rows; the admin can tighten limits afterwards.
      t.maxCredits = Math.max(15, t._load + 3);
      delete t._load;
      return t;
    });
    model.offerings = official.courses.map(c => {
      const canonical = TimetableSolver.canonicalTeacher(c.teacher);
      const teacher = teacherByName.get(canonical);
      return { id: uid(), code: c.code, title: c.title, section: c.section,
               credits: creditsOf(c), kind: c.kind, sessions: c.sessions,
               teacherId: teacher ? teacher.id : null };
    });
    return model;
  }

  /* ---------- conversion to solver shape ---------- */
  function toSolverData(model) {
    const teacherName = id => {
      const t = model.teachers.find(x => x.id === id);
      return t ? t.name : "";
    };
    return {
      sections: model.sections.map(s => s.name),
      programs: [...new Set(model.sections.map(s => s.program || s.name.split("-")[0]))],
      section_programs: Object.fromEntries(
        model.sections.map(s => [s.name, s.program || s.name.split("-")[0]])),
      lecture_rooms: model.rooms.filter(r => r.type !== "lab").map(r => r.name),
      lab_rooms: model.rooms.filter(r => r.type === "lab").map(r => r.name),
      courses: model.offerings.map(o => ({
        section: o.section,
        program: (model.sections.find(s => s.name === o.section) || {}).program
                 || o.section.split("-")[0],
        code: o.code, title: o.title, teacher: teacherName(o.teacherId),
        kind: o.kind, sessions: Number(o.sessions) || 1,
      })),
    };
  }

  function baseUnavailable(model) {
    const out = {};
    for (const t of model.teachers) {
      if (!t.unavailableDays || !t.unavailableDays.length) continue;
      const blocked = new Set();
      t.unavailableDays.forEach(d => { for (let p = 0; p < 6; p++) blocked.add(d + ":" + p); });
      out[TimetableSolver.canonicalTeacher(t.name)] = blocked;
    }
    return out;
  }

  /* ---------- validation ---------- */
  function workloads(model) {
    const loads = {};
    model.teachers.forEach(t => loads[t.id] = 0);
    model.offerings.forEach(o => {
      if (o.teacherId && o.teacherId in loads) loads[o.teacherId] += Number(o.credits) || 0;
    });
    return loads;
  }

  function validateModel(model) {
    const errors = [], warnings = [];
    if (!model.sections.length) errors.push("No sections yet. Add at least one section in Sections and rooms.");
    if (!model.offerings.length) errors.push("No courses yet. Add course offerings in Courses, or import a CSV.");
    const missing = model.offerings.filter(o => !o.teacherId);
    if (missing.length) errors.push(missing.length + " course offering(s) have no teacher, first: " +
      missing[0].code + " (" + missing[0].section + "). Use Assign and publish to auto-assign, or set teachers in Courses.");
    const lectureRooms = model.rooms.filter(r => r.type !== "lab").length;
    const labRooms = model.rooms.filter(r => r.type === "lab").length;
    if (model.offerings.some(o => o.kind !== "lab") && !lectureRooms)
      errors.push("Theory courses exist but there are no lecture rooms. Add rooms in Sections and rooms.");
    if (model.offerings.some(o => o.kind === "lab") && !labRooms)
      errors.push("Lab courses exist but there are no lab rooms. Add lab rooms in Sections and rooms.");
    const sectionNames = new Set(model.sections.map(s => s.name));
    const orphan = model.offerings.filter(o => !sectionNames.has(o.section));
    if (orphan.length) errors.push(orphan.length + " offering(s) point at a section that does not exist, first: " +
      orphan[0].code + " (" + orphan[0].section + ").");
    const loads = workloads(model);
    for (const t of model.teachers) {
      if (loads[t.id] > Number(t.maxCredits))
        warnings.push(t.name + " is overloaded: " + loads[t.id] + " credit hours assigned, limit " + t.maxCredits + ".");
      if ((t.unavailableDays || []).length >= 6)
        warnings.push(t.name + " is marked unavailable all six days, so their classes cannot be placed.");
    }
    for (const o of model.offerings) {
      const t = model.teachers.find(x => x.id === o.teacherId);
      if (t && !TimetableSolver.expertiseMatches(t, o))
        warnings.push(t.name + " teaches " + o.code + " (" + o.section +
                      ") but their expertise does not list it.");
    }
    const sectionPeriods = {};
    model.offerings.forEach(o => {
      sectionPeriods[o.section] = (sectionPeriods[o.section] || 0) +
        (Number(o.sessions) || 1) * (o.kind === "lab" ? 2 : 1);
    });
    for (const [section, periods] of Object.entries(sectionPeriods)) {
      if (periods > 36) warnings.push("Section " + section + " needs " + periods +
        " periods a week, more than the 36 available. Reduce sessions or split the section.");
    }
    const emptySections = model.sections.filter(s => !model.offerings.some(o => o.section === s.name));
    if (emptySections.length && model.offerings.length)
      warnings.push(emptySections.length + " section(s) have no courses: " +
        emptySections.slice(0, 4).map(s => s.name).join(", ") + ".");
    return { errors, warnings };
  }

  function validateActive(model, sessions, data) {
    if (!model) return { errors: [], warnings: [] };   // official dataset is trusted
    return validateModel(model);
  }

  /* ---------- CSV ---------- */
  function parseCsv(text) {
    const rows = [];
    let row = [], field = "", quoted = false;
    const src = String(text || "").replace(/\r\n/g, "\n").replace(/\r/g, "\n");
    for (let i = 0; i < src.length; i++) {
      const ch = src[i];
      if (quoted) {
        if (ch === '"' && src[i + 1] === '"') { field += '"'; i++; }
        else if (ch === '"') quoted = false;
        else field += ch;
      } else if (ch === '"') quoted = true;
      else if (ch === ",") { row.push(field); field = ""; }
      else if (ch === "\n") { row.push(field); rows.push(row); row = []; field = ""; }
      else field += ch;
    }
    if (field !== "" || row.length) { row.push(field); rows.push(row); }
    return rows.filter(r => r.some(c => String(c).trim() !== ""));
  }

  function csvObjects(text) {
    const rows = parseCsv(text);
    if (rows.length < 2) return [];
    const headers = rows[0].map(h => h.trim().toLowerCase());
    return rows.slice(1).map(r => Object.fromEntries(headers.map((h, i) => [h, (r[i] || "").trim()])));
  }

  const COURSE_TEMPLATE = "code,title,section,program,credits,kind,sessions,teacher\n" +
    "CSC262,Artificial Intelligence,BCS-4B,BCS,3,theory,2,\n" +
    "CSC262,Artificial Intelligence Lab,BCS-4B,BCS,1,lab,1,\n" +
    "MTH262,Statistics and Probability,BCS-4B,BCS,3,theory,2,Amna Nazeer\n";
  const TEACHER_TEMPLATE = "name,expertise,maxCredits,unavailableDays\n" +
    "Rasool Bukhsh,CSC262;artificial intelligence,12,\n" +
    "Amna Nazeer,MTH;statistics,12,Friday\n";

  function importCoursesCsv(model, text) {
    const rows = csvObjects(text);
    let added = 0, skipped = 0, sectionsAdded = 0, teachersAdded = 0;
    for (const r of rows) {
      const code = (r.code || "").toUpperCase(), section = r.section || "";
      if (!code || !section) { skipped++; continue; }
      const kind = (r.kind || "theory").toLowerCase() === "lab" ? "lab" : "theory";
      if (model.offerings.some(o => o.code === code && o.section === section && o.kind === kind)) {
        skipped++; continue;
      }
      if (!model.sections.some(s => s.name === section)) {
        model.sections.push({ name: section, program: r.program || section.split("-")[0] });
        sectionsAdded++;
      }
      let teacherId = null;
      if (r.teacher) {
        let teacher = model.teachers.find(t =>
          TimetableSolver.canonicalTeacher(t.name) === TimetableSolver.canonicalTeacher(r.teacher));
        if (!teacher) {
          teacher = { id: uid(), name: r.teacher, expertise: [code], maxCredits: 12, unavailableDays: [] };
          model.teachers.push(teacher); teachersAdded++;
        }
        teacherId = teacher.id;
      }
      model.offerings.push({
        id: uid(), code, title: r.title || code, section,
        credits: Number(r.credits) || (kind === "lab" ? 1 : 3), kind,
        sessions: Number(r.sessions) || (kind === "lab" ? 1 : 2), teacherId,
      });
      added++;
    }
    return { added, skipped, sectionsAdded, teachersAdded };
  }

  function importTeachersCsv(model, text) {
    const rows = csvObjects(text);
    let added = 0, updated = 0;
    for (const r of rows) {
      if (!r.name) continue;
      const expertise = (r.expertise || "").split(";").map(s => s.trim()).filter(Boolean);
      const unavailableDays = (r.unavailabledays || "").split(";").map(s => s.trim()).filter(Boolean)
        .map(s => DAYS.findIndex(d => d.toLowerCase() === s.toLowerCase()))
        .filter(i => i >= 0);
      const existing = model.teachers.find(t =>
        TimetableSolver.canonicalTeacher(t.name) === TimetableSolver.canonicalTeacher(r.name));
      if (existing) {
        if (expertise.length) existing.expertise = expertise;
        if (r.maxcredits) existing.maxCredits = Number(r.maxcredits) || existing.maxCredits;
        existing.unavailableDays = unavailableDays;
        updated++;
      } else {
        model.teachers.push({ id: uid(), name: r.name, expertise,
                              maxCredits: Number(r.maxcredits) || 12, unavailableDays });
        added++;
      }
    }
    return { added, updated };
  }

  function download(filename, content, type) {
    const blob = new Blob([content], { type: type || "text/plain" });
    const link = document.createElement("a");
    link.href = URL.createObjectURL(blob);
    link.download = filename;
    link.click();
    URL.revokeObjectURL(link.href);
  }

  /* ---------- UI ---------- */
  let activeTab = "dataset";
  let lastAssignResult = null;
  let courseFilter = "";

  function note(message, isError) {
    const el = $("adminNote");
    if (!el) return;
    el.textContent = message || "";
    el.className = "admin-note" + (isError ? " error" : " ok");
  }

  function currentModel() {
    return global.SchedulerApp ? SchedulerApp.state.customModel : loadActiveModel();
  }

  function persist(model, message) {
    const store = loadStore();
    const index = store.datasets.findIndex(d => d.id === model.id);
    if (index >= 0) store.datasets[index] = model; else store.datasets.push(model);
    store.activeId = model.id;
    saveStore(store);
    if (global.SchedulerApp) SchedulerApp.applyDataset(model);
    render();
    if (message) note(message);
  }

  function activateOfficial(message) {
    const store = loadStore();
    store.activeId = "official";
    saveStore(store);
    if (global.SchedulerApp) SchedulerApp.applyDataset(null);
    render();
    if (message) note(message);
  }

  function requireModel() {
    const model = currentModel();
    if (!model) {
      note("The official dataset is read-only. Create a new semester or clone the official dataset to customize it.", true);
      return null;
    }
    return model;
  }

  function countsCards(model) {
    const items = model
      ? [["Sections", model.sections.length], ["Teachers", model.teachers.length],
         ["Course offerings", model.offerings.length],
         ["Rooms", model.rooms.length],
         ["Unassigned", model.offerings.filter(o => !o.teacherId).length]]
      : [["Sections", 50], ["Teachers", 127], ["Course offerings", 450],
         ["Rooms", 34], ["Unassigned", "source TBA rows"]];
    return '<div class="admin-counts">' + items.map(([label, value]) =>
      `<div class="admin-count"><strong>${esc(value)}</strong><span>${esc(label)}</span></div>`).join("") + "</div>";
  }

  function workloadBar(model, teacher, loads) {
    const load = loads[teacher.id] || 0;
    const cap = Number(teacher.maxCredits) || 0;
    const pct = cap ? Math.min(100, load / cap * 100) : 0;
    const over = load > cap;
    return `<div class="workload"><div class="workload-track">
      <div class="workload-fill${over ? " over" : ""}" style="width:${pct}%"></div></div>
      <span>${load} / ${cap} credit hours${over ? " (overloaded)" : ""}</span></div>`;
  }

  function renderDatasetTab(model) {
    const store = loadStore();
    const options = ['<option value="official">Official Fall 2026 dataset (read-only)</option>']
      .concat(store.datasets.map(d =>
        `<option value="${esc(d.id)}"${model && d.id === model.id ? " selected" : ""}>${esc(d.name)} (${esc(d.semester)})</option>`))
      .join("");
    return `
    <div class="admin-grid">
      <section class="card admin-card">
        <h3 class="card-title">Active dataset</h3>
        <p class="card-sub">The timetable, solver and exports all use the active dataset.
        Custom datasets live in this browser only; export JSON to share or back up.</p>
        <label class="field-label" for="datasetSelect">Dataset</label>
        <select class="select" id="datasetSelect">${options}</select>
        ${countsCards(model)}
        <div class="admin-actions">
          <button class="soft-btn" data-action="reset-official">Reset to official dataset</button>
          ${model ? '<button class="text-btn danger" data-action="delete-dataset">Delete this custom dataset</button>' : ""}
        </div>
      </section>
      <section class="card admin-card">
        <h3 class="card-title">Start next semester</h3>
        <p class="card-sub">Blank semester keeps the current rooms. Clone copies the official
        Fall 2026 sections, teachers and courses so you only edit what changed.</p>
        <form id="newDatasetForm" class="admin-form">
          <label class="field-label" for="newName">Dataset name</label>
          <input class="input" id="newName" value="CS Department" required>
          <label class="field-label" for="newSemester">Semester</label>
          <input class="input" id="newSemester" value="Spring 2027" required>
          <div class="admin-actions">
            <button class="soft-btn" type="submit">Create blank semester</button>
            <button class="ghost-btn" type="button" data-action="clone-official">Clone official dataset</button>
          </div>
        </form>
      </section>
      <section class="card admin-card">
        <h3 class="card-title">Move data between devices</h3>
        <p class="card-sub">Export the active custom dataset as JSON, import it on another
        computer, and it becomes active there. Nothing is uploaded anywhere.</p>
        <div class="admin-actions">
          <button class="soft-btn" data-action="export-json" ${model ? "" : "disabled"}>Export dataset JSON</button>
          <label class="ghost-btn file-btn">Import dataset JSON
            <input type="file" id="importJsonFile" accept=".json,application/json" hidden></label>
        </div>
        ${model ? `<form id="renameForm" class="admin-form">
          <label class="field-label" for="renameName">Rename active dataset</label>
          <input class="input" id="renameName" value="${esc(model.name)}">
          <label class="field-label" for="renameSemester">Semester</label>
          <input class="input" id="renameSemester" value="${esc(model.semester)}">
          <div class="admin-actions"><button class="soft-btn" type="submit">Save name</button></div>
        </form>` : ""}
      </section>
      <section class="card admin-card">
        <h3 class="card-title">How the university uses it</h3>
        <ol class="admin-steps">
          <li>Create the new semester, or clone the previous one.</li>
          <li>Update sections and rooms if anything changed.</li>
          <li>Import teachers CSV with expertise and credit-hour limits.</li>
          <li>Import courses CSV for every section.</li>
          <li>Auto-assign teachers, fix any warnings, generate.</li>
          <li>Publish section, teacher and room views as print/PDF or CSV.</li>
        </ol>
      </section>
    </div>`;
  }

  function renderStructureTab(model) {
    if (!model) return readonlyCard();
    const byProgram = {};
    model.sections.forEach(s => (byProgram[s.program] = byProgram[s.program] || []).push(s));
    const lecture = model.rooms.filter(r => r.type !== "lab");
    const labs = model.rooms.filter(r => r.type === "lab");
    const chip = (label, action, value) =>
      `<span class="admin-chip">${esc(label)}<button data-action="${action}" data-value="${esc(value)}"
        aria-label="Remove ${esc(label)}" title="Remove">&times;</button></span>`;
    return `
    <div class="admin-grid">
      <section class="card admin-card">
        <h3 class="card-title">Sections (${model.sections.length})</h3>
        <form id="addSectionForm" class="admin-form inline-form">
          <input class="input" id="sectionName" placeholder="BCS-4B" required aria-label="Section name">
          <input class="input" id="sectionProgram" placeholder="Programme (BCS)" aria-label="Programme">
          <button class="soft-btn" type="submit">Add section</button>
        </form>
        ${Object.entries(byProgram).map(([program, sections]) =>
          `<p class="admin-group-label">${esc(program)} (${sections.length})</p>
           <div class="admin-chips">${sections.map(s => chip(s.name, "delete-section", s.name)).join("")}</div>`).join("")
          || '<p class="card-sub">No sections yet.</p>'}
      </section>
      <section class="card admin-card">
        <h3 class="card-title">Rooms (${model.rooms.length})</h3>
        <form id="addRoomForm" class="admin-form inline-form">
          <input class="input" id="roomName" placeholder="Room name, e.g. 212 or CL-10" required aria-label="Room name">
          <select class="select" id="roomType" aria-label="Room type">
            <option value="lecture">Lecture room</option><option value="lab">Computer lab</option>
          </select>
          <button class="soft-btn" type="submit">Add room</button>
        </form>
        <p class="admin-group-label">Lecture rooms (${lecture.length})</p>
        <div class="admin-chips">${lecture.map(r => chip(r.name, "delete-room", r.name)).join("") || "None"}</div>
        <p class="admin-group-label">Labs (${labs.length})</p>
        <div class="admin-chips">${labs.map(r => chip(r.name, "delete-room", r.name)).join("") || "None"}</div>
      </section>
    </div>`;
  }

  function renderTeachersTab(model) {
    if (!model) return readonlyCard();
    const loads = workloads(model);
    return `
    <div class="admin-grid">
      <section class="card admin-card">
        <h3 class="card-title">Add teacher</h3>
        <p class="card-sub">Expertise entries match a course code (CSC262), a code prefix
        (CSC for every CSC course), or a title keyword (database). Separate with semicolons.</p>
        <form id="addTeacherForm" class="admin-form">
          <label class="field-label" for="teacherName">Name</label>
          <input class="input" id="teacherName" placeholder="e.g. Rasool Bukhsh" required>
          <label class="field-label" for="teacherExpertise">Expertise</label>
          <input class="input" id="teacherExpertise" placeholder="CSC262; artificial intelligence">
          <label class="field-label" for="teacherMax">Max credit hours</label>
          <input class="input" id="teacherMax" type="number" min="1" max="30" value="12">
          <span class="field-label">Unavailable days</span>
          <div class="chip-row admin-day-row">${DAYS.map((d, i) =>
            `<label class="day-check"><input type="checkbox" name="unavailableDay" value="${i}"> ${d.slice(0, 3)}</label>`).join("")}</div>
          <div class="admin-actions"><button class="soft-btn" type="submit">Add teacher</button></div>
        </form>
        <div class="admin-actions">
          <button class="ghost-btn" data-action="teacher-template">Download teachers CSV template</button>
          <label class="ghost-btn file-btn">Import teachers CSV
            <input type="file" id="importTeachersFile" accept=".csv,text/csv" hidden></label>
        </div>
      </section>
      <section class="card admin-card">
        <h3 class="card-title">Teachers (${model.teachers.length})</h3>
        <div class="admin-list">
        ${model.teachers.map(t => `
          <div class="admin-row">
            <div class="admin-row-main">
              <strong>${esc(t.name)}</strong>
              <span class="admin-row-sub">${esc((t.expertise || []).join("; ") || "No expertise listed")}${
                (t.unavailableDays || []).length
                  ? " · unavailable " + t.unavailableDays.map(d => DAYS[d].slice(0, 3)).join(", ") : ""}</span>
              ${workloadBar(model, t, loads)}
            </div>
            <label class="admin-max">Max
              <input class="input small" type="number" min="1" max="30" value="${esc(t.maxCredits)}"
                data-teacher-max="${esc(t.id)}" aria-label="Max credit hours for ${esc(t.name)}"></label>
            <button class="text-btn danger" data-action="delete-teacher" data-value="${esc(t.id)}">Delete</button>
          </div>`).join("") || '<p class="card-sub">No teachers yet. Add one or import the CSV.</p>'}
        </div>
      </section>
    </div>`;
  }

  function renderCoursesTab(model) {
    if (!model) return readonlyCard();
    const teacherOptions = selected =>
      '<option value="">Auto-assign later</option>' + model.teachers.map(t =>
        `<option value="${esc(t.id)}"${t.id === selected ? " selected" : ""}>${esc(t.name)}</option>`).join("");
    const filter = courseFilter.toLowerCase();
    const visible = model.offerings.filter(o => !filter ||
      (o.code + " " + o.title + " " + o.section).toLowerCase().includes(filter));
    const shown = visible.slice(0, 100);
    return `
    <div class="admin-grid">
      <section class="card admin-card">
        <h3 class="card-title">Add course offering</h3>
        <p class="card-sub">One offering is one course in one section. The same teacher can
        take many offerings; credit hours add up against their limit.</p>
        <form id="addCourseForm" class="admin-form">
          <label class="field-label" for="courseCode">Course code</label>
          <input class="input" id="courseCode" placeholder="CSC262" required>
          <label class="field-label" for="courseTitle">Course title</label>
          <input class="input" id="courseTitle" placeholder="Artificial Intelligence" required>
          <label class="field-label" for="courseSection">Section</label>
          <select class="select" id="courseSection" required>
            ${model.sections.map(s => `<option>${esc(s.name)}</option>`).join("")}
          </select>
          <div class="admin-form-row">
            <div><label class="field-label" for="courseCredits">Credit hours</label>
              <input class="input" id="courseCredits" type="number" min="1" max="6" value="3"></div>
            <div><label class="field-label" for="courseKind">Kind</label>
              <select class="select" id="courseKind"><option value="theory">Theory</option>
              <option value="lab">Lab (3-hour block)</option></select></div>
            <div><label class="field-label" for="courseSessions">Sessions / week</label>
              <input class="input" id="courseSessions" type="number" min="1" max="6" value="2"></div>
          </div>
          <label class="field-label" for="courseTeacher">Teacher</label>
          <select class="select" id="courseTeacher">${teacherOptions(null)}</select>
          <div class="admin-actions"><button class="soft-btn" type="submit"
            ${model.sections.length ? "" : "disabled"}>Add course</button></div>
          ${model.sections.length ? "" : '<p class="card-sub">Add a section first, in Sections and rooms.</p>'}
        </form>
        <div class="admin-actions">
          <button class="ghost-btn" data-action="course-template">Download courses CSV template</button>
          <label class="ghost-btn file-btn">Import courses CSV
            <input type="file" id="importCoursesFile" accept=".csv,text/csv" hidden></label>
        </div>
      </section>
      <section class="card admin-card">
        <h3 class="card-title">Course offerings (${model.offerings.length})</h3>
        <input class="input" id="courseSearch" placeholder="Search code, title or section"
          value="${esc(courseFilter)}" aria-label="Search courses">
        <p class="card-sub">Showing ${shown.length} of ${visible.length}. Change a teacher here to override auto-assignment.</p>
        <div class="admin-list">
        ${shown.map(o => `
          <div class="admin-row">
            <div class="admin-row-main">
              <strong>${esc(o.code)} · ${esc(o.section)}</strong>
              <span class="admin-row-sub">${esc(o.title)} · ${esc(o.kind)} · ${esc(o.credits)} credit hours ·
                ${esc(o.sessions)} session(s)/week</span>
            </div>
            <select class="select offering-teacher" data-offering-teacher="${esc(o.id)}"
              aria-label="Teacher for ${esc(o.code)} ${esc(o.section)}">${teacherOptions(o.teacherId)}</select>
            <button class="text-btn danger" data-action="delete-course" data-value="${esc(o.id)}">Delete</button>
          </div>`).join("") || '<p class="card-sub">No offerings match. Add one or import the CSV.</p>'}
        </div>
      </section>
    </div>`;
  }

  function renderAssignTab(model) {
    if (!model) return readonlyCard();
    const loads = workloads(model);
    const { errors, warnings } = validateModel(model);
    const unassigned = model.offerings.filter(o => !o.teacherId);
    return `
    <div class="admin-grid">
      <section class="card admin-card">
        <h3 class="card-title">Teacher assignment</h3>
        <p class="card-sub">Auto-assign respects expertise and credit-hour limits, keeps loads
        balanced, and leaves manual choices untouched. A teacher can take multiple courses
        and sections until their limit is reached.</p>
        ${countsCards(model)}
        <div class="admin-actions">
          <button class="soft-btn" data-action="auto-assign">Auto-assign unassigned (${unassigned.length})</button>
          <button class="ghost-btn" data-action="auto-assign-all">Reassign everyone</button>
        </div>
        ${lastAssignResult ? `<div class="verdict ${lastAssignResult.complete ? "ok" : ""}">
          ${lastAssignResult.complete
            ? "Every offering has a teacher, all within credit-hour limits."
            : lastAssignResult.unassigned.length + " offering(s) could not be assigned:"}
          ${lastAssignResult.unassigned.map(u =>
            `<div class="assign-reason"><strong>${esc(u.code)} (${esc(u.section)}):</strong> ${esc(u.reason)}</div>`).join("")}
        </div>` : ""}
        <h3 class="card-title admin-subhead">Validation</h3>
        ${errors.length || warnings.length
          ? '<ul class="validation-list">' +
            errors.map(e => `<li class="error">${esc(e)}</li>`).join("") +
            warnings.map(w => `<li class="warning">${esc(w)}</li>`).join("") + "</ul>"
          : '<p class="card-sub">No problems found. This dataset is ready to generate.</p>'}
      </section>
      <section class="card admin-card">
        <h3 class="card-title">Workload by teacher</h3>
        <div class="admin-list">
        ${model.teachers.map(t => `
          <div class="admin-row"><div class="admin-row-main">
            <strong>${esc(t.name)}</strong>
            <span class="admin-row-sub">${model.offerings.filter(o => o.teacherId === t.id).length} offering(s)</span>
            ${workloadBar(model, t, loads)}
          </div></div>`).join("") || '<p class="card-sub">No teachers yet.</p>'}
        </div>
        <h3 class="card-title admin-subhead">Publish</h3>
        <p class="card-sub">Generate, then use the Section / Teacher / Room views on the
        timetable screen. Print saves a PDF of the current view; Export CSV downloads
        every session for the department office.</p>
        <div class="admin-actions">
          <button class="soft-btn" data-action="generate">Generate timetable</button>
          <button class="ghost-btn" data-action="export-timetable">Export timetable CSV</button>
        </div>
      </section>
    </div>`;
  }

  function readonlyCard() {
    return `<section class="card admin-card">
      <h3 class="card-title">Official dataset is read-only</h3>
      <p class="card-sub">Create a blank semester or clone the official dataset in
      Semester and data, then customize the copy. The official Fall 2026 data is never changed.</p>
    </section>`;
  }

  function render() {
    const body = $("adminBody");
    if (!body) return;
    const model = currentModel();
    body.innerHTML = activeTab === "dataset" ? renderDatasetTab(model)
      : activeTab === "structure" ? renderStructureTab(model)
      : activeTab === "teachers" ? renderTeachersTab(model)
      : activeTab === "courses" ? renderCoursesTab(model)
      : renderAssignTab(model);
    bindAdminEvents(model);
  }

  function readFile(input, handler) {
    const file = input.files && input.files[0];
    if (!file) return;
    file.text().then(handler).catch(() => note("That file could not be read.", true));
    input.value = "";
  }

  function bindAdminEvents(model) {
    const body = $("adminBody");
    body.querySelectorAll("[data-action]").forEach(el =>
      el.addEventListener("click", () => handleAction(el.dataset.action, el.dataset.value)));

    const datasetSelect = $("datasetSelect");
    if (datasetSelect) datasetSelect.addEventListener("change", () => {
      if (datasetSelect.value === "official") { activateOfficial("Official Fall 2026 dataset is active."); return; }
      const store = loadStore();
      const picked = store.datasets.find(d => d.id === datasetSelect.value);
      if (picked) { store.activeId = picked.id; saveStore(store);
        SchedulerApp.applyDataset(picked); render();
        note(picked.name + " (" + picked.semester + ") is now the active dataset."); }
    });

    const on = (id, event, handler) => { const el = $(id); if (el) el.addEventListener(event, handler); };

    on("newDatasetForm", "submit", e => {
      e.preventDefault();
      const created = blankModel($("newName").value.trim(), $("newSemester").value.trim(),
                                 SchedulerApp.officialData());
      lastAssignResult = null;
      persist(created, "Blank semester created with the current rooms. Add sections, teachers and courses.");
    });
    on("renameForm", "submit", e => {
      e.preventDefault();
      const m = requireModel(); if (!m) return;
      m.name = $("renameName").value.trim() || m.name;
      m.semester = $("renameSemester").value.trim() || m.semester;
      persist(m, "Dataset renamed to " + m.name + " (" + m.semester + ").");
    });
    on("importJsonFile", "change", e => readFile(e.target, text => {
      try {
        const imported = JSON.parse(text);
        if (!imported || !Array.isArray(imported.sections) ||
            !Array.isArray(imported.teachers) || !Array.isArray(imported.offerings) ||
            !Array.isArray(imported.rooms)) throw new Error("shape");
        imported.id = uid();
        imported.name = imported.name || "Imported dataset";
        imported.semester = imported.semester || "Imported";
        lastAssignResult = null;
        persist(imported, "Imported dataset is now active: " + imported.name + " (" + imported.semester + ").");
      } catch (err) { note("That JSON is not a scheduler dataset export.", true); }
    }));
    on("addSectionForm", "submit", e => {
      e.preventDefault();
      const m = requireModel(); if (!m) return;
      const name = $("sectionName").value.trim();
      if (m.sections.some(s => s.name === name)) { note("Section " + name + " already exists.", true); return; }
      m.sections.push({ name, program: $("sectionProgram").value.trim() || name.split("-")[0] });
      persist(m, "Section " + name + " added.");
    });
    on("addRoomForm", "submit", e => {
      e.preventDefault();
      const m = requireModel(); if (!m) return;
      const name = $("roomName").value.trim();
      if (m.rooms.some(r => r.name === name)) { note("Room " + name + " already exists.", true); return; }
      m.rooms.push({ name, type: $("roomType").value });
      persist(m, "Room " + name + " added.");
    });
    on("addTeacherForm", "submit", e => {
      e.preventDefault();
      const m = requireModel(); if (!m) return;
      const name = $("teacherName").value.trim();
      m.teachers.push({
        id: uid(), name,
        expertise: $("teacherExpertise").value.split(";").map(s => s.trim()).filter(Boolean),
        maxCredits: Number($("teacherMax").value) || 12,
        unavailableDays: [...body.querySelectorAll('input[name="unavailableDay"]:checked')]
          .map(c => Number(c.value)),
      });
      persist(m, "Teacher " + name + " added.");
    });
    on("importTeachersFile", "change", e => readFile(e.target, text => {
      const m = requireModel(); if (!m) return;
      const result = importTeachersCsv(m, text);
      persist(m, "Teachers CSV imported: " + result.added + " added, " + result.updated + " updated.");
    }));
    on("addCourseForm", "submit", e => {
      e.preventDefault();
      const m = requireModel(); if (!m) return;
      const code = $("courseCode").value.trim().toUpperCase();
      const section = $("courseSection").value;
      const kind = $("courseKind").value;
      if (m.offerings.some(o => o.code === code && o.section === section && o.kind === kind)) {
        note(code + " (" + section + ", " + kind + ") already exists.", true); return;
      }
      m.offerings.push({
        id: uid(), code, title: $("courseTitle").value.trim(), section,
        credits: Number($("courseCredits").value) || 3, kind,
        sessions: Number($("courseSessions").value) || 1,
        teacherId: $("courseTeacher").value || null,
      });
      persist(m, code + " added for " + section + ".");
    });
    on("importCoursesFile", "change", e => readFile(e.target, text => {
      const m = requireModel(); if (!m) return;
      const result = importCoursesCsv(m, text);
      persist(m, "Courses CSV imported: " + result.added + " offerings added, " +
        result.skipped + " skipped (duplicates or incomplete), " +
        result.sectionsAdded + " sections and " + result.teachersAdded + " teachers created.");
    }));
    on("courseSearch", "input", e => {
      courseFilter = e.target.value;
      const pos = e.target.selectionStart;
      render();
      const search = $("courseSearch");
      if (search) { search.focus(); search.setSelectionRange(pos, pos); }
    });

    body.querySelectorAll("[data-teacher-max]").forEach(input =>
      input.addEventListener("change", () => {
        const m = requireModel(); if (!m) return;
        const teacher = m.teachers.find(t => t.id === input.dataset.teacherMax);
        if (teacher) {
          teacher.maxCredits = Number(input.value) || teacher.maxCredits;
          persist(m, teacher.name + " limit set to " + teacher.maxCredits + " credit hours.");
        }
      }));
    body.querySelectorAll("[data-offering-teacher]").forEach(select =>
      select.addEventListener("change", () => {
        const m = requireModel(); if (!m) return;
        const offering = m.offerings.find(o => o.id === select.dataset.offeringTeacher);
        if (offering) {
          offering.teacherId = select.value || null;
          const teacher = m.teachers.find(t => t.id === offering.teacherId);
          persist(m, offering.code + " (" + offering.section + ") assigned to " +
            (teacher ? teacher.name : "auto-assign") + ".");
        }
      }));
  }

  function handleAction(action, value) {
    const official = global.SchedulerApp ? SchedulerApp.officialData() : null;
    if (action === "reset-official") { lastAssignResult = null; activateOfficial("Back to the official Fall 2026 dataset."); return; }
    if (action === "clone-official") {
      if (!official) { note("Official data has not loaded yet.", true); return; }
      lastAssignResult = null;
      persist(cloneOfficial(official),
        "Official dataset cloned. Offerings with no named instructor in the source are unassigned; auto-assign them in Assign and publish.");
      return;
    }
    if (action === "course-template") { download("courses-template.csv", COURSE_TEMPLATE, "text/csv"); return; }
    if (action === "teacher-template") { download("teachers-template.csv", TEACHER_TEMPLATE, "text/csv"); return; }
    if (action === "generate") { showAdmin(false); SchedulerApp.runSolver(); return; }
    if (action === "export-timetable") { $("exportCsvBtn").click(); return; }

    const model = requireModel();
    if (!model) return;
    if (action === "delete-dataset") {
      const store = loadStore();
      store.datasets = store.datasets.filter(d => d.id !== model.id);
      store.activeId = "official";
      saveStore(store);
      lastAssignResult = null;
      SchedulerApp.applyDataset(null);
      render();
      note("Custom dataset deleted. Official Fall 2026 dataset is active.");
    } else if (action === "export-json") {
      download(model.name.replace(/[^a-z0-9]+/gi, "-").toLowerCase() + ".json",
               JSON.stringify(model, null, 2), "application/json");
      note("Dataset JSON exported. Import it on another device to use it there.");
    } else if (action === "delete-section") {
      const used = model.offerings.filter(o => o.section === value).length;
      model.sections = model.sections.filter(s => s.name !== value);
      persist(model, "Section " + value + " removed." +
        (used ? " Its " + used + " offering(s) now point at a missing section; delete or re-add the section." : ""));
    } else if (action === "delete-room") {
      model.rooms = model.rooms.filter(r => r.name !== value);
      persist(model, "Room " + value + " removed.");
    } else if (action === "delete-teacher") {
      const teacher = model.teachers.find(t => t.id === value);
      model.teachers = model.teachers.filter(t => t.id !== value);
      model.offerings.forEach(o => { if (o.teacherId === value) o.teacherId = null; });
      persist(model, (teacher ? teacher.name : "Teacher") + " removed; their offerings are unassigned.");
    } else if (action === "delete-course") {
      model.offerings = model.offerings.filter(o => o.id !== value);
      persist(model, "Course offering removed.");
    } else if (action === "auto-assign" || action === "auto-assign-all") {
      const result = TimetableSolver.assignTeachers(model.teachers, model.offerings,
        { respectExisting: action === "auto-assign" });
      model.offerings.forEach(o => { o.teacherId = result.assignments[o.id] || null; });
      lastAssignResult = result;
      persist(model, result.complete
        ? "Auto-assign complete: every offering has a teacher within credit-hour limits."
        : "Auto-assign placed what it could; see reasons below.");
    }
  }

  function showAdmin(show) {
    const panel = $("adminPanel");
    const layout = document.querySelector(".layout");
    panel.hidden = !show;
    layout.style.display = show ? "none" : "";
    $("adminToggle").setAttribute("aria-expanded", String(show));
    $("adminToggleLabel").textContent = show ? "Timetable" : "Customize";
    if (show) { render(); window.scrollTo({ top: 0, behavior: "smooth" }); }
  }

  function initUI() {
    $("adminToggle").addEventListener("click", () => showAdmin($("adminPanel").hidden));
    $("adminBackBtn").addEventListener("click", () => showAdmin(false));
    $("adminGenerateBtn").addEventListener("click", () => { showAdmin(false); SchedulerApp.runSolver(); });
    document.querySelectorAll(".admin-tab").forEach(tab =>
      tab.addEventListener("click", () => {
        document.querySelectorAll(".admin-tab").forEach(t => {
          t.classList.remove("active"); t.setAttribute("aria-selected", "false");
        });
        tab.classList.add("active"); tab.setAttribute("aria-selected", "true");
        activeTab = tab.dataset.adminTab;
        note("");
        render();
      }));
  }

  global.AdminModule = {
    initUI, loadActiveModel, toSolverData, baseUnavailable, validateActive,
    validateModel, cloneOfficial, blankModel, importCoursesCsv, importTeachersCsv,
    parseCsv, workloads, showAdmin,
  };
  if (typeof module !== "undefined" && module.exports) module.exports = global.AdminModule;
})(typeof window !== "undefined" ? window : globalThis);
