# Lab 1 search: BFS, DFS, UCS, Greedy and A* on a relocation problem.
import heapq
import math
import time
from collections import deque

from csp_solver import DAYS, PERIODS

DAY_NAMES = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat"]

def build_occupancy(sessions, assignment, exclude_id=None):
    by_id = {s.id: s for s in sessions}
    occupancy = {"teacher": set(), "section": set(), "room": set()}
    for sid, (day, start, room) in assignment.items():
        if sid == exclude_id:
            continue
        s = by_id[sid]
        for k in range(s.duration):
            p = start + k
            occupancy["teacher"].add((s.teacher, day, p))
            occupancy["section"].add((s.section, day, p))
            occupancy["room"].add((room, day, p))
    return occupancy

def slot_conflicts(session, slot, occupancy):
    day, start, room = slot
    conflicts = 0
    for k in range(session.duration):
        p = start + k
        if (session.teacher, day, p) in occupancy["teacher"]:
            conflicts += 1
        if (session.section, day, p) in occupancy["section"]:
            conflicts += 1
        if (room, day, p) in occupancy["room"]:
            conflicts += 1
    return conflicts

class RelocationProblem:
    def __init__(self, session, start, goal, rooms, occupancy):
        self.session = session
        self.start = start
        self.goal = goal
        self.rooms = list(rooms)
        self.occupancy = occupancy
        self.conflict_cache = {}

    def is_goal(self, state):
        return state == self.goal

    def conflicts(self, state):
        if state not in self.conflict_cache:
            self.conflict_cache[state] = slot_conflicts(
                self.session, state, self.occupancy)
        return self.conflict_cache[state]

    def successors(self, state):
        day, period, room = state
        neighbours = []
        for d in (day - 1, day + 1):
            if 0 <= d < DAYS:
                neighbours.append((d, period, room))
        for p in (period - 1, period + 1):
            if 0 <= p < PERIODS:
                neighbours.append((day, p, room))
        for r in self.rooms:
            if r != room:
                neighbours.append((day, period, r))
        result = []
        for nxt in neighbours:
            cost = 1 + 2 * self.conflicts(nxt)
            if nxt[1] >= PERIODS - 1:
                cost += 1
            result.append((nxt, cost))
        return result

    def h_manhattan(self, state):
        day, period, room = state
        goal_day, goal_period, goal_room = self.goal
        return (abs(day - goal_day) + abs(period - goal_period)
                + (0 if room == goal_room else 1))

    def h_euclidean(self, state):
        day, period, room = state
        goal_day, goal_period, goal_room = self.goal
        return math.sqrt((day - goal_day) ** 2 + (period - goal_period) ** 2
                         + (0 if room == goal_room else 1))

def make_path(parent, goal):
    path = [goal]
    while parent[path[-1]] is not None:
        path.append(parent[path[-1]])
    return list(reversed(path))

def path_cost(problem, path):
    total = 0
    for a, b in zip(path, path[1:]):
        for nxt, cost in problem.successors(a):
            if nxt == b:
                total += cost
                break
    return total

def make_result(problem, name, path, expanded, started):
    return {"algorithm": name, "path": path, "path_length": len(path) - 1 if path else None,
            "path_cost": path_cost(problem, path) if path else None,
            "nodes_expanded": expanded,
            "seconds": round(time.time() - started, 4)}

def breadth_first_search(problem):
    started = time.time()
    frontier = deque([problem.start])
    parent = {problem.start: None}
    expanded = 0
    while frontier:
        state = frontier.popleft()
        expanded += 1
        if problem.is_goal(state):
            return make_result(problem, "BFS", make_path(parent, state), expanded, started)
        for nxt, _cost in problem.successors(state):
            if nxt not in parent:
                parent[nxt] = state
                frontier.append(nxt)
    return make_result(problem, "BFS", None, expanded, started)

def depth_first_search(problem):
    started = time.time()
    frontier = [problem.start]
    parent = {problem.start: None}
    expanded = 0
    while frontier:
        state = frontier.pop()
        expanded += 1
        if problem.is_goal(state):
            return make_result(problem, "DFS", make_path(parent, state), expanded, started)
        for nxt, _cost in problem.successors(state):
            if nxt not in parent:
                parent[nxt] = state
                frontier.append(nxt)
    return make_result(problem, "DFS", None, expanded, started)

def priority_search(problem, name, priority):
    # priority(state, g) is g for UCS, h for Greedy, g + h for A*.
    started = time.time()
    counter = 0
    frontier = [(priority(problem.start, 0), counter, problem.start)]
    parent = {problem.start: None}
    best_g = {problem.start: 0}
    closed = set()
    expanded = 0
    while frontier:
        _prio, _n, state = heapq.heappop(frontier)
        if state in closed:
            continue
        closed.add(state)
        expanded += 1
        if problem.is_goal(state):
            return make_result(problem, name, make_path(parent, state), expanded, started)
        for nxt, cost in problem.successors(state):
            g = best_g[state] + cost
            if nxt not in best_g or g < best_g[nxt]:
                best_g[nxt] = g
                parent[nxt] = state
                counter += 1
                heapq.heappush(frontier, (priority(nxt, g), counter, nxt))
    return make_result(problem, name, None, expanded, started)

def uniform_cost_search(problem):
    return priority_search(problem, "UCS", lambda state, g: g)

def greedy_best_first_search(problem):
    return priority_search(problem, "Greedy", lambda state, g: problem.h_manhattan(state))

def a_star_search(problem, heuristic="manhattan"):
    if heuristic == "manhattan":
        h = problem.h_manhattan
        name = "A*-Manhattan"
    elif heuristic == "euclidean":
        h = problem.h_euclidean
        name = "A*-Euclidean"
    else:
        raise ValueError(f"unknown heuristic: {heuristic}")
    return priority_search(problem, name, lambda state, g: g + h(state))

def choose_relocation_instance(sessions, assignment, lecture_rooms):
    # Pick a theory session and a far away legal target slot with no
    # conflicts, on a day its course does not already use.
    by_id = {s.id: s for s in sessions}
    course_days = {}
    for sid, (day, _start, _room) in assignment.items():
        s = by_id[sid]
        if s.kind == "theory":
            course_days.setdefault((s.section, s.code), set()).add(day)

    best = None
    for s in sessions:
        if s.kind != "theory":
            continue
        start = assignment[s.id]
        occupancy = build_occupancy(sessions, assignment, exclude_id=s.id)
        used_days = course_days.get((s.section, s.code), set()) - {start[0]}
        for day in range(DAYS):
            if day in used_days:
                continue
            for period in range(PERIODS):
                for room in lecture_rooms:
                    goal = (day, period, room)
                    if goal == start:
                        continue
                    if slot_conflicts(s, goal, occupancy) != 0:
                        continue
                    distance = (abs(day - start[0]) + abs(period - start[1])
                                + (0 if room == start[2] else 1))
                    if best is None or distance > best[0]:
                        best = (distance, s, start, goal, occupancy)
        if best is not None and best[0] >= 10:
            break
    if best is None:
        raise RuntimeError("no conflict-free relocation target found")
    _distance, session, start, goal, occupancy = best
    return session, start, goal, occupancy

def run_search_comparison(sessions, assignment, lecture_rooms):
    session, start, goal, occupancy = choose_relocation_instance(
        sessions, assignment, lecture_rooms)
    problem = RelocationProblem(session, start, goal, lecture_rooms, occupancy)
    results = [ breadth_first_search(problem), depth_first_search(problem),
        uniform_cost_search(problem),
        greedy_best_first_search(problem),
        a_star_search(problem, "manhattan"),
        a_star_search(problem, "euclidean"),
    ]
    return {"session": session, "start": start, "goal": goal,
            "goal_conflicts": problem.conflicts(goal),
            "results": results}
