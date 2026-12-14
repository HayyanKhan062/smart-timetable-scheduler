"""Solver verification: clash-free at department scale, GA improves fitness.
Run: python3 tests/test_solver.py  (also pytest compatible)"""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).parent.parent
sys.path.insert(0, str(ROOT / "solver"))
from rules_engine import build_sessions          # noqa: E402
from csp_solver import TimetableCSP, count_clashes  # noqa: E402
from genetic_optimizer import GeneticOptimizer, fitness  # noqa: E402

DATA = json.loads((ROOT / "data" / "department.json").read_text())


def test_dataset_scale():
    assert len(DATA["sections"]) >= 30
    assert {s.split("-")[0] for s in DATA["sections"]} == \
        {"BCS", "BSE", "BAI", "BDS", "BCT"}


def test_csp_clash_free():
    sessions = build_sessions(DATA["courses"])
    csp = TimetableCSP(sessions, DATA["lecture_rooms"], DATA["lab_rooms"])
    assignment, stats = csp.solve()
    assert assignment is not None
    assert len(assignment) == len(sessions)
    assert count_clashes(sessions, assignment) == 0


def test_ga_improves_and_stays_clash_free():
    sessions = build_sessions(DATA["courses"])
    csp = TimetableCSP(sessions, DATA["lecture_rooms"], DATA["lab_rooms"])
    assignment, _ = csp.solve()
    before = fitness(sessions, assignment)[0]
    ga = GeneticOptimizer(sessions, DATA["lecture_rooms"], DATA["lab_rooms"])
    best, stats = ga.evolve(assignment, generations=15)
    assert stats["clashes"] == 0
    assert fitness(sessions, best)[0] >= before


if __name__ == "__main__":
    test_dataset_scale(); print("dataset scale ok")
    test_csp_clash_free(); print("csp clash free ok")
    test_ga_improves_and_stays_clash_free(); print("ga ok")
