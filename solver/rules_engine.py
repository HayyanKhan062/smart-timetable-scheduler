"""Subsystem A: Knowledge-Based Timetable Rules Engine.

A small expert system. Facts about a course session (kind, credits, section,
teacher) are matched against production rules with forward chaining. Each
rule that fires adds a scheduling prerequisite (a derived fact) that the CSP
solver then treats as a hard constraint. Every derived fact keeps the name
of the rule that produced it, so the system can explain its decisions in a
viva: this is the classic explanation facility of a knowledge-based system.

Course mapping: CSC262 lab work on knowledge-based systems (Lab 4) applied
to a real department problem (CLO-5, CLO-6).
"""
import re
from dataclasses import dataclass, field

# The official timetable lists some teachers under title variants
# ("Ms. Haseena Kainat" vs "Haseena Kainat"). They are one person, so the
# solver must use one canonical identity or it could double-book them and
# the what-if control would only block half their classes.
_TEACHER_ALIASES = {"hilal jaan": "hilal jan"}


def canonical_teacher(name) -> str:
    """One identity per teacher: strip titles, case and spacing variants."""
    text = re.sub(r"\s+", " ", str(name or "").strip())
    # Credit-hour fragments from the PDF text layer ("1 (0 1) Dr. X",
    # "(0 0)") are not names; strip them before identity matching.
    text = re.sub(r"^[\d\s\(\),]+", "", text)
    key = re.sub(r"^(mr|ms|mrs|miss|dr|prof)\.?\s+", "", text,
                 flags=re.IGNORECASE).lower()
    if not re.search(r"[a-z]", key):
        return "TBA"
    key = _TEACHER_ALIASES.get(key, key)
    if not key:
        return "TBA"
    return key.title()


@dataclass
class Session:
    """One weekly class meeting that must be placed in the timetable."""
    id: int
    section: str
    program: str
    code: str
    title: str
    teacher: str
    kind: str                 # "theory" or "lab"
    duration: int = 1         # in 90-minute periods (lab = 2)
    room_type: str = "lecture"
    prerequisites: list = field(default_factory=list)  # (rule, derived fact)

    @property
    def label(self) -> str:
        return f"{self.section} {self.code} ({self.kind})"


# Production rules: (name, condition, derived fact template).
# Conditions receive the session facts; facts are derived by forward chaining
# in order, exactly like a rule-based expert system shell.
RULES = [
    ("R1-lab-room",
     lambda s: s.kind == "lab",
     "requires a computer lab room, not a lecture room"),
    ("R2-lab-duration",
     lambda s: s.kind == "lab",
     "occupies one 3-hour block (2 consecutive periods, same day)"),
    ("R3-theory-room",
     lambda s: s.kind == "theory",
     "requires a lecture room"),
    ("R4-theory-duration",
     lambda s: s.kind == "theory",
     "occupies one 90-minute period"),
    ("R5-teacher-single-booking",
     lambda s: True,
     "teacher {teacher} cannot teach two sessions in the same period"),
    ("R6-section-single-booking",
     lambda s: True,
     "section {section} cannot attend two sessions in the same period"),
    ("R7-room-single-booking",
     lambda s: True,
     "a room cannot host two sessions in the same period"),
    ("R8-same-course-spread",
     lambda s: s.kind == "theory",
     "repeat lectures of {code} for {section} should fall on different days"),
]


def build_sessions(courses: list[dict]) -> list[Session]:
    """Expand course rows into weekly sessions and run inference on each.

    Defensive against real timetable data: missing teacher becomes TBA,
    unknown/hybrid kinds are treated as theory (hybrid classes still need
    a room slot in this model), non-positive session counts are skipped,
    and teacher title variants collapse to one canonical identity.
    """
    sessions: list[Session] = []
    next_id = 0
    for course in courses or []:
        try:
            count = int(course.get("sessions") or 0)
        except (TypeError, ValueError):
            count = 0
        if count <= 0:
            continue
        section = str(course.get("section") or "UNKNOWN").strip()
        kind = "lab" if str(course.get("kind") or "").lower() == "lab" \
            else "theory"
        for _ in range(count):
            s = Session(
                id=next_id, section=section,
                program=str(course.get("program")
                            or section.split("-")[0]).strip(),
                code=str(course.get("code") or "GEN000").strip(),
                title=str(course.get("title") or "Untitled course").strip(),
                # Unknown teachers get a per-course identity so unrelated
                # online classes are not falsely double-booked as one TBA.
                teacher=(canonical_teacher(course.get("teacher"))
                         if canonical_teacher(course.get("teacher")) != "TBA"
                         else f"TBA ({section} "
                              f"{str(course.get('code') or 'GEN000').strip()})"),
                kind=kind,
            )
            next_id += 1
            infer(s)
            sessions.append(s)
    return sessions


def infer(session: Session) -> Session:
    """Forward chaining: fire every rule whose condition matches the facts."""
    for name, condition, fact in RULES:
        if condition(session):
            session.prerequisites.append(
                (name, fact.format(teacher=session.teacher,
                                   section=session.section, code=session.code)))
    # Derived facts become concrete solver parameters.
    if session.kind == "lab":
        session.duration = 2
        session.room_type = "lab"
    else:
        session.duration = 1
        session.room_type = "lecture"
    return session


def explain(session: Session) -> str:
    lines = [f"{session.label} taught by {session.teacher}:"]
    for rule, fact in session.prerequisites:
        lines.append(f"  [{rule}] {fact}")
    return "\n".join(lines)
