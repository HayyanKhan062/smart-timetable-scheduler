# Timetable assignment as a CSP.
import random
import time

DAYS = 6
PERIODS = 6

class TimetableCSP:
    def __init__(self, sessions, lecture_rooms, lab_rooms, unavailable=None):
        self.sessions = sessions
        self.lecture_rooms = lecture_rooms
        self.lab_rooms = lab_rooms
        self.unavailable = unavailable or {}
        self.nodes = 0
        self.backtracks = 0

    def domain(self, s):
        rooms = self.lab_rooms if s.room_type == "lab" else self.lecture_rooms
        starts = range(0, PERIODS - s.duration + 1, s.duration) \
            if s.duration == 2 else range(PERIODS)
        for day in range(DAYS):
            for start in starts:
                if self.teacher_blocked(s, day, start):
                    continue
                for room in rooms:
                    yield (day, start, room)

    def teacher_blocked(self, s, day, start):
        blocked = self.unavailable.get(s.teacher, set())
        return any((day, start + k) in blocked for k in range(s.duration))

    def preflight(self):
        if not self.sessions:
            return None
        if any(s.room_type == "lab" for s in self.sessions) \
                and not self.lab_rooms:
            return "Lab sessions exist but no lab rooms are available."
        if any(s.room_type != "lab" for s in self.sessions) \
                and not self.lecture_rooms:
            return "Theory sessions exist but no lecture rooms are available."
        total_slots = DAYS * PERIODS
        teacher_load, section_load = {}, {}
        lab_periods = theory_periods = 0
        for s in self.sessions:
            teacher_load[s.teacher] = teacher_load.get(s.teacher, 0) + s.duration
            section_load[s.section] = section_load.get(s.section, 0) + s.duration
            if s.room_type == "lab":
                lab_periods += s.duration
            else:
                theory_periods += s.duration
            if not any(True for _ in self.domain(s)):
                return (f"No legal slot for {s.label}: teacher {s.teacher} "
                        f"is unavailable in every period.")
        for teacher, load in teacher_load.items():
            free = total_slots - len(self.unavailable.get(teacher, set()))
            if load > free:
                return (f"{teacher} needs {load} periods but only {free} "
                        f"are available.")
        for section, load in section_load.items():
            if load > total_slots:
                return (f"Section {section} needs {load} periods, more "
                        f"than the {total_slots} in a week.")
        if lab_periods > len(self.lab_rooms) * total_slots:
            return "Lab demand exceeds total lab room capacity."
        if theory_periods > len(self.lecture_rooms) * total_slots:
            return "Theory demand exceeds total lecture room capacity."
        return None

    def solve(self, seed=42, time_limit=120):
        rng = random.Random(seed)
        started = time.time()
        self.nodes = self.backtracks = 0
        reason = self.preflight()
        if reason:
            stats = self.solve_stats(started, 0)
            stats["reason"] = reason
            return None, stats
        assignment = {}
        teacher_busy, section_busy, room_busy = set(), set(), set()
        course_days = {}

        teacher_load = {}
        for s in self.sessions:
            teacher_load[s.teacher] = teacher_load.get(s.teacher, 0) + s.duration
        order = sorted(self.sessions, key=lambda s: (-s.duration, -teacher_load[s.teacher],
                                      rng.random()))
        domains = {}
        for s in order:
            values = list(self.domain(s))
            values.sort(key=lambda v: (v[1], rng.random()))
            domains[s.id] = values

        def consistent(s, day, start, room):
            for k in range(s.duration):
                p = start + k
                if (s.teacher, day, p) in teacher_busy:
                    return False
                if (s.section, day, p) in section_busy:
                    return False
                if (room, day, p) in room_busy:
                    return False
            if s.kind == "theory":
                used = course_days.get((s.section, s.code), set())
                if day in used:
                    return False
            return True

        def place(s, day, start, room):
            assignment[s.id] = (day, start, room)
            for k in range(s.duration):
                p = start + k
                teacher_busy.add((s.teacher, day, p))
                section_busy.add((s.section, day, p))
                room_busy.add((room, day, p))
            if s.kind == "theory":
                course_days.setdefault((s.section, s.code), set()).add(day)

        def unplace(s, day, start, room):
            del assignment[s.id]
            for k in range(s.duration):
                p = start + k
                teacher_busy.discard((s.teacher, day, p))
                section_busy.discard((s.section, day, p))
                room_busy.discard((room, day, p))
            if s.kind == "theory":
                course_days[(s.section, s.code)].discard(day)

        remaining = list(order)
        stack = []

        def select_mrv():
            best, best_count = None, None
            for s in remaining[:40]:
                count = 0
                for (d, st, r) in domains[s.id]:
                    if consistent(s, d, st, r):
                        count += 1
                        if best_count is not None and count >= best_count:
                            break
                if best_count is None or count < best_count:
                    best, best_count = s, count
                    if count == 0:
                        break
            return best

        while remaining:
            if time.time() - started > time_limit:
                stats = self.solve_stats(started, len(assignment))
                stats["reason"] = "Search time limit reached."
                return None, stats
            s = select_mrv()
            placed = False
            for (d, st, r) in domains[s.id]:
                self.nodes += 1
                if consistent(s, d, st, r):
                    place(s, d, st, r)
                    remaining.remove(s)
                    stack.append((s, (d, st, r)))
                    placed = True
                    break
            if placed:
                continue
            self.backtracks += 1
            if self.backtracks > 200:
                stats = self.solve_stats(started, len(assignment))
                stats["reason"] = ("Constraints appear unsatisfiable: "
                                   "search exhausted its restart budget.")
                return None, stats
            for _ in range(min(25, len(stack))):
                s_old, (d, st, r) = stack.pop()
                unplace(s_old, d, st, r)
                remaining.insert(0, s_old)
                rng.shuffle(domains[s_old.id])
                domains[s_old.id].sort(key=lambda v: v[1])

        return assignment, self.solve_stats(started, len(assignment))

    def solve_stats(self, started, placed):
        return {"nodes": self.nodes, "backtracks": self.backtracks,
                "placed": placed, "seconds": round(time.time() - started, 3)}

def count_clashes(sessions, assignment):
    by_id = {s.id: s for s in sessions}
    seen_teacher, seen_section, seen_room = {}, {}, {}
    clashes = 0
    for sid, (day, start, room) in assignment.items():
        s = by_id[sid]
        for k in range(s.duration):
            p = start + k
            for seen, key in ((seen_teacher, (s.teacher, day, p)),
                              (seen_section, (s.section, day, p)),
                              (seen_room, (room, day, p))):
                if key in seen:
                    clashes += 1
                seen[key] = sid
    return clashes

def course_day_violations(sessions, assignment):
    by_id = {s.id: s for s in sessions}
    seen = {}
    violations = 0
    for sid, (day, _start, _room) in assignment.items():
        s = by_id[sid]
        if s.kind != "theory":
            continue
        key = (s.section, s.code, day)
        if key in seen:
            violations += 1
        seen[key] = sid
    return violations
