# Single-layer perceptron (ANN) that predicts improving moves.
import random

from csp_solver import PERIODS
from genetic_optimizer import fitness
from local_search import legal_slots

FEATURE_NAMES = [ "target day", "target period", "duration", "is lab",
    "teacher load that day", "section load that day",
    "teacher classes next to slot", "section classes next to slot",
    "distance to section classes", "distance to teacher classes",
    "target is last period", "current is last period",
    "section already uses room", "same day as current",
]

def move_features(session, current_slot, target_slot, sessions, assignment):
    day, start, room = target_slot
    by_id = {s.id: s for s in sessions}
    teacher_periods = set()
    section_periods = set()
    section_rooms = set()
    for sid, (d, st, r) in assignment.items():
        if sid == session.id:
            continue
        other = by_id[sid]
        if other.section == session.section:
            section_rooms.add(r)
        if d != day:
            continue
        for k in range(other.duration):
            if other.teacher == session.teacher:
                teacher_periods.add(st + k)
            if other.section == session.section:
                section_periods.add(st + k)

    def neighbours(periods):
        count = 0
        if start - 1 in periods:
            count += 1
        if start + session.duration in periods:
            count += 1
        return count / 2

    def nearest_distance(periods):
        if not periods:
            return 1.0
        distance = min(abs(start - p) for p in periods)
        return min(distance, 3) / 3

    return [ day / 5, start / 5, session.duration / 2,
        1.0 if session.kind == "lab" else 0.0,
        len(teacher_periods) / PERIODS,
        len(section_periods) / PERIODS,
        neighbours(teacher_periods),
        neighbours(section_periods),
        nearest_distance(section_periods),
        nearest_distance(teacher_periods),
        1.0 if start >= PERIODS - 1 else 0.0,
        1.0 if current_slot[1] >= PERIODS - 1 else 0.0,
        1.0 if room in section_rooms else 0.0,
        1.0 if day == current_slot[0] else 0.0,
    ]

def build_busy_index(sessions, assignment):
    """Maps (teacher/section/room, day, period) to the session using it."""
    by_id = {s.id: s for s in sessions}
    busy = {"teacher": {}, "section": {}, "room": {}}
    course_days = {}
    for sid, (day, start, room) in assignment.items():
        s = by_id[sid]
        for k in range(s.duration):
            busy["teacher"][(s.teacher, day, start + k)] = sid
            busy["section"][(s.section, day, start + k)] = sid
            busy["room"][(room, day, start + k)] = sid
        if s.kind == "theory":
            days = course_days.setdefault((s.section, s.code), {})
            days.setdefault(day, set()).add(sid)
    return busy, course_days

def move_is_legal(session, target, busy, course_days):
    day, start, room = target
    for k in range(session.duration):
        p = start + k
        for kind, key in (("teacher", session.teacher), ("section", session.section),
                          ("room", room)):
            holder = busy[kind].get((key, day, p))
            if holder is not None and holder != session.id:
                return False
    if session.kind == "theory":
        # Repeat lectures of one course must stay on different days.
        days = course_days.get((session.section, session.code), {})
        others = days.get(day, set()) - {session.id}
        if others:
            return False
    return True

def random_clash_free_move(sessions, assignment, lecture_rooms, lab_rooms,
                           rng, busy=None, course_days=None):
    """Pick a random session and a random slot it can move to legally."""
    if busy is None:
        busy, course_days = build_busy_index(sessions, assignment)
    for _ in range(200):
        session = rng.choice(sessions)
        target = rng.choice(legal_slots(session, lecture_rooms, lab_rooms))
        if target == assignment[session.id]:
            continue
        if move_is_legal(session, target, busy, course_days):
            return session, target
    return None, None

def build_dataset(sessions, assignment, lecture_rooms, lab_rooms, per_class=250, seed=5):
    """Balanced dataset: per_class improving and per_class other moves."""
    rng = random.Random(seed)
    base_score = fitness(sessions, assignment)[0]
    busy, course_days = build_busy_index(sessions, assignment)
    improving = []
    other = []
    attempts = 0
    while (len(improving) < per_class or len(other) < per_class) \
            and attempts < 30000:
        attempts += 1
        session, target = random_clash_free_move(
            sessions, assignment, lecture_rooms, lab_rooms, rng,
            busy, course_days)
        if session is None:
            continue
        trial = dict(assignment)
        trial[session.id] = target
        label = 1 if fitness(sessions, trial)[0] > base_score else -1
        if label == 1 and len(improving) >= per_class:
            continue
        if label == -1 and len(other) >= per_class:
            continue
        features = move_features(session, assignment[session.id], target,
                                 sessions, assignment)
        if label == 1:
            improving.append((features, label))
        else:
            other.append((features, label))
    data = improving + other
    rng.shuffle(data)
    return data, attempts

class Perceptron:
    def __init__(self, size):
        self.weights = [0.0] * size
        self.bias = 0.0

    def score(self, features):
        total = self.bias
        for weight, value in zip(self.weights, features):
            total += weight * value
        return total

    def predict(self, features):
        return 1 if self.score(features) >= 0 else -1

    def train(self, data, epochs=60, learning_rate=0.1, seed=3):
        rng = random.Random(seed)
        for _ in range(epochs):
            rng.shuffle(data)
            for features, label in data:
                if self.predict(features) != label:
                    for i in range(len(self.weights)):
                        self.weights[i] += learning_rate * label * features[i]
                    self.bias += learning_rate * label

    def accuracy(self, data):
        correct = 0
        for features, label in data:
            if self.predict(features) == label:
                correct += 1
        return correct / len(data) if data else 0.0

def run_perceptron_demo(sessions, assignment, lecture_rooms, lab_rooms):
    data, attempts = build_dataset(sessions, assignment, lecture_rooms, lab_rooms)
    split = int(len(data) * 0.8)
    train_data = data[:split]
    test_data = data[split:]
    model = Perceptron(len(FEATURE_NAMES))
    model.train(list(train_data))
    tp = sum(1 for f, y in test_data if y == 1 and model.predict(f) == 1)
    tn = sum(1 for f, y in test_data if y == -1 and model.predict(f) == -1)
    fp = sum(1 for f, y in test_data if y == -1 and model.predict(f) == 1)
    fn = sum(1 for f, y in test_data if y == 1 and model.predict(f) == -1)
    result = { "examples": len(data), "attempts": attempts,
        "tp": tp, "tn": tn, "fp": fp, "fn": fn,
        "precision": tp / (tp + fp) if tp + fp else 0.0,
        "recall": tp / (tp + fn) if tp + fn else 0.0,
        "train_size": len(train_data), "test_size": len(test_data),
        "train_accuracy": model.accuracy(train_data),
        "test_accuracy": model.accuracy(test_data),
        "weights": list(zip(FEATURE_NAMES, model.weights)),
    }

    # Use the trained perceptron to rank fresh candidate moves, then
    # check the top ranked moves against the real fitness function.
    rng = random.Random(99)
    base_score = fitness(sessions, assignment)[0]
    candidates = []
    seen = set()
    while len(candidates) < 40:
        session, target = random_clash_free_move(
            sessions, assignment, lecture_rooms, lab_rooms, rng)
        if session is None or (session.id, target) in seen:
            continue
        seen.add((session.id, target))
        features = move_features(session, assignment[session.id], target,
                                 sessions, assignment)
        candidates.append((model.score(features), session, target))
    candidates.sort(key=lambda item: -item[0])
    top = []
    for score, session, target in candidates[:5]:
        trial = dict(assignment)
        trial[session.id] = target
        real_delta = fitness(sessions, trial)[0] - base_score
        top.append({"session": session, "target": target,
                    "perceptron_score": round(score, 3),
                    "real_fitness_change": round(real_delta, 2)})
    result["top_moves"] = top
    result["top_moves_improving"] = sum(
        1 for move in top if move["real_fitness_change"] > 0)
    return result
