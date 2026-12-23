# Lab 11 application: teacher assignment by CSP backtracking search.
import re

class Teacher:
    def __init__(self, id, name, expertise=None, max_credits=12, unavailable_days=None):
        self.id = id
        self.name = name
        self.expertise = expertise or []
        self.max_credits = max_credits
        self.unavailable_days = unavailable_days or []

class Offering:
    # One course section that needs a teacher.
    def __init__(self, id, code, title, section, credits=3, kind="theory", teacher_id=None):
        self.id = id
        self.code = code
        self.title = title
        self.section = section
        self.credits = credits
        self.kind = kind
        self.teacher_id = teacher_id

def normalise(text):
    return re.sub(r"[^a-z0-9]", "", str(text or "").lower())

def expertise_matches(teacher, offering):
    code = normalise(offering.code)
    title_words = {normalise(w) for w in re.split(r"\W+", offering.title or "")}
    for entry in teacher.expertise or []:
        token = normalise(entry)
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
    loads = {t.id: 0.0 for t in teachers}
    by_id = {o.id: o for o in offerings}
    for offering_id, teacher_id in assignments.items():
        offering = by_id.get(offering_id)
        if offering is not None and teacher_id in loads:
            loads[teacher_id] += float(offering.credits or 0)
    return loads

def unassigned_reason(teachers, offering, loads):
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

def assign_teachers(teachers, offerings, respect_existing=True, node_budget=20000):
    teachers = list(teachers or [])
    offerings = list(offerings or [])
    by_teacher = {t.id: t for t in teachers}

    assignments = {}
    if respect_existing:
        for offering in offerings:
            if offering.teacher_id in by_teacher:
                assignments[offering.id] = offering.teacher_id

    pending = [o for o in offerings if o.id not in assignments]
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
                   "reason": unassigned_reason(teachers, o, loads)}
                  for o in offerings if o.id not in assignments]
    return {"assignments": assignments, "unassigned": unassigned,
            "loads": loads, "complete": not unassigned,
            "search_nodes": nodes[0]}

def validate(teachers, offerings, assignments=None):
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
            problems.append( f"{offering.code} ({offering.section}) has no teacher. "
                f"Assign one manually or run auto-assign.")
        elif not expertise_matches(by_teacher[teacher_id], offering):
            problems.append( f"{by_teacher[teacher_id].name} is assigned to "
                f"{offering.code} ({offering.section}) but their expertise "
                f"does not list it.")
    for teacher in teachers:
        if loads[teacher.id] > float(teacher.max_credits):
            problems.append( f"{teacher.name} is overloaded: {loads[teacher.id]:g} credit "
                f"hours assigned, limit is {teacher.max_credits:g}.")
    return problems
