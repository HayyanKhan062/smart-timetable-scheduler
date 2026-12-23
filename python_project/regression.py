import random

from genetic_optimizer import fitness
from perceptron import (FEATURE_NAMES, build_busy_index, move_features,
                        random_clash_free_move)

def build_regression_data(sessions, assignment, lecture_rooms, lab_rooms,
                          samples=300, seed=11):
    rng = random.Random(seed)
    base = fitness(sessions, assignment)[0]
    busy, course_days = build_busy_index(sessions, assignment)
    rows = []
    tries = 0
    while len(rows) < samples and tries < 5000:
        tries += 1
        session, target = random_clash_free_move(
            sessions, assignment, lecture_rooms, lab_rooms, rng,
            busy, course_days)
        if session is None:
            continue
        trial = dict(assignment)
        trial[session.id] = target
        change = fitness(sessions, trial)[0] - base
        features = move_features(session, assignment[session.id], target,
                                 sessions, assignment)
        rows.append((features, change))
    rng.shuffle(rows)
    return rows

class LinearRegression:
    def __init__(self, size):
        self.weights = [0.0] * size
        self.bias = 0.0

    def predict(self, features):
        total = self.bias
        for weight, value in zip(self.weights, features):
            total += weight * value
        return total

    def train(self, rows, epochs=300, rate=0.05):
        n = len(rows)
        for _ in range(epochs):
            grad_w = [0.0] * len(self.weights)
            grad_b = 0.0
            for features, actual in rows:
                error = self.predict(features) - actual
                for i in range(len(features)):
                    grad_w[i] += 2 * error * features[i] / n
                grad_b += 2 * error / n
            for i in range(len(self.weights)):
                self.weights[i] -= rate * grad_w[i]
            self.bias -= rate * grad_b

def run_regression_demo(sessions, assignment, lecture_rooms, lab_rooms):
    rows = build_regression_data(sessions, assignment, lecture_rooms, lab_rooms)
    split = int(len(rows) * 0.8)
    train_rows, test_rows = rows[:split], rows[split:]
    model = LinearRegression(len(FEATURE_NAMES))
    model.train(train_rows)

    errors = []
    for features, actual in test_rows:
        errors.append(actual - model.predict(features))
    mse = sum(e * e for e in errors) / len(errors)
    mae = sum(abs(e) for e in errors) / len(errors)
    mean_y = sum(y for _, y in test_rows) / len(test_rows)
    total = sum((y - mean_y) ** 2 for _, y in test_rows)
    r2 = 1 - sum(e * e for e in errors) / total if total else 0.0

    rng = random.Random(77)
    base = fitness(sessions, assignment)[0]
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
        candidates.append((model.predict(features), session, target))
    candidates.sort(key=lambda item: -item[0])
    top = []
    for predicted, session, target in candidates[:5]:
        trial = dict(assignment)
        trial[session.id] = target
        top.append({"session": session, "target": target, "predicted": round(predicted, 2),
                    "real": round(fitness(sessions, trial)[0] - base, 2)})
    return {"examples": len(rows), "train_size": len(train_rows),
            "test_size": len(test_rows), "mse": round(mse, 2),
            "mae": round(mae, 2), "r2": round(r2, 3), "top_moves": top,
            "weights": list(zip(FEATURE_NAMES, model.weights))}
