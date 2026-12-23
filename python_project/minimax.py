# Minimax with alpha-beta pruning: disruption versus repair.
import random

from csp_solver import count_clashes
from genetic_optimizer import fitness
from local_search import legal_slots
from search_algorithms import build_occupancy, slot_conflicts

UNPLACED_PENALTY = 30.0

def evaluate(sessions, assignment, total_sessions):
    unplaced = total_sessions - len(assignment)
    score, _breakdown = fitness(sessions, assignment)
    return score - UNPLACED_PENALTY * unplaced \
        - 10 * count_clashes(sessions, assignment)

def find_disruptions(sessions, assignment, limit=6):
    """Real teacher-days and room-days with several sessions to displace."""
    by_id = {s.id: s for s in sessions}
    teacher_day = {}
    room_day = {}
    for sid, (day, _start, room) in assignment.items():
        s = by_id[sid]
        teacher_day.setdefault((s.teacher, day), []).append(sid)
        room_day.setdefault((room, day), []).append(sid)
    options = []
    for (teacher, day), sids in teacher_day.items():
        if len(sids) >= 2:
            options.append((len(sids), f"{teacher} unavailable day {day}", sids))
    for (room, day), sids in room_day.items():
        if len(sids) >= 3:
            options.append((len(sids), f"room {room} closed day {day}", sids))
    options.sort(key=lambda item: -item[0])
    # Keep a mix: the biggest teacher and room disruptions.
    chosen = []
    for _size, name, sids in options:
        if len(chosen) < limit:
            chosen.append({"name": name, "session_ids": list(sids)})
    return chosen

def apply_disruption(assignment, disruption):
    new_assignment = dict(assignment)
    for sid in disruption["session_ids"]:
        new_assignment.pop(sid, None)
    return new_assignment

def findrepairs(sessions, assignment, displaced_ids, lecture_rooms,
                 lab_rooms, limit=8, seed=17):
    """Legal slots that place one displaced session back, clash free."""
    rng = random.Random(seed)
    by_id = {s.id: s for s in sessions}
    repairs = []
    ids = list(displaced_ids)
    rng.shuffle(ids)
    for sid in ids:
        session = by_id[sid]
        occupancy = build_occupancy(sessions, assignment)
        slots = legal_slots(session, lecture_rooms, lab_rooms)
        rng.shuffle(slots)
        found = 0
        for target in slots:
            if slot_conflicts(session, target, occupancy) != 0:
                continue
            if session.kind == "theory":
                clash = False
                for other_id, (day, _st, _r) in assignment.items():
                    other = by_id[other_id]
                    if (other.section == session.section and other.code == session.code
                            and other.kind == "theory"
                            and day == target[0]):
                        clash = True
                        break
                if clash:
                    continue
            repairs.append({"session": session, "target": target})
            found += 1
            if found >= 3:
                break
        if len(repairs) >= limit:
            break
    return repairs[:limit]

class MinimaxGame:
    def __init__(self, sessions, assignment, lecture_rooms, lab_rooms):
        self.sessions = sessions
        self.assignment = assignment
        self.lecture_rooms = lecture_rooms
        self.lab_rooms = lab_rooms
        self.total = len(sessions)
        self.nodes = 0

    def minimax(self, assignment, depth, maximising, alpha, beta, use_pruning):
        """depth counts plies left. Returns the game value."""
        self.nodes += 1
        if depth == 0:
            return evaluate(self.sessions, assignment, self.total)
        if maximising:
            displaced = [s.id for s in self.sessions if s.id not in assignment]
            repairs = findrepairs(self.sessions, assignment, displaced,
                                   self.lecture_rooms, self.lab_rooms)
            if not repairs:
                return evaluate(self.sessions, assignment, self.total)
            best = float("-inf")
            for repair in repairs:
                child = dict(assignment)
                child[repair["session"].id] = repair["target"]
                value = self.minimax(child, depth - 1, False, alpha, beta, use_pruning)
                best = max(best, value)
                if use_pruning:
                    alpha = max(alpha, best)
                    if beta <= alpha:
                        break
            return best
        else:
            disruptions = find_disruptions(self.sessions, assignment)
            if not disruptions:
                return evaluate(self.sessions, assignment, self.total)
            best = float("inf")
            for disruption in disruptions:
                child = apply_disruption(assignment, disruption)
                value = self.minimax(child, depth - 1, True, alpha, beta, use_pruning)
                best = min(best, value)
                if use_pruning:
                    beta = min(beta, best)
                    if beta <= alpha:
                        break
            return best

    def play(self, depth=3, use_pruning=True):
        """Choose the worst disruption and the best repair answer."""
        self.nodes = 0
        best_value = float("inf")
        best_disruption = None
        bestrepair = None
        bestrepair_value = None
        for disruption in find_disruptions(self.sessions, self.assignment):
            after = apply_disruption(self.assignment, disruption)
            value = self.minimax(after, depth - 1, True,
                                 float("-inf"), float("inf"), use_pruning)
            if value < best_value:
                best_value = value
                best_disruption = disruption
                # Record the department's best repair to this disruption.
                displaced = [s.id for s in self.sessions if s.id not in after]
                repairs = findrepairs(self.sessions, after, displaced,
                                       self.lecture_rooms, self.lab_rooms)
                bestrepair = None
                bestrepair_value = float("-inf")
                for repair in repairs:
                    child = dict(after)
                    child[repair["session"].id] = repair["target"]
                    repair_value = self.minimax( child, depth - 2, False,
                        float("-inf"), float("inf"), use_pruning)
                    if repair_value > bestrepair_value:
                        bestrepair_value = repair_value
                        bestrepair = repair
        return {"value": round(best_value, 2), "disruption": best_disruption,
                "repair": bestrepair,
                "repair_value": round(bestrepair_value, 2)
                if bestrepair_value is not None else None,
                "nodes": self.nodes, "depth": depth,
                "pruning": use_pruning}

def run_minimax_demo(sessions, assignment, lecture_rooms, lab_rooms):
    game = MinimaxGame(sessions, assignment, lecture_rooms, lab_rooms)
    plain = game.play(depth=3, use_pruning=False)
    pruned = game.play(depth=3, use_pruning=True)
    return {"plain": plain, "pruned": pruned,
            "base_score": round(evaluate(sessions, assignment, len(sessions)), 2)}
