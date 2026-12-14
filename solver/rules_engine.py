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
from dataclasses import dataclass, field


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
    """Expand course rows into weekly sessions and run inference on each."""
    sessions: list[Session] = []
    next_id = 0
    for course in courses:
        for _ in range(course["sessions"]):
            s = Session(
                id=next_id, section=course["section"], program=course["program"],
                code=course["code"], title=course["title"],
                teacher=course["teacher"], kind=course["kind"],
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
