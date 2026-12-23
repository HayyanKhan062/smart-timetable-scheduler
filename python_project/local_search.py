# Lab 2: local search on the solved timetable.
import math
import random
import time

from csp_solver import DAYS, PERIODS, count_clashes, course_day_violations
from genetic_optimizer import fitness

def legal_slots(session, lecture_rooms, lab_rooms):
    rooms = lab_rooms if session.room_type == "lab" else lecture_rooms
    if session.duration == 2:
        starts = [0, 2, 4]
    else:
        starts = list(range(PERIODS))
    slots = []
    for day in range(DAYS):
        for start in starts:
            for room in rooms:
                slots.append((day, start, room))
    return slots

def is_clash_free(sessions, assignment):
    if count_clashes(sessions, assignment) > 0:
        return False
    if course_day_violations(sessions, assignment) > 0:
        return False
    return True

def hill_climbing(sessions, assignment, lecture_rooms, lab_rooms, iterations=800, seed=11):
    rng = random.Random(seed)
    started = time.time()
    current = dict(assignment)
    current_score = fitness(sessions, current)[0]
    start_score = current_score
    accepted = 0
    for _ in range(iterations):
        session = rng.choice(sessions)
        trial = dict(current)
        trial[session.id] = rng.choice( legal_slots(session, lecture_rooms, lab_rooms))
        if not is_clash_free(sessions, trial):
            continue
        score = fitness(sessions, trial)[0]
        if score > current_score:
            current = trial
            current_score = score
            accepted += 1
    stats = {"algorithm": "Hill climbing", "iterations": iterations,
             "accepted": accepted, "start_fitness": round(start_score, 2),
             "final_fitness": round(current_score, 2),
             "clashes": count_clashes(sessions, current),
             "seconds": round(time.time() - started, 3)}
    return current, stats

def simulated_annealing(sessions, assignment, lecture_rooms, lab_rooms,
                        iterations=800, seed=11,
                        start_temperature=2.0, end_temperature=0.05):
    rng = random.Random(seed)
    started = time.time()
    current = dict(assignment)
    current_score = fitness(sessions, current)[0]
    start_score = current_score
    best = dict(current)
    best_score = current_score
    accepted = 0
    accepted_worse = 0
    for step in range(iterations):
        # Geometric cooling from start_temperature to end_temperature.
        fraction = step / max(1, iterations - 1)
        temperature = start_temperature * \
            (end_temperature / start_temperature) ** fraction
        session = rng.choice(sessions)
        trial = dict(current)
        trial[session.id] = rng.choice( legal_slots(session, lecture_rooms, lab_rooms))
        if not is_clash_free(sessions, trial):
            continue
        score = fitness(sessions, trial)[0]
        delta = score - current_score
        if delta >= 0 or rng.random() < math.exp(delta / temperature):
            if delta < 0:
                accepted_worse += 1
            current = trial
            current_score = score
            accepted += 1
            if score > best_score:
                best = dict(trial)
                best_score = score
    stats = {"algorithm": "Simulated annealing", "iterations": iterations,
             "accepted": accepted, "accepted_worse": accepted_worse,
             "start_fitness": round(start_score, 2),
             "final_fitness": round(best_score, 2),
             "clashes": count_clashes(sessions, best),
             "seconds": round(time.time() - started, 3)}
    return best, stats
