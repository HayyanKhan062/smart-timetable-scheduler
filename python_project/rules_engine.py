# Knowledge based rules engine.
import re

_TEACHER_ALIASES = {"hilal jaan": "hilal jan"}

def canonical_teacher(name):
    text = re.sub(r"\s+", " ", str(name or "").strip())
    text = re.sub(r"^[\d\s\(\),]+", "", text)
    key = re.sub(r"^(mr|ms|mrs|miss|dr|prof)\.?\s+", "", text, flags=re.IGNORECASE).lower()
    if not re.search(r"[a-z]", key):
        return "TBA"
    key = _TEACHER_ALIASES.get(key, key)
    if not key:
        return "TBA"
    return key.title()

class Session:
    # One weekly class meeting of a course.
    def __init__(self, id, section, program, code, title, teacher, kind):
        self.id = id
        self.section = section
        self.program = program
        self.code = code
        self.title = title
        self.teacher = teacher
        self.kind = kind
        self.duration = 1
        self.room_type = "lecture"
        self.prerequisites = []

    @property
    def label(self):
        return f"{self.section} {self.code} ({self.kind})"

def build_sessions(courses):
    sessions = []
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
        teacher_name = canonical_teacher(course.get("teacher"))
        if teacher_name == "TBA":
            code = str(course.get("code") or "GEN000").strip()
            teacher_name = f"TBA ({section} {code})"
        for _ in range(count):
            s = Session( id=next_id, section=section,
                program=str(course.get("program") or section.split("-")[0]).strip(),
                code=str(course.get("code") or "GEN000").strip(),
                title=str(course.get("title") or "Untitled course").strip(),
                teacher=teacher_name,
                kind=kind,
            )
            next_id += 1
            infer(s)
            sessions.append(s)
    return sessions

def infer(session):
    # Forward chaining: check simple rules and note what they require.
    if session.kind == "lab":
        session.duration = 2
        session.room_type = "lab"
        session.prerequisites.append(
            ("R1-lab-room", "requires a computer lab room, not a lecture room"))
        session.prerequisites.append( ("R2-lab-duration",
             "occupies one 3-hour block (2 consecutive periods, same day)"))
    else:
        session.duration = 1
        session.room_type = "lecture"
        session.prerequisites.append( ("R3-theory-room", "requires a lecture room"))
        session.prerequisites.append(
            ("R4-theory-duration", "occupies one 90-minute period"))
    session.prerequisites.append( ("R5-teacher-single-booking",
         f"teacher {session.teacher} cannot teach two sessions in the same period"))
    session.prerequisites.append( ("R6-section-single-booking",
         f"section {session.section} cannot attend two sessions in the same period"))
    session.prerequisites.append( ("R7-room-single-booking",
         "a room cannot host two sessions in the same period"))
    if session.kind == "theory":
        session.prerequisites.append(
            ("R8-same-course-spread",
             f"repeat lectures of {session.code} for {session.section} "
             "should fall on different days"))
    return session

def explain(session):
    lines = [f"{session.label} taught by {session.teacher}:"]
    for rule, fact in session.prerequisites:
        lines.append(f"  [{rule}] {fact}")
    return "\n".join(lines)
