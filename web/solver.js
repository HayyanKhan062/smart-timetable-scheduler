/* Smart University Timetable Scheduler: browser solver.
   Mirror of the Python reference implementation in ../solver/.
   Subsystem A rules engine, Subsystem B CSP, Subsystem C genetic algorithm.
   Kept dependency free so the demo deploys as a static site on Vercel. */
(function (global) {
  "use strict";
  const DAYS = 6, PERIODS = 6;

  function mulberry32(seed) {
    return function () {
      seed |= 0; seed = (seed + 0x6D2B79F5) | 0;
      let t = Math.imul(seed ^ (seed >>> 15), 1 | seed);
      t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t;
      return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
    };
  }

  /* Subsystem A: knowledge-based rules engine (forward chaining). */
  const RULES = [
    ["R1-lab-room", s => s.kind === "lab", "requires a computer lab room"],
    ["R2-lab-duration", s => s.kind === "lab", "occupies one 3-hour block"],
    ["R3-theory-room", s => s.kind === "theory", "requires a lecture room"],
    ["R4-theory-duration", s => s.kind === "theory", "occupies one 90-minute period"],
    ["R5-teacher-single-booking", () => true, "teacher cannot be double-booked"],
    ["R6-section-single-booking", () => true, "section cannot be double-booked"],
    ["R7-room-single-booking", () => true, "room cannot be double-booked"],
    ["R8-same-course-spread", s => s.kind === "theory", "repeat lectures on different days"],
  ];

  const TEACHER_ALIASES = { "hilal jaan": "hilal jan" };
  function canonicalTeacher(name) {
    let text = String(name || "").trim().replace(/\s+/g, " ");
    text = text.replace(/^[\d\s\(\),]+/, "");
    let key = text.replace(/^(mr|ms|mrs|miss|dr|prof)\.?\s+/i, "").toLowerCase();
    if (!/[a-z]/.test(key)) return "TBA";
    key = TEACHER_ALIASES[key] || key;
    if (!key) return "TBA";
    return key.replace(/\b\w/g, ch => ch.toUpperCase());
  }

  function buildSessions(courses) {
    const sessions = [];
    let id = 0;
    for (const c of courses || []) {
      const count = Number.parseInt(c.sessions, 10) || 0;
      if (count <= 0) continue;
      const section = String(c.section || "UNKNOWN").trim();
      const kind = String(c.kind || "").toLowerCase() === "lab" ? "lab" : "theory";
      for (let i = 0; i < count; i++) {
        const s = { id: id++, section,
          program: String(c.program || section.split("-")[0]).trim(),
          code: String(c.code || "GEN000").trim(),
          title: String(c.title || "Untitled course").trim(),
          teacher: canonicalTeacher(c.teacher) !== "TBA"
            ? canonicalTeacher(c.teacher)
            : "TBA (" + section + " " + String(c.code || "GEN000").trim() + ")",
          kind,
          duration: kind === "lab" ? 2 : 1,
          roomType: kind === "lab" ? "lab" : "lecture", prerequisites: [] };
        for (const [name, cond, fact] of RULES) {
          if (cond(s)) s.prerequisites.push([name, fact]);
        }
        sessions.push(s);
      }
    }
    return sessions;
  }

  function legalSlots(s, data, unavailable) {
    const rooms = s.roomType === "lab" ? data.lab_rooms : data.lecture_rooms;
    const starts = s.duration === 2 ? [0, 2, 4] : [0, 1, 2, 3, 4, 5];
    const blocked = unavailable[s.teacher] || new Set();
    const out = [];
    for (let d = 0; d < DAYS; d++) for (const st of starts) {
      let bad = false;
      for (let k = 0; k < s.duration; k++) if (blocked.has(d + ":" + (st + k))) bad = true;
      if (!bad) for (const r of rooms) out.push([d, st, r]);
    }
    return out;
  }

  /* Subsystem B: CSP backtracking, MRV window, forward checking via occupancy. */
  function preflight(sessions, data, unavailable) {
    if (!sessions.length) return null;
    if (sessions.some(s => s.roomType === "lab") && !data.lab_rooms.length)
      return "Lab sessions exist but no lab rooms are available.";
    if (sessions.some(s => s.roomType !== "lab") && !data.lecture_rooms.length)
      return "Theory sessions exist but no lecture rooms are available.";
    const total = DAYS * PERIODS;
    const tLoad = {}, sLoad = {};
    let labP = 0, theoryP = 0;
    for (const s of sessions) {
      tLoad[s.teacher] = (tLoad[s.teacher] || 0) + s.duration;
      sLoad[s.section] = (sLoad[s.section] || 0) + s.duration;
      if (s.roomType === "lab") labP += s.duration; else theoryP += s.duration;
      if (!legalSlots(s, data, unavailable).length)
        return "No legal slot for " + s.section + " " + s.code +
               ": teacher " + s.teacher + " is unavailable in every period.";
    }
    for (const [t, load] of Object.entries(tLoad)) {
      const free = total - (unavailable[t] ? unavailable[t].size : 0);
      if (load > free) return t + " needs " + load + " periods but only " + free + " are available.";
    }
    for (const [sec, load] of Object.entries(sLoad))
      if (load > total) return "Section " + sec + " needs " + load + " periods, more than the " + total + " in a week.";
    if (labP > data.lab_rooms.length * total) return "Lab demand exceeds total lab room capacity.";
    if (theoryP > data.lecture_rooms.length * total) return "Theory demand exceeds total lecture room capacity.";
    return null;
  }

  function solveCSP(sessions, data, unavailable, seed) {
    const reason = preflight(sessions, data, unavailable);
    if (reason) return { assignment: null, nodes: 0, backtracks: 0, reason };
    const rng = mulberry32(seed || 42);
    const started = performance.now();
    const teacherLoad = {};
    sessions.forEach(s => teacherLoad[s.teacher] = (teacherLoad[s.teacher] || 0) + s.duration);
    const remaining = [...sessions].sort((a, b) =>
      b.duration - a.duration || teacherLoad[b.teacher] - teacherLoad[a.teacher] || rng() - 0.5);
    const domains = new Map();
    for (const s of remaining) {
      const values = legalSlots(s, data, unavailable);
      values.sort((a, b) => a[1] - b[1] || rng() - 0.5);
      domains.set(s.id, values);
    }
    const assignment = new Map();
    const tBusy = new Set(), sBusy = new Set(), rBusy = new Set();
    const courseDays = new Map();
    let nodes = 0, backtracks = 0;
    const stack = [];

    const consistent = (s, d, st, r) => {
      for (let k = 0; k < s.duration; k++) {
        const p = st + k;
        if (tBusy.has(s.teacher + "|" + d + "|" + p)) return false;
        if (sBusy.has(s.section + "|" + d + "|" + p)) return false;
        if (rBusy.has(r + "|" + d + "|" + p)) return false;
      }
      if (s.kind === "theory") {
        const used = courseDays.get(s.section + "|" + s.code);
        if (used && used.has(d)) return false;
      }
      return true;
    };
    const place = (s, d, st, r) => {
      assignment.set(s.id, [d, st, r]);
      for (let k = 0; k < s.duration; k++) {
        const p = st + k;
        tBusy.add(s.teacher + "|" + d + "|" + p);
        sBusy.add(s.section + "|" + d + "|" + p);
        rBusy.add(r + "|" + d + "|" + p);
      }
      if (s.kind === "theory") {
        const key = s.section + "|" + s.code;
        if (!courseDays.has(key)) courseDays.set(key, new Set());
        courseDays.get(key).add(d);
      }
    };
    const unplace = (s, d, st, r) => {
      assignment.delete(s.id);
      for (let k = 0; k < s.duration; k++) {
        const p = st + k;
        tBusy.delete(s.teacher + "|" + d + "|" + p);
        sBusy.delete(s.section + "|" + d + "|" + p);
        rBusy.delete(r + "|" + d + "|" + p);
      }
      if (s.kind === "theory") courseDays.get(s.section + "|" + s.code).delete(d);
    };

    while (remaining.length) {
      let best = null, bestCount = Infinity;
      for (const s of remaining.slice(0, 40)) {
        let count = 0;
        for (const [d, st, r] of domains.get(s.id)) {
          if (consistent(s, d, st, r)) { count++; if (count >= bestCount) break; }
        }
        if (count < bestCount) { best = s; bestCount = count; if (count === 0) break; }
      }
      let placed = false;
      for (const [d, st, r] of domains.get(best.id)) {
        nodes++;
        if (consistent(best, d, st, r)) {
          place(best, d, st, r);
          remaining.splice(remaining.indexOf(best), 1);
          stack.push([best, d, st, r]);
          placed = true;
          break;
        }
      }
      if (!placed) {
        backtracks++;
        if (backtracks > 200) return { assignment: null, nodes, backtracks, reason: "Constraints appear unsatisfiable: search exhausted its restart budget." };
        for (let i = 0; i < Math.min(25, stack.length); i++) {
          const [s, d, st, r] = stack.pop();
          unplace(s, d, st, r);
          remaining.unshift(s);
          const dom = domains.get(s.id);
          dom.sort(() => rng() - 0.5);
          dom.sort((a, b) => a[1] - b[1]);
        }
      }
    }
    return { assignment, nodes, backtracks,
             seconds: (performance.now() - started) / 1000 };
  }

  function countClashes(sessions, assignment) {
    const byId = new Map(sessions.map(s => [s.id, s]));
    const seen = [new Set(), new Set(), new Set()];
    let clashes = 0;
    for (const [sid, [d, st, r]] of assignment) {
      const s = byId.get(sid);
      for (let k = 0; k < s.duration; k++) {
        const p = st + k;
        const keys = [s.teacher + "|" + d + "|" + p, s.section + "|" + d + "|" + p, r + "|" + d + "|" + p];
        keys.forEach((key, i) => { if (seen[i].has(key)) clashes++; seen[i].add(key); });
      }
    }
    return clashes;
  }

  /* Subsystem C: genetic algorithm + hill-climbing local search. */
  const WEIGHTS = { sectionGap: 4, teacherGap: 3, late: 2, roomSpread: 0.2, dayBalance: 1.5 };

  function fitness(sessions, assignment) {
    const byId = new Map(sessions.map(s => [s.id, s]));
    const sectionDay = new Map(), teacherDay = new Map(), sectionRooms = new Map();
    let late = 0;
    for (const [sid, [d, st, r]] of assignment) {
      const s = byId.get(sid);
      for (let k = 0; k < s.duration; k++) {
        const p = st + k;
        const sk = s.section + "|" + d, tk = s.teacher + "|" + d;
        if (!sectionDay.has(sk)) sectionDay.set(sk, new Set());
        if (!teacherDay.has(tk)) teacherDay.set(tk, new Set());
        sectionDay.get(sk).add(p); teacherDay.get(tk).add(p);
      }
      if (!sectionRooms.has(s.section)) sectionRooms.set(s.section, new Set());
      sectionRooms.get(s.section).add(r);
      if (st >= PERIODS - 1) late++;
    }
    const gaps = map => {
      let total = 0;
      for (const periods of map.values()) {
        if (periods.size > 1) total += (Math.max(...periods) - Math.min(...periods) + 1) - periods.size;
      }
      return total;
    };
    const sectionGaps = gaps(sectionDay), teacherGaps = gaps(teacherDay);
    let roomSpread = 0;
    sectionRooms.forEach(r => roomSpread += r.size);
    const loads = new Map();
    for (const [key, periods] of sectionDay) {
      const section = key.split("|")[0];
      if (!loads.has(section)) loads.set(section, []);
      loads.get(section).push(periods.size);
    }
    let imbalance = 0;
    loads.forEach(days => {
      const full = days.concat(Array(DAYS - days.length).fill(0));
      const mean = full.reduce((a, b) => a + b, 0) / DAYS;
      imbalance += full.reduce((a, x) => a + Math.abs(x - mean), 0);
    });
    const penalty = WEIGHTS.sectionGap * sectionGaps + WEIGHTS.teacherGap * teacherGaps
      + WEIGHTS.late * late + WEIGHTS.roomSpread * roomSpread + WEIGHTS.dayBalance * imbalance;
    return { score: -penalty, sectionGaps, teacherGaps, late, roomSpread,
             imbalance: Math.round(imbalance * 10) / 10 };
  }

  function courseDayViolations(sessions, assignment) {
    const byId = new Map(sessions.map(s => [s.id, s]));
    const seen = new Set(); let violations = 0;
    for (const [sid, [d]] of assignment) {
      const s = byId.get(sid);
      if (!s || s.kind !== "theory") continue;
      const key = s.section + "|" + s.code + "|" + d;
      if (seen.has(key)) violations++;
      seen.add(key);
    }
    return violations;
  }

  function repair(sessions, data, unavailable, child, fallback, rng) {
    const tBusy = new Set(), sBusy = new Set(), rBusy = new Set();
    const courseDays = new Set();
    const out = new Map();
    const fits = (s, cand) => {
      if (!cand) return false;
      const [d, st, r] = cand;
      if (s.kind === "theory" && courseDays.has(s.section + "|" + s.code + "|" + d)) return false;
      for (let k = 0; k < s.duration; k++) {
        const p = st + k;
        if (tBusy.has(s.teacher + "|" + d + "|" + p) ||
            sBusy.has(s.section + "|" + d + "|" + p) ||
            rBusy.has(r + "|" + d + "|" + p)) return false;
      }
      return true;
    };
    const keep = (s, cand) => {
      out.set(s.id, cand);
      if (s.kind === "theory") courseDays.add(s.section + "|" + s.code + "|" + cand[0]);
      const [d, st, r] = cand;
      for (let k = 0; k < s.duration; k++) {
        const p = st + k;
        tBusy.add(s.teacher + "|" + d + "|" + p);
        sBusy.add(s.section + "|" + d + "|" + p);
        rBusy.add(r + "|" + d + "|" + p);
      }
    };
    for (const s of sessions) {
      if (fits(s, child.get(s.id))) { keep(s, child.get(s.id)); continue; }
      if (fits(s, fallback.get(s.id))) { keep(s, fallback.get(s.id)); continue; }
      const slots = legalSlots(s, data, unavailable).sort(() => rng() - 0.5);
      const slot = slots.find(cand => fits(s, cand));
      keep(s, slot || fallback.get(s.id));
    }
    return out;
  }

  function mutate(sessions, data, unavailable, individual, rng, moves) {
    const child = new Map(individual);
    for (let i = 0; i < moves; i++) {
      const s = sessions[Math.floor(rng() * sessions.length)];
      const slots = legalSlots(s, data, unavailable);
      if (slots.length) child.set(s.id, slots[Math.floor(rng() * slots.length)]);
    }
    return child;
  }

  /* Async evolution so the UI can animate the fitness chart per generation. */
  async function evolve(sessions, data, unavailable, seedAssignment, options, onGeneration) {
    const generations = options.generations || 30;
    const popSize = options.population || 20;
    const rng = mulberry32(options.seed || 7);
    const started = performance.now();
    if (!sessions.length) return { assignment: new Map(), history: [0],
      avgHistory: [0], initialFitness: 0, finalFitness: 0,
      breakdown: fitness([], new Map()), localMoves: 0, clashes: 0,
      courseDayViolations: 0, seconds: 0 };
    let population = [new Map(seedAssignment)];
    for (let i = 1; i < popSize; i++) {
      population.push(repair(sessions, data, unavailable,
        mutate(sessions, data, unavailable, seedAssignment, rng, Math.max(4, sessions.length / 25 | 0)),
        seedAssignment, rng));
    }
    const scoreAll = pop => pop
      .map(ind => [fitness(sessions, ind).score, ind])
      .sort((a, b) => b[0] - a[0]);
    let scored = scoreAll(population);
    const history = [Math.round(scored[0][0] * 100) / 100];
    const avgHistory = [Math.round(scored.reduce((x, y) => x + y[0], 0) / scored.length * 100) / 100];
    if (onGeneration) onGeneration(0, history[0], scored[0][1]);

    for (let gen = 1; gen <= generations; gen++) {
      const children = [scored[0][1]];
      const tournament = () => {
        let best = null;
        for (let i = 0; i < 3; i++) {
          const c = scored[Math.floor(rng() * scored.length)];
          if (!best || c[0] > best[0]) best = c;
        }
        return best[1];
      };
      while (children.length < popSize) {
        const a = tournament(), b = tournament();
        const child = new Map();
        // Section-block crossover: inherit each section schedule whole from
        // one parent, preserving good per-section structure.
        const sectionParent = new Map();
        for (const s of sessions) {
          if (!sectionParent.has(s.section)) sectionParent.set(s.section, rng() < 0.5 ? a : b);
          child.set(s.id, sectionParent.get(s.section).get(s.id));
        }
        let repaired = repair(sessions, data, unavailable, child, a, rng);
        repaired = repair(sessions, data, unavailable,
          mutate(sessions, data, unavailable, repaired, rng, 4),
          repaired, rng);
        children.push(repaired);
      }
      scored = scoreAll(children);
      history.push(Math.round(scored[0][0] * 100) / 100);
      avgHistory.push(Math.round(scored.reduce((x, y) => x + y[0], 0) / scored.length * 100) / 100);
      if (onGeneration) {
        onGeneration(gen, history[gen], scored[0][1]);
        await new Promise(r => setTimeout(r, 30));
      }
    }

    /* Hill-climbing local search polish. */
    let best = new Map(scored[0][1]);
    let bestScore = fitness(sessions, best).score;
    let accepted = 0;
    for (let i = 0; i < 2500; i++) {
      const s = sessions[Math.floor(rng() * sessions.length)];
      const slots = legalSlots(s, data, unavailable);
      if (!slots.length) continue;
      const trial = new Map(best);
      trial.set(s.id, slots[Math.floor(rng() * slots.length)]);
      if (countClashes(sessions, trial) > 0) continue;
      if (courseDayViolations(sessions, trial) > 0) continue;
      const score = fitness(sessions, trial).score;
      if (score > bestScore) { best = trial; bestScore = score; accepted++; }
    }
    const finalFit = fitness(sessions, best);
    return { assignment: best, history, avgHistory, initialFitness: history[0],
             finalFitness: Math.round(finalFit.score * 100) / 100,
             breakdown: finalFit, localMoves: accepted,
             clashes: countClashes(sessions, best),
             courseDayViolations: courseDayViolations(sessions, best),
             seconds: (performance.now() - started) / 1000 };
  }

  /* Teacher assignment (mirror of solver/teacher_assignment.py).
     Variables: unassigned offerings. Domain: teachers whose expertise
     matches (exact code, code prefix, or title keyword). Hard cap on
     credit hours; a teacher may take many courses and sections.
     Backtracking, most-constrained first, least-loaded value order.
     Impossible cases return partial coverage with plain reasons. */
  const normToken = text => String(text || "").toLowerCase().replace(/[^a-z0-9]/g, "");

  function expertiseMatches(teacher, offering) {
    const code = normToken(offering.code);
    const titleWords = new Set(String(offering.title || "").split(/\W+/).map(normToken));
    for (const entry of teacher.expertise || []) {
      const token = normToken(entry);
      if (!token) continue;
      if (token === code) return true;
      if (token.length >= 3 && /^[a-z]+$/.test(token) && code.startsWith(token)) return true;
      if (titleWords.has(token)) return true;
    }
    return false;
  }

  function assignTeachers(teachers, offerings, options) {
    teachers = teachers || []; offerings = offerings || [];
    const respectExisting = !options || options.respectExisting !== false;
    const nodeBudget = (options && options.nodeBudget) || 20000;
    const byTeacher = new Map(teachers.map(t => [t.id, t]));
    const byOffering = new Map(offerings.map(o => [o.id, o]));
    const credits = o => Number(o.credits) || 0;
    const cap = t => Number(t.maxCredits) || 0;
    const eligible = o => teachers.filter(t => expertiseMatches(t, o));
    const computeLoads = assignments => {
      const loads = {};
      teachers.forEach(t => loads[t.id] = 0);
      for (const [oid, tid] of Object.entries(assignments)) {
        if (byOffering.has(oid) && tid in loads) loads[tid] += credits(byOffering.get(oid));
      }
      return loads;
    };

    let assignments = {};
    if (respectExisting) {
      for (const o of offerings) if (o.teacherId && byTeacher.has(o.teacherId)) assignments[o.id] = o.teacherId;
    }
    const pending = offerings.filter(o => !(o.id in assignments))
      .sort((a, b) => eligible(a).length - eligible(b).length || credits(b) - credits(a));
    let loads = computeLoads(assignments);
    let nodes = 0;

    const search = index => {
      if (index === pending.length) return true;
      if (++nodes > nodeBudget) return false;
      const offering = pending[index];
      const candidates = eligible(offering)
        .filter(t => loads[t.id] + credits(offering) <= cap(t))
        .sort((a, b) => loads[a.id] / Math.max(cap(a), 1) - loads[b.id] / Math.max(cap(b), 1)
                        || loads[a.id] - loads[b.id]);
      for (const teacher of candidates) {
        assignments[offering.id] = teacher.id;
        loads[teacher.id] += credits(offering);
        if (search(index + 1)) return true;
        delete assignments[offering.id];
        loads[teacher.id] -= credits(offering);
      }
      return false;
    };

    if (!search(0)) {
      // Greedy maximum coverage with reasons, never a hang or crash.
      assignments = {};
      if (respectExisting) {
        for (const o of offerings) if (o.teacherId && byTeacher.has(o.teacherId)) assignments[o.id] = o.teacherId;
      }
      loads = computeLoads(assignments);
      for (const offering of pending) {
        const candidates = eligible(offering)
          .filter(t => loads[t.id] + credits(offering) <= cap(t))
          .sort((a, b) => loads[a.id] / Math.max(cap(a), 1) - loads[b.id] / Math.max(cap(b), 1));
        if (!candidates.length) continue;
        assignments[offering.id] = candidates[0].id;
        loads[candidates[0].id] += credits(offering);
      }
    }

    loads = computeLoads(assignments);
    const reasonFor = offering => {
      if (!teachers.length) return "No teachers exist in the dataset yet.";
      const pool = eligible(offering);
      if (!pool.length) return "No teacher has expertise matching " + offering.code +
        " (" + offering.title + "). Add the code, its prefix, or a title keyword to a teacher's expertise.";
      return "Every eligible teacher is at their credit-hour limit: " +
        pool.map(t => t.name + " " + loads[t.id] + "/" + cap(t)).join(", ") + ".";
    };
    const unassigned = offerings.filter(o => !(o.id in assignments))
      .map(o => ({ offeringId: o.id, code: o.code, section: o.section, reason: reasonFor(o) }));
    return { assignments, unassigned, loads, complete: unassigned.length === 0, searchNodes: nodes };
  }

  const api = { buildSessions, solveCSP, evolve, fitness, countClashes, courseDayViolations, canonicalTeacher, expertiseMatches, assignTeachers, RULES };
  if (typeof module !== "undefined" && module.exports) module.exports = api;
  global.TimetableSolver = api;
})(typeof window !== "undefined" ? window : globalThis);
