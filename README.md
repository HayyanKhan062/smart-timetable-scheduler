# Smart University Timetable Scheduler

An AI timetable scheduler for the whole Computer Science department at
COMSATS Islamabad (BCS, BSE, BAI, BDS, BCT). It combines three classic AI
techniques into one pipeline and presents the result in a modern dashboard
with live evolution charting.

CSC262 Artificial Intelligence semester final project.

Live demo: https://hayyankhan062.github.io/smart-timetable-scheduler/
Repository: https://github.com/HayyanKhan062/smart-timetable-scheduler
CLO-5: implement fundamental AI algorithms and techniques using appropriate
software tools. CLO-6: develop an AI-based solution for a real-world problem
by integrating appropriate AI techniques.

## Architecture

| Subsystem | Technique | File |
|---|---|---|
| A. Rules engine | Knowledge-based expert system, forward chaining production rules with explanation trace | `solver/rules_engine.py` |
| B. CSP solver | Backtracking search, MRV variable ordering, forward checking via occupancy indexes | `solver/csp_solver.py` |
| C. Optimizer | Genetic algorithm (tournament selection, section-block crossover, mutation, elitism, clash repair) plus hill-climbing local search | `solver/genetic_optimizer.py` |

The Python package in `solver/` is the reference implementation for the viva.
`web/solver.js` mirrors the same algorithms in dependency-free JavaScript so
the live demo deploys as a static site on Vercel free tier with no backend.
Both share `data/department.json`.

### CSP model

- Variables: one per weekly session (704 in the department dataset)
- Domains: day, start period and room triples allowed by the rules engine
- Hard constraints: no teacher, section or room double-booking; labs only
  in lab rooms as 3-hour blocks; repeat lectures of a course on different
  days; teacher unavailability from the what-if control
- Soft constraints scored by GA fitness: student gaps, teacher gaps, late
  sessions, room spread, day balance

## Data provenance

Derived from the official Department of Computer Science Fall 2026 timetable
PDF. `data/parse_timetable.py` extracts the course tables with pdftotext.
All 50 sections across the five programmes parse (BCS 15, BSE 11, BAI 8,
BDS 8, BCT 8): 450 course rows, 704 weekly sessions, 143 instructor name
variants collapsing to 127 canonical teachers, 22 lecture rooms and 12
computer labs. The semester sheets use several layout variants (section
written "BCS 1a" or "BCS - 5a", credits "3 (2 1)" or "3(2,1)", LAB or
Lab); the parser accepts all of them. Rows with no named instructor
(capstone and final-year projects, HUM434, TA labs, hybrid classes) are
kept with a per-course TBA identity. BCS-6B is listed with labs only in
the source because its theory classes are merged with BCS-6A; the dataset
keeps it exactly as printed.

## Verified results

Python reference run (`python3 solver/solve.py`):

- CSP placed 704 of 704 sessions, 0 hard clashes, 130,944 search nodes,
  11.3 s
- GA fitness improved from -836.7 to -784.2 over 40 generations plus local
  search, still 0 clashes
- Teacher-unavailable what-if also verified clash free (edge-case tests)

Browser solver (same algorithms in JS) also places 704 of 704 with
0 clashes, fitness about -824.6 to -756.4 after 30 generations.

## Run it

Python solver:

```bash
python3 solver/solve.py
python3 solver/solve.py --unavailable "Ms. Haseena Kainat:Monday,Tuesday"
```

Web demo:

```bash
cd web && python3 -m http.server 8124
# open http://localhost:8124
```

Tests:

```bash
python3 -m pytest tests/ -q   # or: python3 tests/test_solver.py
```

## UI design references

Five references were researched and compared before building the interface:

1. shadcn/ui dashboard blocks, https://ui.shadcn.com/blocks : app shell,
   KPI cards, chart card, token theming for light and dark mode.
2. Linear, https://linear.app : neutral restraint, one accent, status
   signalling, dense readable typography.
3. Notion Calendar, https://www.notion.com/blog/introducing-notion-calendar :
   calm week grid, soft subject tints, title-first event cells.
4. FullCalendar, https://fullcalendar.io/demos : time gutter, spanning lab
   blocks, room resource views.
5. ClassPro, https://github.com/suduolabs/ClassPro : student-first timetable
   reading and mobile behaviour.

Chosen direction: shadcn dashboard shell plus Notion Calendar soft-tint grid
plus Linear restraint, with FullCalendar grid logic underneath. It won
because it is clean, professional and light-first, keeps one deep green
accent, uses subject colour only inside the grid, and still feels like a
product a department could adopt: KPI cards with animated counters, live
fitness chart, sticky timetable grid, teacher and room views, what-if
controls, dark and light themes, print export, and tasteful motion in every
section (entrance stagger, hover lift, cell cascade, animated progress).

## Future scope

Exam datesheet scheduling with invigilators, teacher workload balancing,
drag-and-drop editing with live clash warnings, room utilization heatmap,
student elective clash checker, change notifications, multi-department
rollout.

## References

Russell, S. and Norvig, P., Artificial Intelligence: A Modern Approach
(CSP and local search chapters). Goldberg, D. E., Genetic Algorithms in
Search, Optimization, and Machine Learning.
