# Smart University Timetable Scheduler, Python only version.
import csv
import json
import sys
import time
from pathlib import Path

from arc_consistency import (ac3, build_subset_csp, is_arc_consistent,
                             lcv_order, subset_backtracking)
from data_memory import memory_report
from graph_database import run_graph_demo
from regression import run_regression_demo
from csp_solver import TimetableCSP, count_clashes, course_day_violations
from genetic_optimizer import GeneticOptimizer, fitness
from knowledge_base import build_fact_base
from local_search import hill_climbing, simulated_annealing
from minimax import run_minimax_demo
from perceptron import run_perceptron_demo
from rules_engine import build_sessions, explain
from search_algorithms import DAY_NAMES, run_search_comparison
from teacher_assignment import Offering, Teacher, assign_teachers

ROOT = Path(__file__).parent
GA_GENERATIONS = 25

def load_data():
    data = json.loads((ROOT / "data" / "department.json").read_text())
    sessions = build_sessions(data["courses"])
    return data, sessions

def read_number(text):
    try:
        return int(text.strip())
    except (ValueError, AttributeError):
        return None

def slot_text(slot):
    day, start, room = slot
    return f"{DAY_NAMES[day]} period {start} room {room}"

def step_load_and_rules(ctx):
    data, sessions = ctx["data"], ctx["sessions"]
    teachers = {s.teacher for s in sessions}
    print("STEP 1: PYTHON DATA, MEMORY AND RULES (Lab 01, 02)")
    print(f"Sections: {len(data['sections'])}, course rows: "
          f"{len(data['courses'])}, weekly sessions: {len(sessions)}")
    print(f"Lecture rooms: {len(data['lecture_rooms'])}, lab rooms: "
          f"{len(data['lab_rooms'])}, teachers in sessions: {len(teachers)}")
    print("Forward chaining fires production rules on session facts and")
    print("derives scheduling prerequisites. Two examples:")
    theory = next(s for s in sessions if s.kind == "theory")
    lab = next(s for s in sessions if s.kind == "lab")
    print(explain(theory))
    print(explain(lab))
    total_facts = sum(len(s.prerequisites) for s in sessions)
    print(f"Derived prerequisite facts for all sessions: {total_facts}")
    mem = memory_report(data, sessions)
    print("Lab 01/02 data structures and memory: lists hold courses and")
    print("sessions, dicts hold indexes, sets hold teachers and sections,")
    print("tuples hold (day, period, room) slots.")
    print(f"Dataset size in memory: {mem['data_kb']:.1f} KB, section index: "
          f"{mem['index_kb']:.1f} KB, tracemalloc current: "
          f"{mem['traced_current_kb']:.1f} KB, peak: "
          f"{mem['traced_peak_kb']:.1f} KB")

    # Teacher assignment search on the BCS-4B offerings: expertise is the
    # set of course codes each teacher already teaches in the dataset.
    expertise = {}
    for course in data["courses"]:
        expertise.setdefault(course["teacher"], set()).add(course["code"])
    teachers_list = [Teacher(id=name, name=name, expertise=sorted(codes), max_credits=12)
                     for name, codes in expertise.items()]
    offerings = []
    for i, course in enumerate(data["courses"]):
        if course["section"] == "BCS-4B":
            offerings.append(Offering(
                id=str(i), code=course["code"], title=course["title"],
                section=course["section"],
                credits=1 if course["kind"] == "lab" else 3,
                kind=course["kind"]))
    result = assign_teachers(teachers_list, offerings)
    print(f"Teacher assignment search (BCS-4B, {len(offerings)} offerings): "
          f"assigned {len(result['assignments'])}, unassigned "
          f"{len(result['unassigned'])}, search nodes "
          f"{result['search_nodes']}, complete: {result['complete']}")
    print()

def step_ac3(ctx):
    print("STEP 3: CSP ARC CONSISTENCY (Lab 11) (AC-3), LCV AND DEGREE HEURISTIC")
    print("Subset CSP: re-schedule section BCS-4B while the other sections")
    print("stay fixed. Variables are its sessions, domains are legal")
    print("(day, start, room) values, constraints are no teacher, section")
    print("or room overlap and repeat lectures on different days.")
    print("Six sessions are pinned to their solved slot (already announced).")
    subset, domains, neighbours = build_subset_csp( ctx["sessions"], ctx["csp_assignment"],
        ctx["data"]["lecture_rooms"], ctx["data"]["lab_rooms"])
    before = {sid: len(values) for sid, values in domains.items()}
    pruned_domains, stats = ac3(subset, domains, neighbours)
    after = {sid: len(values) for sid, values in pruned_domains.items()}
    print(f"Variables: {len(subset)}, total domain values before AC-3: "
          f"{sum(before.values())}, after AC-3: {sum(after.values())}")
    print(f"AC-3 arcs processed: {stats['arcs_processed']}, values pruned: "
          f"{stats['values_pruned']}, domain wipeout: "
          f"{stats['domain_wipeout']}")
    print(f"Domains verified arc consistent: "
          f"{is_arc_consistent(subset, pruned_domains, neighbours)}")
    sample = max(subset, key=lambda s: before[s.id] - after[s.id])
    print(f"Biggest pruning: {sample.label} domain {before[sample.id]} "
          f"-> {after[sample.id]} values")

    free = [s for s in subset if after[s.id] > 1]
    if free:
        session = free[0]
        ordered = lcv_order(session, pruned_domains[session.id], subset,
                            pruned_domains, neighbours)
        print(f"LCV ordering for {session.label}: least constraining value "
              f"{slot_text(ordered[0][0])} eliminates {ordered[0][1]} "
              f"neighbour values, most constraining eliminates "
              f"{ordered[-1][1]} neighbour values")

    print("Backtracking with forward checking and LCV on the subset,")
    print("comparing variable ordering strategies:")
    print(f"{'Strategy':<16}{'Solved':<9}{'Nodes':<9}{'Backtracks':<13}"
          f"{'Time (s)':<10}")
    for strategy, label in [("mrv", "MRV only"), ("mrv_degree", "MRV + degree"),
                            ("degree", "Degree only")]:
        _solution, result = subset_backtracking(
            subset, pruned_domains, neighbours, strategy=strategy)
        print(f"{label:<16}{str(result['solved']):<9}{result['nodes']:<9}"
              f"{result['backtracks']:<13}{result['seconds']:<10}")
    print()

def step_csp(ctx):
    print("STEP 2: FULL CSP SOLVE (Lab 11) (backtracking, MRV, forward checking)")
    csp = TimetableCSP(ctx["sessions"], ctx["data"]["lecture_rooms"],
                       ctx["data"]["lab_rooms"])
    assignment, stats = csp.solve()
    if assignment is None:
        print("CSP failed:", stats.get("reason"))
        raise SystemExit(1)
    ctx["csp_assignment"] = assignment
    ctx["assignment"] = assignment
    clashes = count_clashes(ctx["sessions"], assignment)
    violations = course_day_violations(ctx["sessions"], assignment)
    score, _breakdown = fitness(ctx["sessions"], assignment)
    print(f"Sessions placed: {stats['placed']}/{len(ctx['sessions'])}, "
          f"clashes: {clashes}, same-course same-day violations: "
          f"{violations}")
    print(f"Search nodes: {stats['nodes']}, backtracks/restarts: "
          f"{stats['backtracks']}, time: {stats['seconds']} s")
    print(f"Initial fitness: {score:.2f}")
    print()

def step_ga(ctx):
    print(f"STEP 4: GENETIC ALGORITHM (Lab 09) ({GA_GENERATIONS} generations for "
          f"demo runtime)")
    print("Tournament selection, section-block crossover with clash repair,")
    print("mutation and elitism. Fitness penalises section and teacher")
    print("gaps, late classes, room spread and uneven day loads.")
    ga = GeneticOptimizer(ctx["sessions"], ctx["data"]["lecture_rooms"],
                          ctx["data"]["lab_rooms"])
    best, stats = ga.evolve(ctx["csp_assignment"], generations=GA_GENERATIONS)
    ctx["assignment"] = best
    print(f"Population: {stats['population']}, generations: "
          f"{stats['generations']}, time: {stats['seconds']} s")
    print(f"Fitness: {stats['initial_fitness']} -> "
          f"{stats['final_fitness']}, clashes: {stats['clashes']}, "
          f"hill-climbing polish moves inside GA: "
          f"{stats['local_search_moves']}")
    print(f"Fitness breakdown: {stats['breakdown']}")
    print()

def step_local_search(ctx):
    print("STEP 5: LOCAL SEARCH (Lab 07), HILL CLIMBING VS SIMULATED ANNEALING")
    base = ctx["assignment"]
    hc_assignment, hc = hill_climbing(ctx["sessions"], base, ctx["data"]["lecture_rooms"],
                                      ctx["data"]["lab_rooms"],
                                      iterations=1200)
    sa_assignment, sa = simulated_annealing(
        ctx["sessions"], base, ctx["data"]["lecture_rooms"],
        ctx["data"]["lab_rooms"], iterations=1200)
    print(f"{'Algorithm':<24}{'Iterations':<12}{'Accepted':<11}"
          f"{'Fitness before':<16}{'Fitness after':<15}{'Clashes':<9}"
          f"{'Time (s)':<9}")
    for row in (hc, sa):
        print(f"{row['algorithm']:<24}{row['iterations']:<12}"
              f"{row['accepted']:<11}{row['start_fitness']:<16}"
              f"{row['final_fitness']:<15}{row['clashes']:<9}"
              f"{row['seconds']:<9}")
    print(f"Simulated annealing accepted {sa['accepted_worse']} worse moves "
          f"while cooling from 2.0 to 0.05 (probability exp(delta/T)).")
    if hc["final_fitness"] >= sa["final_fitness"]:
        ctx["assignment"] = hc_assignment
        print("Keeping the hill climbing result for the next steps.")
    else:
        ctx["assignment"] = sa_assignment
        print("Keeping the simulated annealing result for the next steps.")
    print()

def step_search(ctx):
    print("STEP 6: SEARCH ALGORITHMS (Lab 03, 04, 05, 06) ON A RELOCATION PROBLEM")
    print("State: (day, period, room) of one session. Actions: move to a")
    print("neighbouring day or period, or change room. Goal test: reach")
    print("the target slot. Path cost: entering a slot costs 1 plus 2 per")
    print("conflict in that slot plus 1 for the last period, so crowded")
    print("slots are expensive. UCS uses a priority queue on g(n), A*")
    print("uses f(n) = g(n) + h(n) with Manhattan and Euclidean h, both")
    print("admissible because every action costs at least 1.")
    result = run_search_comparison(ctx["sessions"], ctx["assignment"],
                                   ctx["data"]["lecture_rooms"])
    session = result["session"]
    print(f"Relocating {session.label} taught by {session.teacher}")
    print(f"Initial state: {slot_text(result['start'])}")
    print(f"Goal state: {slot_text(result['goal'])} (conflicts there: "
          f"{result['goal_conflicts']})")
    print(f"{'Algorithm':<16}{'Nodes expanded':<16}{'Path length':<13}"
          f"{'Path cost':<11}{'Time (s)':<10}")
    for row in result["results"]:
        print(f"{row['algorithm']:<16}{row['nodes_expanded']:<16}"
              f"{row['path_length']:<13}{row['path_cost']:<11}"
              f"{row['seconds']:<10}")
    print()

def step_knowledge_base(ctx):
    print("STEP 7: KNOWLEDGE-BASED SYSTEM (Horn clauses)")
    sessions, assignment = ctx["sessions"], ctx["assignment"]
    print("Forward chaining: firing queue runs the Horn clauses to")
    print("deductive closure over BCS-4B session facts plus busy facts")
    print("from the whole solved timetable.")
    kb = build_fact_base(sessions, assignment, ctx["data"]["lecture_rooms"],
                         ctx["data"]["lab_rooms"], only_section="BCS-4B")
    stats = kb.forward_chain()
    feasible = [f for f in kb.facts if f[0] == "feasible"]
    print(f"Rule firings: {stats['rule_firings']}, facts derived: "
          f"{stats['facts_derived']}, total facts in closure: "
          f"{stats['total_facts']}, feasible slots derived: {len(feasible)}")
    print(f"Conflicts resolved by priority then specificity: "
          f"{stats['conflicts_resolved']}")
    if kb.conflicts:
        example = kb.conflicts[0]
        print(f"Example conflict on verdict{example['key'][1:]}: kept "
              f"{example['kept'][-1]} from rule {example['kept_rule']}, "
              f"dropped {example['dropped'][-1]} from rule "
              f"{example['dropped_rule']} ({example['reason']})")

    print("Backward chaining on a fresh fact base (no derived facts),")
    print("with a visited-goal set preventing circular reasoning:")
    fresh = build_fact_base(sessions, assignment, ctx["data"]["lecture_rooms"],
                            ctx["data"]["lab_rooms"])
    by_id = {s.id: s for s in sessions}
    # True query: scan for a theory session with a free morning slot.
    busy_teacher = set()
    busy_section = set()
    busy_room = set()
    for sid, (day, start, room) in assignment.items():
        s = by_id[sid]
        for k in range(s.duration):
            busy_teacher.add((s.teacher, day, start + k))
            busy_section.add((s.section, day, start + k))
            busy_room.add((room, day, start + k))
    true_query = None
    for s in sessions:
        if s.kind != "theory":
            continue
        for day in range(6):
            for period in range(3):
                if (s.teacher, day, period) in busy_teacher:
                    continue
                if (s.section, day, period) in busy_section:
                    continue
                for room in ctx["data"]["lecture_rooms"]:
                    if (room, day, period) not in busy_room:
                        true_query = (s, day, period, room)
                        break
                if true_query:
                    break
            if true_query:
                break
        if true_query:
            break
    if true_query is not None:
        s, day, period, room = true_query
        print(f"Query 1 (should be true): preferred({s.label}, "
              f"{slot_text((day, period, room))})")
        proved, trace = fresh.prove(("preferred", s.id, day, period, room))
        for line in trace:
            print("  " + line)
        print(f"Result: {proved}")
    # False query: the session's own current slot is busy for its section
    # and teacher, so feasible must fail there for a second copy. Use a
    # slot where the room is busy with another session instead: take any
    # occupied slot and ask for a different session in the same room.
    occupied = None
    for sid, (day, period, room) in sorted(assignment.items()):
        if by_id[sid].kind == "theory" and period < 3:
            occupied = (sid, day, period, room)
            break
    sid, day, period, room = occupied
    other = next(s for s in sessions if s.kind == "theory" and s.id != sid
                 and s.section != by_id[sid].section)
    print(f"Query 2 (should be false): feasible({other.label}, "
          f"{slot_text((day, period, room))}), room already occupied by "
          f"{by_id[sid].label}")
    proved, trace = fresh.prove(("feasible", other.id, day, period, room))
    for line in trace:
        print("  " + line)
    print(f"Result: {proved}")
    print()

def step_perceptron(ctx):
    print("STEP 8: CLASSIFICATION, PERCEPTRON (Lab 13)")
    print("Labels come from really applying sampled clash-free moves and")
    print("checking fitness. The dataset is balanced improving/other.")
    result = run_perceptron_demo(ctx["sessions"], ctx["assignment"],
                                 ctx["data"]["lecture_rooms"],
                                 ctx["data"]["lab_rooms"])
    print(f"Examples: {result['examples']} (sampled moves tried: "
          f"{result['attempts']}), train: {result['train_size']}, "
          f"test: {result['test_size']}")
    print(f"Train accuracy: {result['train_accuracy']:.3f}, test accuracy: "
          f"{result['test_accuracy']:.3f}")
    print(f"Confusion matrix on test data: TP {result['tp']}, TN "
          f"{result['tn']}, FP {result['fp']}, FN {result['fn']}")
    print(f"Precision: {result['precision']:.3f}, recall: " f"{result['recall']:.3f}")
    ranked = sorted(result["weights"], key=lambda item: -abs(item[1]))
    print("Strongest learned weights:")
    for name, weight in ranked[:5]:
        print(f"  {name}: {weight:.3f}")
    print("Top 5 fresh moves ranked by the perceptron, checked for real:")
    for move in result["top_moves"]:
        print(f"  {move['session'].label} -> {slot_text(move['target'])}: "
              f"perceptron score {move['perceptron_score']}, real fitness "
              f"change {move['real_fitness_change']}")
    print(f"Of the top 5, {result['top_moves_improving']} really improve " f"fitness.")
    print()

def step_regression(ctx):
    print("STEP 9: REGRESSION, PREDICTING FITNESS CHANGE (Lab 14)")
    print("Linear regression by gradient descent predicts how much a")
    print("move changes fitness, so fresh moves can be ranked by")
    print("predicted gain before really applying them.")
    result = run_regression_demo(ctx["sessions"], ctx["assignment"],
                                 ctx["data"]["lecture_rooms"],
                                 ctx["data"]["lab_rooms"])
    print(f"Examples: {result['examples']}, train: {result['train_size']}, "
          f"test: {result['test_size']}")
    print(f"Test MSE: {result['mse']}, MAE: {result['mae']}, " f"R2: {result['r2']}")
    print("Top 5 fresh moves ranked by predicted gain, checked for real:")
    for move in result["top_moves"]:
        print(f"  {move['session'].label} -> {slot_text(move['target'])}: "
              f"predicted {move['predicted']}, real {move['real']}")
    print()

def step_graph(ctx):
    print("STEP 10: KNOWLEDGE GRAPH DATABASE (Lab 15)")
    print("Teachers, sections, courses, sessions, rooms and slots are")
    print("nodes. Teaches, attends, uses_room and at_slot are edges.")
    print("This is a local graph database in pure Python, same idea as")
    print("Neo4j property graphs and Cypher queries, no server needed.")
    result = run_graph_demo(ctx["sessions"], ctx["assignment"], DAY_NAMES,
                            ctx["data"]["lecture_rooms"])
    print(f"Graph nodes: {result['nodes']}, edges: {result['edges']}")
    print(f"Query: sessions taught by {result['teacher']}: "
          f"{result['teacher_sessions']}")
    print(f"Query: sessions attended by BCS-4B: " f"{result['section_sessions']}")
    print(f"Query: sessions using room {result['room']}: " f"{result['room_sessions']}")
    print("Shortest path teacher to room: " + " -> ".join(result["path"]))
    print(f"Reasoning query: free lecture rooms Monday period 0: "
          f"{result['free_room_count']} rooms, for example "
          f"{', '.join(result['free_rooms_monday_p0'])}")
    print()

def step_minimax(ctx):
    print("STEP 11: MINIMAX WITH ALPHA-BETA PRUNING (Lab 10)")
    print("Disruption (teacher unavailable or room closed for a day)")
    print("minimises fitness minus 30 per unplaced session. The")
    print("department repair move maximises it. Depth is 3 plies:")
    print("disruption, repair, disruption.")
    result = run_minimax_demo(ctx["sessions"], ctx["assignment"],
                              ctx["data"]["lecture_rooms"],
                              ctx["data"]["lab_rooms"])
    print(f"Score before any disruption: {result['base_score']}")
    for label, row in [("Plain minimax", result["plain"]),
                       ("Alpha-beta", result["pruned"])]:
        disruption = row["disruption"]
        repair = row["repair"]
        print(f"{label}: value {row['value']}, nodes visited "
              f"{row['nodes']}, worst disruption: {disruption['name']} "
              f"({len(disruption['session_ids'])} sessions displaced)")
        if repair is not None:
            print(f"  Best repair: place {repair['session'].label} at "
                  f"{slot_text(repair['target'])}, value after repair and "
                  f"second disruption: {row['repair_value']}")
    print()

def step_summary(ctx):
    print("STEP 12: FINAL SUMMARY")
    assignment = ctx["assignment"]
    clashes = count_clashes(ctx["sessions"], assignment)
    score, breakdown = fitness(ctx["sessions"], assignment)
    print(f"Final timetable: {len(assignment)}/{len(ctx['sessions'])} "
          f"sessions placed, clashes: {clashes}, fitness: {score:.2f}")
    print(f"Breakdown: {breakdown}")
    rows = [ ("Lab 01 Python basics", "Whole project, Step 1"),
        ("Lab 02 data structures and memory", "Step 1 memory report"),
        ("Lab 03 DFS", "Step 6"),
        ("Lab 04 BFS and UCS", "Step 6"),
        ("Lab 05 Greedy Best-First", "Step 6"),
        ("Lab 06 A* search", "Step 6"),
        ("Lab 07 hill climbing, simulated annealing", "Step 5"),
        ("Lab 09 genetic algorithm", "Step 4"),
        ("Lab 10 minimax, alpha-beta", "Step 11"),
        ("Lab 11 CSP, AC-3, MRV, LCV", "Steps 2 and 3"),
        ("Lab 12 Google Colab notebook", "Notebook file in project"),
        ("Lab 13 classification", "Step 8 perceptron"),
        ("Lab 14 regression", "Step 9 linear regression"),
        ("Lab 15 graph database reasoning", "Step 10 knowledge graph"),
        ("Horn clauses, forward/backward chaining", "Steps 1 and 7"),
    ]
    print(f"{'Concept':<44}{'Where shown':<28}")
    for concept, where in rows:
        print(f"{concept:<44}{where:<28}")

def run_demo():
    started = time.time()
    data, sessions = load_data()
    ctx = {"data": data, "sessions": sessions}
    print("Smart University Timetable Scheduler: full demo")
    print("Muhammad Hayyan Khan, SP25-BCS-062 and Muhammad Awais, "
          "SP25-BCS-110, CSC262 AI lab")
    print()
    step_load_and_rules(ctx)
    step_csp(ctx)
    step_ac3(ctx)
    step_ga(ctx)
    step_local_search(ctx)
    step_search(ctx)
    step_knowledge_base(ctx)
    step_perceptron(ctx)
    step_regression(ctx)
    step_graph(ctx)
    step_minimax(ctx)
    step_summary(ctx)
    print(f"Total demo time: {time.time() - started:.1f} s")

PERIOD_TIMES = ["08:30", "10:00", "11:30", "13:00", "14:30", "16:00"]
DAY_FULL = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday"]

def time_range(session, start):
    def to_minutes(value):
        hour, minute = value.split(":")
        return int(hour) * 60 + int(minute)

    begin = to_minutes(PERIOD_TIMES[start])
    end = begin + 90 * session.duration
    return (f"{begin // 60:02d}:{begin % 60:02d}-" f"{end // 60:02d}:{end % 60:02d}")

def generate_timetable(ctx, force=False):
    if "assignment" in ctx and not force:
        return True
    print(f"Generating timetable for {len(ctx['data']['sections'])} "
          "sections, please wait...")
    csp = TimetableCSP(ctx["sessions"], ctx["data"]["lecture_rooms"],
                       ctx["data"]["lab_rooms"])
    assignment, stats = csp.solve()
    if assignment is None:
        print("Could not generate timetable:", stats.get("reason"))
        return False
    ctx["csp_assignment"] = assignment
    ctx["assignment"] = assignment
    clashes = count_clashes(ctx["sessions"], assignment)
    print(f"Done. {stats['placed']} classes placed, {clashes} clashes, "
          f"took {stats['seconds']} seconds.")
    return True

def print_timetable(ctx, title, sessions, show_section=False):
    print()
    print(title)
    print("-" * len(title))
    if not sessions:
        print("No classes found.")
        return
    by_day = {}
    for session in sessions:
        day, start, room = ctx["assignment"][session.id]
        by_day.setdefault(day, []).append((start, session, room))
    for day in range(6):
        print(DAY_FULL[day])
        rows = sorted(by_day.get(day, []), key=lambda row: row[0])
        if not rows:
            print("  No classes")
            continue
        for start, session, room in rows:
            course = f"{session.code} {session.title}"
            if session.kind == "lab":
                course += " (Lab)"
            who = session.section if show_section else session.teacher
            print(f"  {time_range(session, start)}  {course:<52} " f"{who:<24} Room {room}")
    print()

def choose_from_matches(matches, label):
    if not matches:
        print(f"No {label} found with that name.")
        return None
    if len(matches) == 1:
        return matches[0]
    if len(matches) > 20:
        print(f"Too many matches ({len(matches)}). " "Please enter a more specific name.")
        return None
    for i, name in enumerate(matches, 1):
        print(f"  {i}. {name}")
    choice = read_number(input("Enter number: "))
    if choice is not None and 1 <= choice <= len(matches):
        return matches[choice - 1]
    print("Invalid choice.")
    return None

def clean_section(text):
    section = text.strip().upper()
    for mark in (" ", "_", ".", "\t"):
        section = section.replace(mark, "-")
    while "--" in section:
        section = section.replace("--", "-")
    return section

def view_section(ctx):
    section = clean_section(input("Enter section, for example BCS-4B: "))
    sessions = [s for s in ctx["sessions"] if s.section.upper() == section]
    if not sessions:
        print("Section not found. Examples: BCS-4B, BSE-2A, BAI-3")
        return
    print_timetable(ctx, f"Timetable for {section}", sessions)

def view_teacher(ctx):
    name = input("Enter teacher name: ").strip().lower()
    if not name:
        print("Please enter a teacher name.")
        return
    teachers = sorted({s.teacher for s in ctx["sessions"]})
    matches = [t for t in teachers if name in t.lower()]
    teacher = choose_from_matches(matches, "teacher")
    if teacher:
        sessions = [s for s in ctx["sessions"] if s.teacher == teacher]
        print_timetable(ctx, f"Timetable for {teacher}", sessions, show_section=True)

def view_room(ctx):
    room = input("Enter room, for example 107 or CL-9: ").strip().upper()
    room = room.replace(" ", "-").replace("_", "-")
    if not room:
        print("Please enter a room.")
        return
    rooms = ctx["data"]["lecture_rooms"] + ctx["data"]["lab_rooms"]
    matches = [r for r in rooms if r.upper() == room]
    if not matches:
        matches = [r for r in rooms if room in r.upper()]
    room = choose_from_matches(matches, "room")
    if room:
        sessions = [s for s in ctx["sessions"] if ctx["assignment"][s.id][2] == room]
        print_timetable(ctx, f"Timetable for Room {room}", sessions, show_section=True)

def check_clashes(ctx):
    clashes = count_clashes(ctx["sessions"], ctx["assignment"])
    same_day = course_day_violations(ctx["sessions"], ctx["assignment"])
    print()
    print(f"Classes placed: {len(ctx['assignment'])} of " f"{len(ctx['sessions'])}")
    print(f"Teacher, section and room clashes: {clashes}")
    print(f"Same course repeated on same day: {same_day}")
    if clashes == 0 and same_day == 0:
        print("Timetable is clash free.")
    print()

def find_free_room(ctx):
    print("  1. Find free rooms at a time")
    print("  2. Find free times for a section")
    sub = input("Enter choice: ").strip()
    if sub == "2":
        section = clean_section(input("Enter section, for example BCS-4B: "))
        busy = {}
        found = False
        for session in ctx["sessions"]:
            if session.section.upper() != section:
                continue
            found = True
            day, start, _room = ctx["assignment"][session.id]
            for k in range(session.duration):
                busy.setdefault(day, set()).add(start + k)
        if not found:
            print("Section not found.")
            return
        print()
        print(f"Free times for {section}")
        for day in range(6):
            free = [PERIOD_TIMES[p] for p in range(6) if p not in busy.get(day, set())]
            print(f"  {DAY_FULL[day]:<10} "
                  f"{', '.join(free) if free else 'No free time'}")
        print()
        return
    if sub != "1":
        print("Invalid choice.")
        return
    print("Days: 1 Monday, 2 Tuesday, 3 Wednesday, 4 Thursday, " "5 Friday, 6 Saturday")
    day_text = input("Enter day number: ").strip()
    print("Times: " + ", ".join( f"{i + 1} {time}" for i, time in enumerate(PERIOD_TIMES)))
    time_text = input("Enter time number: ").strip()
    day_number = read_number(day_text)
    time_number = read_number(time_text)
    if day_number is None or not 1 <= day_number <= 6:
        print("Invalid day.")
        return
    if time_number is None or not 1 <= time_number <= 6:
        print("Invalid time.")
        return
    kind = input("Room type: lecture, lab or any: ").strip().lower()
    if kind not in ("lecture", "lab", "any", ""):
        print("Please enter lecture, lab or any.")
        return
    day = day_number - 1
    period = time_number - 1
    busy = set()
    for session in ctx["sessions"]:
        s_day, start, room = ctx["assignment"][session.id]
        if s_day == day and start <= period < start + session.duration:
            busy.add(room)
    rooms = []
    if kind in ("lecture", "any", ""):
        rooms += ctx["data"]["lecture_rooms"]
    if kind in ("lab", "any", ""):
        rooms += ctx["data"]["lab_rooms"]
    if not rooms:
        print("Please enter lecture, lab or any.")
        return
    free = [room for room in rooms if room not in busy]
    print()
    print(f"Free rooms on {DAY_FULL[day]} at {PERIOD_TIMES[period]}: " f"{len(free)}")
    print(", ".join(free) if free else "No free room at this time.")
    print()

def improve_timetable(ctx):
    before = fitness(ctx["sessions"], ctx["assignment"])[0]
    print("Improving timetable, please wait...")
    print("This reduces gaps and late classes. Clashes stay zero.")
    ga = GeneticOptimizer(ctx["sessions"], ctx["data"]["lecture_rooms"],
                          ctx["data"]["lab_rooms"])
    best, solve_stats = ga.evolve(ctx["assignment"], generations=10)
    best, _sa = simulated_annealing( ctx["sessions"], best, ctx["data"]["lecture_rooms"],
        ctx["data"]["lab_rooms"], iterations=600)
    after = fitness(ctx["sessions"], best)[0]
    if after >= before:
        ctx["assignment"] = best
    print(f"Timetable score: {before:.1f} to {max(before, after):.1f} "
          f"(higher is better)")
    print(f"Clashes: {count_clashes(ctx['sessions'], ctx['assignment'])}")
    print()

def teacher_unavailable(ctx):
    name = input("Enter teacher name: ").strip().lower()
    if not name:
        print("Please enter a teacher name.")
        return
    teachers = sorted({s.teacher for s in ctx["sessions"]})
    matches = [t for t in teachers if name in t.lower()]
    teacher = choose_from_matches(matches, "teacher")
    if not teacher:
        return
    print("Days: 1 Monday, 2 Tuesday, 3 Wednesday, 4 Thursday, " "5 Friday, 6 Saturday")
    day_text = input("Unavailable on day number: ").strip()
    day_number = read_number(day_text)
    if day_number is None or not 1 <= day_number <= 6:
        print("Invalid day.")
        return
    day = day_number - 1
    print("Times: 0 All day, " + ", ".join(
        f"{i + 1} {time}" for i, time in enumerate(PERIOD_TIMES)))
    time_text = input("Unavailable at time number: ").strip()
    time_number = read_number(time_text)
    if time_number is None or not 0 <= time_number <= 6:
        print("Invalid time.")
        return
    blocked = set(range(6)) if time_number == 0 else {time_number - 1}
    affected = []
    for session in ctx["sessions"]:
        if session.teacher != teacher:
            continue
        s_day, start, _room = ctx["assignment"][session.id]
        periods = set(range(start, start + session.duration))
        if s_day == day and periods & blocked:
            affected.append(session)
    if not affected:
        print(f"{teacher} has no class at that time. Nothing to move.")
        return
    print(f"{len(affected)} class(es) need a new time:")
    assignment = dict(ctx["assignment"])
    moved = []
    for session in affected:
        old_day, old_start, old_room = assignment[session.id]
        rooms = (ctx["data"]["lab_rooms"] if session.room_type == "lab"
                 else ctx["data"]["lecture_rooms"])
        starts = [0, 2, 4] if session.duration == 2 else list(range(6))
        options = []
        for new_day in range(6):
            for start in starts:
                periods = set(range(start, start + session.duration))
                if new_day == day and periods & blocked:
                    continue
                for room in rooms:
                    trial = dict(assignment)
                    trial[session.id] = (new_day, start, room)
                    if count_clashes(ctx["sessions"], trial) == 0 and \
                            course_day_violations(ctx["sessions"], trial) == 0:
                        distance = (abs(new_day - old_day) * 10 + abs(start - old_start))
                        options.append((distance, new_day, start, room))
        if not options:
            print(f"  Could not move {session.label}. Timetable unchanged.")
            return
        _distance, new_day, start, room = min(options)
        assignment[session.id] = (new_day, start, room)
        moved.append((session, (old_day, old_start, old_room), (new_day, start, room)))
    ctx["assignment"] = assignment
    for session, old, new in moved:
        print(f"  {session.section} {session.code} {session.title}")
        print(f"    {DAY_FULL[old[0]]} {time_range(session, old[1])} "
              f"Room {old[2]}  ->  {DAY_FULL[new[0]]} "
              f"{time_range(session, new[1])} Room {new[2]}")
    print(f"Done. Clashes: {count_clashes(ctx['sessions'], assignment)}")
    print()

def add_course(ctx):
    print("Add a new course. Press Enter to cancel at section.")
    section = clean_section(input("Section, for example BCS-4B: "))
    if not section:
        return
    if not any(ch.isalnum() for ch in section):
        print("Course not added. Please enter a valid section.")
        return
    code = input("Course code, for example CSC999: ").strip().upper()
    title = input("Course title: ").strip()
    teacher = input("Teacher name: ").strip()
    kind = input("Type: theory or lab: ").strip().lower().strip(".")
    if kind in ("t", "lec", "lecture"):
        kind = "theory"
    if kind == "l":
        kind = "lab"
    count_text = input("Classes per week: ").strip()
    count = read_number(count_text)
    if not code or not title or not teacher or kind not in ("theory", "lab"):
        print("Course not added. Please fill every field correctly.")
        return
    if count is None or not 1 <= count <= 4:
        print("Course not added. Classes per week must be 1 to 4.")
        return
    for course in ctx["data"]["courses"]:
        if course["section"] == section and course["code"] == code \
                and course["kind"] == kind:
            print("Course not added. This course already exists " "for this section.")
            return
    if section not in ctx["data"]["sections"]:
        answer = input(f"{section} is a new section. Add it? (y/n): ")
        if answer.strip().lower() != "y":
            print("Course not added.")
            return
    section_periods = sum(s.duration for s in ctx["sessions"] if s.section == section)
    new_periods = count * (2 if kind == "lab" else 1)
    if section_periods + new_periods > 36:
        print("Course not added. This section has no free periods " "left in the week.")
        return
    old_data = json.loads(json.dumps(ctx["data"]))
    old_sessions = ctx["sessions"]
    old_assignment = ctx.get("assignment")
    program = section.split("-")[0]
    ctx["data"]["courses"].append({ "section": section, "program": program, "code": code,
        "title": title, "teacher": teacher, "kind": kind,
        "sessions": count})
    if section not in ctx["data"]["sections"]:
        ctx["data"]["sections"].append(section)
    ctx["sessions"] = build_sessions(ctx["data"]["courses"])
    ctx.pop("assignment", None)
    ctx.pop("csp_assignment", None)
    print(f"Added {code} for {section}. Making new timetable...")
    if generate_timetable(ctx, force=True):
        sessions = [s for s in ctx["sessions"] if s.section == section and s.code == code]
        print_timetable(ctx, f"New class: {code} {title}", sessions)
    else:
        ctx["data"] = old_data
        ctx["sessions"] = old_sessions
        if old_assignment is not None:
            ctx["assignment"] = old_assignment
            ctx["csp_assignment"] = old_assignment
        print("Old timetable restored.")

def export_csv(ctx):
    path = ROOT / "timetable.csv"
    rows = []
    for session in ctx["sessions"]:
        day, start, room = ctx["assignment"][session.id]
        rows.append([session.section, session.code, session.title,
                     session.teacher, session.kind, DAY_FULL[day],
                     time_range(session, start), room])
    rows.sort(key=lambda row: (row[0], DAY_FULL.index(row[5]), row[6]))
    try:
        with path.open("w", newline="", encoding="utf-8") as file:
            writer = csv.writer(file)
            writer.writerow(["Section", "Code", "Course", "Teacher",
                             "Type", "Day", "Time", "Room"])
            writer.writerows(rows)
    except OSError as error:
        print("Could not save CSV:", error)
        print()
        return
    print(f"Saved {len(rows)} classes to {path}")
    print()

def project_details(ctx):
    print()
    print("Smart University Timetable Scheduler")
    print("Muhammad Hayyan Khan, SP25-BCS-062 and Muhammad Awais, " "SP25-BCS-110, BCS-4B")
    print("This app makes a clash free weekly timetable for the whole")
    print(f"Computer Science department: {len(ctx['data']['sections'])} "
          f"sections and {len(ctx['sessions'])} classes.")
    print("Generate makes the timetable, Improve makes it better, and")
    print("the view options show it by section, teacher or room.")
    print("Full technical details are in CONCEPT_MAP.md and the report.")
    print()

def menu():
    data, sessions = load_data()
    ctx = {"data": data, "sessions": sessions}
    actions = { "2": view_section, "3": view_teacher, "4": view_room, "5": check_clashes,
        "6": find_free_room,
        "7": improve_timetable,
        "8": teacher_unavailable,
        "9": add_course,
        "10": export_csv,
        "11": project_details,
    }
    while True:
        print("========================================")
        print("Smart University Timetable Scheduler")
        print("========================================")
        print("  1. Generate Timetable (CSP Backtracking + MRV + "
              "Forward Checking: TimetableCSP.solve)")
        print("  2. View Section Timetable (Data Structures: " "view_section)")
        print("  3. View Teacher Timetable (Knowledge Graph Query: " "view_teacher)")
        print("  4. View Room Timetable (Knowledge Graph Query: " "view_room)")
        print("  5. Check Clashes (Constraint Checking: count_clashes)")
        print("  6. Find Free Room or Free Time (Graph Reasoning: " "find_free_room)")
        print("  7. Improve Timetable (Genetic Algorithm + Simulated "
              "Annealing: GeneticOptimizer.evolve)")
        print("  8. Teacher Unavailable - Reschedule Classes "
              "(Heuristic Search: teacher_unavailable)")
        print("  9. Add New Course (Forward Chaining Rules + CSP: " "add_course)")
        print("  10. Export Timetable to CSV (Data Export: export_csv)")
        print("  11. Project Details (Concept Map: project_details)")
        print("  0. Exit")
        try:
            choice = input("Enter choice: ").strip()
        except (EOFError, KeyboardInterrupt):
            print()
            break
        number = read_number(choice)
        if number is not None:
            choice = str(number)
        if choice == "0":
            print("Goodbye.")
            break
        if choice not in actions and choice != "1":
            print("Invalid choice. Enter a number from 0 to 11.")
            continue
        try:
            if choice == "1":
                generate_timetable(ctx, force=True)
                continue
            if choice != "11" and not generate_timetable(ctx):
                continue
            actions[choice](ctx)
        except (EOFError, KeyboardInterrupt):
            print()
            break

if __name__ == "__main__":
    try:
        if "--demo" in sys.argv:
            run_demo()
        elif len(sys.argv) > 1:
            print("Usage: python3 main.py [--demo]")
        else:
            menu()
    except (EOFError, KeyboardInterrupt):
        print()
