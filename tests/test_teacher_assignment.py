"""Teacher assignment tests: expertise, workload cap, multiple courses,
manual override, impossible cases with reasons, empty data.
Run: python3 tests/test_teacher_assignment.py  (also pytest compatible)"""
import sys
from pathlib import Path

ROOT = Path(__file__).parent.parent
sys.path.insert(0, str(ROOT / "solver"))
from teacher_assignment import (  # noqa: E402
    Offering, Teacher, assign_teachers, expertise_matches, validate)


def teachers():
    return [
        Teacher("t1", "Ayesha Khan", ["CSC262", "artificial"], 9),
        Teacher("t2", "Bilal Ahmed", ["CSC"], 12),
        Teacher("t3", "Chen Wei", ["MTH"], 6),
    ]


def offerings():
    return [
        Offering("o1", "CSC262", "Artificial Intelligence", "BCS-4B", 3),
        Offering("o2", "CSC262", "Artificial Intelligence", "BAI-5", 3),
        Offering("o3", "CSC316", "Advanced Database Systems", "BCS-4B", 3),
        Offering("o4", "MTH262", "Statistics and Probability", "BCS-4B", 3),
        Offering("o5", "CSC232", "Information Security", "BCS-4B", 3),
    ]


def test_expertise_matching():
    t = teachers()
    assert expertise_matches(t[0], offerings()[0])       # exact code
    assert expertise_matches(t[1], offerings()[2])       # CSC prefix
    assert not expertise_matches(t[2], offerings()[0])   # MTH vs CSC262
    assert expertise_matches(t[2], offerings()[3])


def test_assigns_all_within_workload():
    result = assign_teachers(teachers(), offerings())
    assert result["complete"], result["unassigned"]
    caps = {t.id: t.max_credits for t in teachers()}
    assert all(load <= caps[tid] for tid, load in result["loads"].items())
    # Statistics can only go to the MTH teacher.
    assert result["assignments"]["o4"] == "t3"


def test_teacher_takes_multiple_courses_and_sections():
    result = assign_teachers(teachers(), offerings())
    per_teacher = {}
    for teacher_id in result["assignments"].values():
        per_teacher[teacher_id] = per_teacher.get(teacher_id, 0) + 1
    assert max(per_teacher.values()) >= 2


def test_manual_override_respected():
    offs = offerings()
    offs[0].teacher_id = "t2"      # Bilal, not the AI specialist
    result = assign_teachers(teachers(), offs)
    assert result["assignments"]["o1"] == "t2"
    assert result["complete"]


def test_impossible_expertise_reports_reason():
    offs = offerings() + [Offering("o6", "PHY101", "Physics", "BCS-1A", 3)]
    result = assign_teachers(teachers(), offs)
    assert not result["complete"]
    assert len(result["unassigned"]) == 1
    assert "expertise" in result["unassigned"][0]["reason"]
    # The rest still got assigned: partial coverage, no crash.
    assert len(result["assignments"]) == 5


def test_overload_cap_blocks_and_explains():
    solo = [Teacher("t1", "Solo Teacher", ["CSC"], 3)]
    offs = [Offering("o1", "CSC101", "Intro", "BCS-1A", 3),
            Offering("o2", "CSC103", "Programming", "BCS-1A", 3)]
    result = assign_teachers(solo, offs)
    assert len(result["assignments"]) == 1
    assert "credit-hour limit" in result["unassigned"][0]["reason"]
    assert result["loads"]["t1"] == 3


def test_empty_and_missing_data():
    assert assign_teachers([], [])["complete"]
    result = assign_teachers([], offerings())
    assert len(result["unassigned"]) == 5
    assert "No teachers" in result["unassigned"][0]["reason"]


def test_validate_flags_missing_and_overload():
    offs = offerings()
    problems = validate(teachers(), offs, {})
    assert len(problems) == 5 and "no teacher" in problems[0]
    overloaded = {o.id: "t3" for o in offs}
    problems = validate(teachers(), offs, overloaded)
    assert any("overloaded" in p for p in problems)


if __name__ == "__main__":
    for name, fn in sorted(globals().items()):
        if name.startswith("test_"):
            fn(); print(name, "ok")
