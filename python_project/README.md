# Smart University Timetable Scheduler

CSC262 Artificial Intelligence lab project, Python only version.
Muhammad Hayyan Khan, SP25-BCS-062 and Muhammad Awais, SP25-BCS-110,
BCS-4B, COMSATS University Islamabad.
Instructor: Rasool Bukhsh.

The project builds a clash free weekly timetable for the whole Computer
Science department: 50 sections, 450 course rows, 704 weekly sessions,
22 lecture rooms and 12 lab rooms. Every lab manual concept is used on
this real problem, not on a toy example.

## How to run

Only Python 3 is needed. No pip installs, no internet, no extra
libraries. The code uses only the Python standard library and was
tested with Python 3.12.3. Any Python 3.10 or newer should work.

On Arch Linux, unzip and run:

```bash
unzip smart-timetable-scheduler-python.zip
cd python_project
python3 main.py --demo
```

`python3 main.py --demo` runs the full demo of every concept and
prints real numbers (nodes expanded, fitness, accuracy and so on).
It takes about half a minute.

For the interactive menu:

```bash
python3 main.py
```

This opens the timetable app menu in the terminal (it also works in
the VS Code integrated terminal). There is no GUI.

```text
  1. Generate Timetable (CSP Backtracking + MRV + Forward Checking: TimetableCSP.solve)
  2. View Section Timetable (Data Structures: view_section)
  3. View Teacher Timetable (Knowledge Graph Query: view_teacher)
  4. View Room Timetable (Knowledge Graph Query: view_room)
  5. Check Clashes (Constraint Checking: count_clashes)
  6. Find Free Room or Free Time (Graph Reasoning: find_free_room)
  7. Improve Timetable (Genetic Algorithm + Simulated Annealing: GeneticOptimizer.evolve)
  8. Teacher Unavailable - Reschedule Classes (Heuristic Search: teacher_unavailable)
  9. Add New Course (Forward Chaining Rules + CSP: add_course)
  10. Export Timetable to CSV (Data Export: export_csv)
  11. Project Details (Concept Map: project_details)
  0. Exit
```

Choose 1 to generate the department timetable (about 10 seconds).
Then view any section, teacher or room timetable day by day, check
clashes, find a free room or a section's free times, improve the
timetable, mark a teacher unavailable so affected classes move to a
clash free time, add a new course and place it, or export the whole
timetable to `timetable.csv`. The timetable is generated once and
kept in memory, so viewing after that is instant.

To run the tests:

```bash
python3 tests/test_new_modules.py
python3 tests/test_solver.py
python3 tests/test_edge_cases.py
python3 tests/test_teacher_assignment.py
```

The saved output of one full demo run is in `demo_output.txt`.

## How it works

1. `rules_engine.py` is the knowledge based rules engine. Forward
   chaining fires production rules on session facts (theory or lab,
   teacher, section) and derives scheduling prerequisites, for example
   that a lab needs a lab room and one 3 hour block.
2. `csp_solver.py` models the timetable as a CSP. Variables are the
   704 sessions, domains are (day, start period, room) values, and the
   hard constraints are no teacher, section or room double booking,
   correct room type, and repeat lectures on different days. It solves
   with backtracking, MRV variable ordering and forward checking.
3. `arc_consistency.py` runs AC-3, LCV ordering and a degree heuristic
   comparison on a subset CSP: one section re-scheduled while the
   other sections stay fixed.
4. `genetic_optimizer.py` improves the clash free timetable with a
   genetic algorithm: tournament selection, crossover with clash
   repair, mutation and elitism. Fitness penalises gaps, late
   classes, room spread and uneven day loads.
5. `local_search.py` compares hill climbing and simulated annealing.
6. `search_algorithms.py` compares BFS, DFS, UCS, Greedy Best-First
   and A* (Manhattan and Euclidean heuristics) on relocating one
   session to a free target slot with least disruption.
7. `knowledge_base.py` is the Lab 15 knowledge representation rule base with forward
   chaining to deductive closure, backward chaining proof traces,
   conflict resolution and circular reasoning prevention.
8. `perceptron.py` trains a single layer perceptron to predict whether
   a candidate move improves fitness, then ranks fresh moves with it.
9. `minimax.py` plays disruption versus repair with minimax and
   alpha-beta pruning.
10. `teacher_assignment.py` is a Lab 11 CSP application: it assigns teachers
    to course offerings with backtracking under expertise and credit limits.

`main.py` ties everything together as the demo and the menu.
`data/department.json` is the department dataset parsed from the
official Fall 2026 timetable. `CONCEPT_MAP.md` lists where each lab
manual concept is used.

11. `data_memory.py` shows the data structures and memory use of the
    dataset (Lab 01 and Lab 02) with sys.getsizeof and tracemalloc.
12. `regression.py` is linear regression by gradient descent predicting
    fitness change of a move (Lab 14), with MSE, MAE and R2.
13. `graph_database.py` stores the timetable as a knowledge graph of
    teachers, sections, courses, sessions, rooms and slots, and answers
    graph queries (Lab 15), the same idea as Neo4j without a server.

## Google Colab (Lab 12)

`AI_Lab_Project_Colab.ipynb` is the Colab notebook. Upload the project
zip in Colab, open the notebook and run the cells in order. Colab is
optional: the project runs locally with `python3 main.py --demo` and
needs no installation anywhere.

