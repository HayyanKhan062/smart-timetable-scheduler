"""Edge cases: impossible constraints, empty/small data, duplicate teacher
name variants, GA hard-rule preservation, determinism.
Run: python3 tests/test_edge_cases.py  (also pytest compatible)"""
import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).parent.parent
sys.path.insert(0, str(ROOT / "solver"))
from rules_engine import build_sessions, canonical_teacher          # noqa: E402
from csp_solver import (TimetableCSP, count_clashes,                 # noqa: E402
                        course_day_violations)
from genetic_optimizer import GeneticOptimizer                       # noqa: E402

DATA = json.loads((ROOT / "data" / "department.json").read_text())
ALL_SLOTS = {(d, p) for d in range(6) for p in range(6)}


def course(**kw):
    base = dict(section="BCS-1A", program="BCS", code="CSC101",
                title="Intro", teacher="Dr. Test", kind="theory", sessions=2)
    base.update(kw)
    return base


def test_teacher_name_variants_are_one_person():
    assert canonical_teacher("Ms. Haseena Kainat") == \
        canonical_teacher("Haseena Kainat")
    assert canonical_teacher("Hilal Jaan") == canonical_teacher("Ms. Hilal Jan")
    assert canonical_teacher(None) == "TBA"
    # Title variants in the raw list collapse to fewer canonical people.
    # (Session teacher count is higher because unnamed capstone/hybrid
    # rows get per-course TBA identities by design.)
    assert len({canonical_teacher(t) for t in DATA["teachers"]}) < \
        len(DATA["teachers"])


def test_credit_hour_fragments_are_not_teacher_names():
    assert canonical_teacher("1 (0 1) Dr. Zainab Sadiq") == "Zainab Sadiq"
    assert canonical_teacher("(0 0)") == "TBA"
    sessions = build_sessions([course(teacher="(0 0)"),
                               course(section="BCS-1B", teacher="(0 0)")])
    # Unknown teachers are per-course identities, never one shared TBA.
    assert sessions[0].teacher != sessions[2].teacher


def test_missing_and_hybrid_fields_do_not_crash():
    sessions = build_sessions([
        course(teacher=None), course(kind="hybrid"),
        course(sessions=0), course(sessions="x"), {}])
    assert sessions and all(s.teacher for s in sessions)
    assert all(s.kind in ("theory", "lab") for s in sessions)


def test_empty_dataset():
    assert build_sessions([]) == []
    assignment, _ = TimetableCSP([], ["R1"], ["L1"]).solve()
    assert assignment == {}
    best, stats = GeneticOptimizer([], ["R1"], ["L1"]).evolve({}, generations=2)
    assert best == {} and stats["clashes"] == 0


def test_impossible_teacher_unavailable_fails_fast_with_reason():
    sessions = build_sessions(DATA["courses"])
    started = time.time()
    assignment, stats = TimetableCSP(
        sessions, DATA["lecture_rooms"], DATA["lab_rooms"],
        unavailable={"Ali Naqi": ALL_SLOTS}).solve()
    assert assignment is None
    assert "reason" in stats and "Ali Naqi" in stats["reason"]
    assert time.time() - started < 5  # preflight, not search churn


def test_no_rooms_fails_fast():
    sessions = build_sessions([course(kind="lab", sessions=1)])
    assignment, stats = TimetableCSP(sessions, ["R1"], []).solve()
    assert assignment is None and "lab" in stats["reason"].lower()


def test_section_over_capacity_fails_fast():
    courses = [course(code=f"C{i}", teacher=f"T{i}", sessions=1)
               for i in range(40)]  # 40 > 36 weekly periods
    assignment, stats = TimetableCSP(build_sessions(courses),
                                     ["R1"], ["L1"]).solve()
    assert assignment is None and "BCS-1A" in stats["reason"]


def test_small_dataset_solves_clash_free():
    courses = [course(), course(code="CSC102", teacher="Ms. Other"),
               course(code="CSC101", kind="lab", sessions=1)]
    sessions = build_sessions(courses)
    assignment, _ = TimetableCSP(sessions, ["R1", "R2"], ["L1"]).solve()
    assert assignment is not None
    assert count_clashes(sessions, assignment) == 0
    assert course_day_violations(sessions, assignment) == 0


def test_multiple_teachers_unavailable_still_solves():
    sessions = build_sessions(DATA["courses"])
    top = {}
    for s in sessions:
        top[s.teacher] = top.get(s.teacher, 0) + s.duration
    busiest = sorted(top, key=top.get, reverse=True)[:5]
    unavailable = {t: {(d, p) for d in (0, 1) for p in range(6)}
                   for t in busiest}
    assignment, _ = TimetableCSP(sessions, DATA["lecture_rooms"],
                                 DATA["lab_rooms"], unavailable).solve()
    assert assignment is not None
    assert count_clashes(sessions, assignment) == 0
    by_id = {s.id: s for s in sessions}
    for sid, (day, _st, _r) in assignment.items():
        assert not (by_id[sid].teacher in unavailable and day in (0, 1))


def test_ga_preserves_all_hard_rules_including_course_days():
    sessions = build_sessions(DATA["courses"])
    assignment, _ = TimetableCSP(sessions, DATA["lecture_rooms"],
                                 DATA["lab_rooms"]).solve()
    best, stats = GeneticOptimizer(sessions, DATA["lecture_rooms"],
                                   DATA["lab_rooms"]).evolve(
                                       assignment, generations=15)
    assert stats["clashes"] == 0
    assert stats["course_day_violations"] == 0
    assert course_day_violations(sessions, best) == 0


def test_determinism_same_seed_same_result():
    sessions = build_sessions(DATA["courses"])
    a, _ = TimetableCSP(sessions, DATA["lecture_rooms"],
                        DATA["lab_rooms"]).solve(seed=42)
    b, _ = TimetableCSP(sessions, DATA["lecture_rooms"],
                        DATA["lab_rooms"]).solve(seed=42)
    assert a == b


if __name__ == "__main__":
    for name, fn in sorted(dict(globals()).items()):
        if name.startswith("test_"):
            fn(); print(name, "ok")
