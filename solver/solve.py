"""End-to-end pipeline: Rules Engine -> CSP -> Genetic Algorithm.

Usage: python3 solve.py [--unavailable "Teacher Name:Mon,Tue"]
Writes ../data/solution.json and prints verified statistics.
"""
import argparse
import json
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from rules_engine import build_sessions, explain          # noqa: E402
from csp_solver import TimetableCSP, count_clashes        # noqa: E402
from genetic_optimizer import GeneticOptimizer, fitness   # noqa: E402

ROOT = Path(__file__).parent.parent
DAYS = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday"]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--unavailable", default="",
                        help='e.g. "Ms. Haseena Kainat:Monday,Tuesday"')
    parser.add_argument("--generations", type=int, default=40)
    args = parser.parse_args()

    data = json.loads((ROOT / "data" / "department.json").read_text())
    sessions = build_sessions(data["courses"])
    print(f"sessions={len(sessions)} sections={len(data['sections'])} "
          f"teachers={len(data['teachers'])}")
    print(explain(sessions[0]))

    unavailable = {}
    if args.unavailable:
        name, days = args.unavailable.rsplit(":", 1)
        unavailable[name.strip()] = {
            (DAYS.index(d.strip()), p) for d in days.split(",") for p in range(6)}

    started = time.time()
    csp = TimetableCSP(sessions, data["lecture_rooms"], data["lab_rooms"],
                       unavailable)
    assignment, csp_stats = csp.solve()
    assert assignment is not None, "CSP found no clash-free timetable"
    csp_clashes = count_clashes(sessions, assignment)
    csp_fitness, _ = fitness(sessions, assignment)
    print(f"CSP: placed={csp_stats['placed']} clashes={csp_clashes} "
          f"fitness={csp_fitness:.2f} nodes={csp_stats['nodes']} "
          f"backtracks={csp_stats['backtracks']} time={csp_stats['seconds']}s")

    ga = GeneticOptimizer(sessions, data["lecture_rooms"], data["lab_rooms"],
                          unavailable)
    best, ga_stats = ga.evolve(assignment, generations=args.generations)
    print(f"GA: fitness {ga_stats['initial_fitness']} -> "
          f"{ga_stats['final_fitness']} clashes={ga_stats['clashes']} "
          f"local_moves={ga_stats['local_search_moves']} "
          f"time={ga_stats['seconds']}s")
    print("breakdown:", ga_stats["breakdown"])
    print(f"total time {time.time() - started:.2f}s")

    by_id = {s.id: s for s in sessions}
    output = {
        "stats": {"sessions": len(sessions), "sections": len(data["sections"]),
                  "teachers": len(data["teachers"]),
                  "csp": csp_stats, "csp_clashes": csp_clashes,
                  "ga": ga_stats},
        "timetable": [
            {"section": by_id[sid].section, "program": by_id[sid].program,
             "code": by_id[sid].code, "title": by_id[sid].title,
             "teacher": by_id[sid].teacher, "kind": by_id[sid].kind,
             "day": DAYS[day], "period": start,
             "duration": by_id[sid].duration, "room": room}
            for sid, (day, start, room) in sorted(best.items())
        ],
    }
    (ROOT / "data" / "solution.json").write_text(json.dumps(output, indent=1))
    print("wrote data/solution.json")


if __name__ == "__main__":
    main()
