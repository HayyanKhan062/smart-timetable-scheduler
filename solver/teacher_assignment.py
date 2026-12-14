"""Teacher assignment: which teacher teaches which course offering.

Runs before timetable scheduling. An offering is one course in one
section (for example CSC262 in BCS-4B). A teacher may take many
offerings, across different courses and sections; the binding limit is
total credit hours, not the number of courses.

Model
-----
Variables: one per unassigned offering.
Domain: teachers whose expertise matches the offering.
Hard constraints: expertise match, and a teacher's assigned credit
hours never exceed their maximum load.
Soft goal: balanced load, so no teacher is overloaded while another
sits idle.

Search is backtracking with most-constrained-variable ordering
(offerings with the fewest eligible teachers first) and least-loaded
value ordering, which keeps loads balanced. If a complete assignment
is impossible, a greedy pass assigns as many offerings as possible and
reports a plain reason for every offering left unassigned, instead of
failing silently.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field


@dataclass
class Teacher:
    id: str
    name: str
    expertise: list = field(default_factory=list)   # codes, prefixes, keywords
    max_credits: float = 12
    unavailable_days: list = field(default_factory=list)


@dataclass
class Offering:
    id: str
    code: str
    title: str
    section: str
    credits: float = 3
    kind: str = "theory"                            # "theory" or "lab"
    teacher_id: str | None = None                   # manual override


def _norm(text):
    return re.sub(r"[^a-z0-9]", "", str(text or "").lower())


def expertise_matches(teacher, offering):
    """True when any expertise entry matches the offering.

    An entry matches when it equals the course code (CSC262), is a code
    prefix of at least three letters (CSC matches every CSC course), or
    appears as a word in the course title (database, networks).
    """
    code = _norm(offering.code)
    title_words = {_norm(w) for w in re.split(r"\W+", offering.title or "")}
    for entry in teacher.expertise or []:
        token = _norm(entry)
        if not token:
            continue
        if token == code:
            return True
        if len(token) >= 3 and token.isalpha() and code.startswith(token):
            return True
        if token in title_words:
            return True
    return False


def eligible_teachers(teachers, offering):
    return [t for t in teachers if expertise_matches(t, offering)]


def workload(teachers, offerings, assignments):
    """Credit-hour load per teacher id, counting manual overrides."""
    loads = {t.id: 0.0 for t in teachers}
    by_id = {o.id: o for o in offerings}
    for offering_id, teacher_id in assignments.items():
        offering = by_id.get(offering_id)
        if offering is not None and teacher_id in loads:
            loads[teacher_id] += float(offering.credits or 0)
    return loads


def _reason(teachers, offering, loads):
    eligible = eligible_teachers(teachers, offering)
    if not teachers:
        return "No teachers exist in the dataset yet."
    if not eligible:
        return (f"No teacher has expertise matching {offering.code} "
                f"({offering.title}). Add the code, its prefix, or a title "
                f"keyword to a teacher's expertise.")
    return (f"Every eligible teacher is at their credit-hour limit: " +
            ", ".join(f"{t.name} {loads[t.id]:g}/{t.max_credits:g}"
                      for t in eligible) + ".")


def assign_teachers(teachers, offerings, respect_existing=True,
                    node_budget=20000):
    """Assign teachers to offerings.

    Returns a dict with:
      assignments: {offering_id: teacher_id} including manual overrides
      unassigned:  [{offering_id, code, section, reason}]
      loads:       {teacher_id: credit hours}
      complete:    True when every offering has a teacher
    """
    teachers = list(teachers or [])
    offerings = list(offerings or [])
    by_teacher = {t.id: t for t in teachers}

    assignments = {}
    if respect_existing:
        for offering in offerings:
            if offering.teacher_id in by_teacher:
                assignments[offering.id] = offering.teacher_id

    pending = [o for o in offerings if o.id not in assignments]
    # Most constrained first: fewest eligible teachers, then heaviest.
    pending.sort(key=lambda o: (len(eligible_teachers(teachers, o)),
                                -float(o.credits or 0)))
    loads = workload(teachers, offerings, assignments)
    nodes = [0]

    def search(index):
        if index == len(pending):
            return True
        nodes[0] += 1
        if nodes[0] > node_budget:
            return False
        offering = pending[index]
        candidates = [t for t in eligible_teachers(teachers, offering)
                      if loads[t.id] + float(offering.credits or 0)
                      <= float(t.max_credits)]
        # Least loaded first keeps the final load balanced.
        candidates.sort(key=lambda t: (loads[t.id] / max(float(t.max_credits), 1),
                                       loads[t.id]))
        for teacher in candidates:
            assignments[offering.id] = teacher.id
            loads[teacher.id] += float(offering.credits or 0)
            if search(index + 1):
                return True
            del assignments[offering.id]
            loads[teacher.id] -= float(offering.credits or 0)
        return False

    complete = search(0)
    if not complete:
        # Greedy maximum coverage: keep manual overrides, assign what fits,
        # and explain the rest. Never hang, never crash on odd data.
        assignments = {oid: tid for oid, tid in assignments.items()
                       if any(o.id == oid and o.teacher_id == tid
                              for o in offerings)} if respect_existing else {}
        loads = workload(teachers, offerings, assignments)
        for offering in pending:
            candidates = [t for t in eligible_teachers(teachers, offering)
                          if loads[t.id] + float(offering.credits or 0)
                          <= float(t.max_credits)]
            if not candidates:
                continue
            teacher = min(candidates,
                          key=lambda t: loads[t.id] / max(float(t.max_credits), 1))
            assignments[offering.id] = teacher.id
            loads[teacher.id] += float(offering.credits or 0)

    loads = workload(teachers, offerings, assignments)
    unassigned = [{"offering_id": o.id, "code": o.code, "section": o.section,
                   "reason": _reason(teachers, o, loads)}
                  for o in offerings if o.id not in assignments]
    return {"assignments": assignments, "unassigned": unassigned,
            "loads": loads, "complete": not unassigned,
            "search_nodes": nodes[0]}


def validate(teachers, offerings, assignments=None):
    """Plain-language problems: missing teacher, overload, bad expertise."""
    teachers = list(teachers or [])
    offerings = list(offerings or [])
    if assignments is None:
        assignments = {o.id: o.teacher_id for o in offerings if o.teacher_id}
    by_teacher = {t.id: t for t in teachers}
    loads = workload(teachers, offerings, assignments)
    problems = []
    for offering in offerings:
        teacher_id = assignments.get(offering.id)
        if not teacher_id or teacher_id not in by_teacher:
            problems.append(
                f"{offering.code} ({offering.section}) has no teacher. "
                f"Assign one manually or run auto-assign.")
        elif not expertise_matches(by_teacher[teacher_id], offering):
            problems.append(
                f"{by_teacher[teacher_id].name} is assigned to "
                f"{offering.code} ({offering.section}) but their expertise "
                f"does not list it.")
    for teacher in teachers:
        if loads[teacher.id] > float(teacher.max_credits):
            problems.append(
                f"{teacher.name} is overloaded: {loads[teacher.id]:g} credit "
                f"hours assigned, limit is {teacher.max_credits:g}.")
    return problems
