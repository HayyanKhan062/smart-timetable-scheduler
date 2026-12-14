"""Subsystem C: Genetic Algorithm optimization + local search refinement.

The CSP solver guarantees a clash-free timetable. This subsystem makes it a
good timetable. Soft constraints scored by the fitness function:
  S1 section gaps: idle periods between first and last class of a day
  S2 teacher gaps: same, per teacher
  S3 late classes: sessions starting in the last period are penalised
  S4 room spread: prefer reusing fewer rooms per section (stable home room)
  S5 day balance: penalise sections with very uneven daily loads

Chromosome: the full assignment dict from the CSP solver.
Population: the CSP solution plus mutated copies of it.
Operators:
  - tournament selection (size 3)
  - uniform crossover with clash repair: a gene taken from parent B is
    reverted to parent A if it would create a hard clash
  - mutation: move a random session to a random legal slot
  - elitism: the best individual always survives
After the GA, a hill-climbing local search polishes the best individual:
single-session moves are accepted only when fitness improves and no hard
clash appears. Fitness history per generation is returned for the UI chart.
"""
import random
import time

from csp_solver import DAYS, PERIODS, count_clashes, course_day_violations

WEIGHTS = {"section_gap": 4.0, "teacher_gap": 3.0, "late": 2.0,
           "room_spread": 0.2, "day_balance": 1.5}


def fitness(sessions, assignment):
    """Higher is better. Returns (score, breakdown dict)."""
    by_id = {s.id: s for s in sessions}
    section_day, teacher_day = {}, {}
    section_rooms = {}
    late = 0
    for sid, (day, start, room) in assignment.items():
        s = by_id[sid]
        for k in range(s.duration):
            p = start + k
            section_day.setdefault((s.section, day), set()).add(p)
            teacher_day.setdefault((s.teacher, day), set()).add(p)
        section_rooms.setdefault(s.section, set()).add(room)
        if start >= PERIODS - 1:
            late += 1

    def gaps(day_map):
        total = 0
        for periods in day_map.values():
            if len(periods) > 1:
                total += (max(periods) - min(periods) + 1) - len(periods)
        return total

    section_gaps = gaps(section_day)
    teacher_gaps = gaps(teacher_day)
    room_spread = sum(len(r) for r in section_rooms.values())
    # Day balance: variance of periods per section-day.
    loads = {}
    for (section, day), periods in section_day.items():
        loads.setdefault(section, []).append(len(periods))
    imbalance = 0.0
    for days in loads.values():
        full = days + [0] * (DAYS - len(days))
        mean = sum(full) / DAYS
        imbalance += sum(abs(x - mean) for x in full)

    penalty = (WEIGHTS["section_gap"] * section_gaps
               + WEIGHTS["teacher_gap"] * teacher_gaps
               + WEIGHTS["late"] * late
               + WEIGHTS["room_spread"] * room_spread
               + WEIGHTS["day_balance"] * imbalance)
    breakdown = {"section_gaps": section_gaps, "teacher_gaps": teacher_gaps,
                 "late_sessions": late, "room_spread": room_spread,
                 "day_imbalance": round(imbalance, 1),
                 "penalty": round(penalty, 2)}
    return -penalty, breakdown


class GeneticOptimizer:
    def __init__(self, sessions, lecture_rooms, lab_rooms, unavailable=None):
        self.sessions = sessions
        self.by_id = {s.id: s for s in sessions}
        self.lecture_rooms = lecture_rooms
        self.lab_rooms = lab_rooms
        self.unavailable = unavailable or {}

    def _legal_slots(self, s):
        rooms = self.lab_rooms if s.room_type == "lab" else self.lecture_rooms
        starts = range(0, PERIODS - s.duration + 1, s.duration) \
            if s.duration == 2 else range(PERIODS)
        blocked = self.unavailable.get(s.teacher, set())
        return [(d, st, r) for d in range(DAYS) for st in starts
                for r in rooms
                if not any((d, st + k) in blocked for k in range(s.duration))]

    def _mutate(self, individual, rng, moves):
        child = dict(individual)
        for _ in range(moves):
            s = rng.choice(self.sessions)
            child[s.id] = rng.choice(self._legal_slots(s))
        return child

    def _repair(self, child, fallback):
        """Revert genes that clash until the chromosome is clash-free."""
        # Greedy repair: walk sessions, keep a gene only if it does not
        # clash with already kept genes; otherwise use the fallback gene.
        teacher_busy, section_busy, room_busy = set(), set(), set()
        course_days = set()  # C5: (section, code, day) for theory
        repaired = {}
        for s in self.sessions:
            for candidate in (child[s.id], fallback[s.id]):
                day, start, room = candidate
                keys = [(s.teacher, day, start + k) for k in range(s.duration)]
                skeys = [(s.section, day, start + k) for k in range(s.duration)]
                rkeys = [(room, day, start + k) for k in range(s.duration)]
                if (not any(k in teacher_busy for k in keys)
                        and not any(k in section_busy for k in skeys)
                        and not any(k in room_busy for k in rkeys)
                        and not (s.kind == "theory"
                                 and (s.section, s.code, day) in course_days)):
                    repaired[s.id] = candidate
                    teacher_busy.update(keys)
                    section_busy.update(skeys)
                    room_busy.update(rkeys)
                    if s.kind == "theory":
                        course_days.add((s.section, s.code, day))
                    break
            else:
                # Neither gene fits: search any legal slot that does, so the
                # chromosome stays clash-free instead of inheriting a clash.
                slots = self._legal_slots(s)
                random.Random(s.id * 31 + len(repaired)).shuffle(slots)
                for day, start, room in slots:
                    keys = [(s.teacher, day, start + k) for k in range(s.duration)]
                    skeys = [(s.section, day, start + k) for k in range(s.duration)]
                    rkeys = [(room, day, start + k) for k in range(s.duration)]
                    if (not any(k in teacher_busy for k in keys)
                            and not any(k in section_busy for k in skeys)
                            and not any(k in room_busy for k in rkeys)
                            and not (s.kind == "theory"
                                     and (s.section, s.code, day)
                                     in course_days)):
                        repaired[s.id] = (day, start, room)
                        teacher_busy.update(keys); section_busy.update(skeys)
                        room_busy.update(rkeys)
                        if s.kind == "theory":
                            course_days.add((s.section, s.code, day))
                        break
                else:
                    repaired[s.id] = fallback[s.id]
        return repaired

    def evolve(self, seed_assignment, generations=40, population_size=24,
               seed=7, mutation_rate=0.03):
        rng = random.Random(seed)
        started = time.time()
        if not self.sessions:
            return {}, {"generations": 0, "population": 0,
                        "fitness_history": [0.0], "initial_fitness": 0.0,
                        "final_fitness": 0.0, "local_search_moves": 0,
                        "clashes": 0, "course_day_violations": 0,
                        "breakdown": fitness([], {})[1], "seconds": 0.0}
        base = dict(seed_assignment)
        population = [base]
        for _ in range(population_size - 1):
            mutant = self._mutate(base, rng, moves=max(4, len(self.sessions) // 25))
            population.append(self._repair(mutant, base))

        history = []
        scored = sorted(((fitness(self.sessions, ind)[0], ind)
                         for ind in population), key=lambda x: -x[0])
        history.append(round(scored[0][0], 2))

        for _gen in range(generations):
            parents = [ind for _score, ind in scored[:max(4, population_size // 3)]]
            children = [scored[0][1]]  # elitism
            while len(children) < population_size:
                def tournament():
                    contenders = rng.sample(scored, min(3, len(scored)))
                    return max(contenders, key=lambda x: x[0])[1]
                a, b = tournament(), tournament()
                # Section-block crossover: inherit each section schedule
                # whole from one parent, preserving good structure.
                section_parent = {}
                child = {}
                for s in self.sessions:
                    if s.section not in section_parent:
                        section_parent[s.section] = a if rng.random() < 0.5 else b
                    child[s.id] = section_parent[s.section][s.id]
                child = self._repair(child, a)
                moves = 4
                child = self._repair(self._mutate(child, rng, moves), child)
                children.append(child)
            scored = sorted(((fitness(self.sessions, ind)[0], ind)
                             for ind in children), key=lambda x: -x[0])
            history.append(round(scored[0][0], 2))

        best = scored[0][1]
        best, local_moves = self._local_search(best, rng)
        score, breakdown = fitness(self.sessions, best)
        stats = {"generations": generations, "population": population_size,
                 "fitness_history": history,
                 "initial_fitness": history[0], "final_fitness": round(score, 2),
                 "local_search_moves": local_moves,
                 "clashes": count_clashes(self.sessions, best),
                 "course_day_violations": course_day_violations(self.sessions, best),
                 "breakdown": breakdown,
                 "seconds": round(time.time() - started, 3)}
        return best, stats

    def _local_search(self, individual, rng, rounds=2500):
        """Hill climbing: accept only clash-free improving single moves."""
        current = dict(individual)
        current_score = fitness(self.sessions, current)[0]
        accepted = 0
        for _ in range(rounds):
            s = rng.choice(self.sessions)
            trial = dict(current)
            trial[s.id] = rng.choice(self._legal_slots(s))
            if count_clashes(self.sessions, trial) > 0:
                continue
            if course_day_violations(self.sessions, trial) > 0:
                continue
            score = fitness(self.sessions, trial)[0]
            if score > current_score:
                current, current_score = trial, score
                accepted += 1
        return current, accepted
