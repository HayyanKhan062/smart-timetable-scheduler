"""Tests for the new AI modules: search, AC-3, KBS, local search,
perceptron and minimax. Run: python3 tests/test_new_modules.py
"""
import sys
from pathlib import Path

ROOT = Path(__file__).parent.parent
sys.path.insert(0, str(ROOT))

from arc_consistency import (ac3, build_subset_csp, is_arc_consistent,
                             lcv_order, subset_backtracking)
from csp_solver import count_clashes
from knowledge_base import KnowledgeBase, build_fact_base, timetable_rules
from local_search import hill_climbing, simulated_annealing
from minimax import run_minimax_demo
from perceptron import FEATURE_NAMES, Perceptron, move_features
from rules_engine import build_sessions
from search_algorithms import (RelocationProblem, a_star_search,
                               breadth_first_search, build_occupancy,
                               uniform_cost_search)

LECTURE_ROOMS = ["A", "B", "C"]
LAB_ROOMS = ["CL-1"]


def small_timetable():
    courses = []
    for i in range(6):
        courses.append(dict(section="BCS-4B", program="BCS",
                            code=f"CSC10{i}", title=f"Course {i}",
                            teacher=f"Teacher {i % 3}", kind="theory",
                            sessions=1))
    sessions = build_sessions(courses)
    assignment = {s.id: (i % 3, i, LECTURE_ROOMS[i % 3])
                  for i, s in enumerate(sessions)}
    return sessions, assignment


def test_search_algorithms_agree_on_optimal_cost():
    sessions, assignment = small_timetable()
    session = sessions[0]
    occupancy = build_occupancy(sessions, assignment,
                                exclude_id=session.id)
    problem = RelocationProblem(session, (0, 0, "A"), (2, 2, "B"),
                                LECTURE_ROOMS, occupancy)
    ucs = uniform_cost_search(problem)
    astar_m = a_star_search(problem, "manhattan")
    astar_e = a_star_search(problem, "euclidean")
    bfs = breadth_first_search(problem)
    assert ucs["path_cost"] == astar_m["path_cost"] == astar_e["path_cost"]
    assert bfs["path_length"] <= ucs["path_length"]
    assert problem.h_manhattan(problem.start) <= ucs["path_cost"]
    assert problem.h_euclidean(problem.start) <= ucs["path_cost"]
    assert astar_m["nodes_expanded"] <= ucs["nodes_expanded"]


def test_ac3_prunes_and_subset_solves():
    sessions, assignment = small_timetable()
    subset, domains, neighbours = build_subset_csp(
        sessions, assignment, LECTURE_ROOMS, LAB_ROOMS, pinned=1)
    pruned, stats = ac3(subset, domains, neighbours)
    assert stats["values_pruned"] > 0
    assert not stats["domain_wipeout"]
    assert is_arc_consistent(subset, pruned, neighbours)
    free = next(s for s in subset if len(pruned[s.id]) > 1)
    ordered = lcv_order(free, pruned[free.id], subset, pruned, neighbours)
    counts = [count for _value, count in ordered]
    assert counts == sorted(counts)
    for strategy in ("mrv", "mrv_degree", "degree"):
        solution, result = subset_backtracking(subset, pruned, neighbours,
                                               strategy=strategy)
        assert result["solved"] and len(solution) == len(subset)


def test_knowledge_base_forward_and_backward():
    sessions, assignment = small_timetable()
    kb = build_fact_base(sessions, assignment, LECTURE_ROOMS, LAB_ROOMS,
                         only_section="BCS-4B")
    stats = kb.forward_chain()
    assert stats["facts_derived"] > 0
    assert any(f[0] == "feasible" for f in kb.facts)

    fresh = build_fact_base(sessions, assignment, LECTURE_ROOMS, LAB_ROOMS)
    # Session 0 sits Mon period 0 room A, so that slot is not feasible
    # for session 1, but a free morning slot is preferred.
    proved, _trace = fresh.prove(("feasible", 1, 0, 0, "A"))
    assert not proved
    proved, trace = fresh.prove(("preferred", 1, 4, 1, "B"))
    assert proved
    assert any("circular goal skipped" in line for line in trace)


def test_knowledge_base_conflict_resolution():
    kb = KnowledgeBase(timetable_rules())
    kb.tell(("kind", 1, "theory"))
    kb.tell(("slot", 0, 1))
    kb.tell(("morning", 1))
    kb.tell(("teacher_of", 1, "Teacher X"))
    kb.tell(("teacher_day_load", "Teacher X", 0, 4))
    kb.tell(("overloaded", 4))
    kb.forward_chain()
    assert len(kb.conflicts) >= 1
    assert ("verdict", 1, 0, 1, "reject") in kb.facts
    assert ("verdict", 1, 0, 1, "accept") not in kb.facts


def test_local_search_keeps_clash_free():
    sessions, assignment = small_timetable()
    for search in (hill_climbing, simulated_annealing):
        result, stats = search(sessions, assignment, LECTURE_ROOMS,
                               LAB_ROOMS, iterations=200)
        assert count_clashes(sessions, result) == 0
        assert stats["final_fitness"] >= stats["start_fitness"]


def test_perceptron_learns_simple_pattern():
    data = [([1.0, 0.0], 1), ([0.9, 0.1], 1),
            ([0.0, 1.0], -1), ([0.1, 0.9], -1)] * 10
    model = Perceptron(2)
    model.train(list(data))
    assert model.accuracy(data) == 1.0
    sessions, assignment = small_timetable()
    features = move_features(sessions[0], assignment[0], (3, 2, "B"),
                             sessions, assignment)
    assert len(features) == len(FEATURE_NAMES)


def test_minimax_pruning_same_value_fewer_nodes():
    sessions, assignment = small_timetable()
    result = run_minimax_demo(sessions, assignment, LECTURE_ROOMS,
                              LAB_ROOMS)
    assert result["plain"]["value"] == result["pruned"]["value"]
    assert result["pruned"]["nodes"] <= result["plain"]["nodes"]


if __name__ == "__main__":
    test_search_algorithms_agree_on_optimal_cost()
    print("search ok")
    test_ac3_prunes_and_subset_solves()
    print("ac3 ok")
    test_knowledge_base_forward_and_backward()
    print("knowledge base ok")
    test_knowledge_base_conflict_resolution()
    print("conflict resolution ok")
    test_local_search_keeps_clash_free()
    print("local search ok")
    test_perceptron_learns_simple_pattern()
    print("perceptron ok")
    test_minimax_pruning_same_value_fewer_nodes()
    print("minimax ok")
