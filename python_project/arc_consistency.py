# Lab 3 CSP techniques on a subset of the timetable.
import time
from collections import Counter, deque

from csp_solver import DAYS, PERIODS
from search_algorithms import build_occupancy

def values_compatible(sa, va, sb, vb):
    day_a, start_a, room_a = va
    day_b, start_b, room_b = vb
    if (sa.kind == "theory" and sb.kind == "theory"
            and sa.section == sb.section and sa.code == sb.code
            and day_a == day_b):
        return False
    if day_a != day_b:
        return True
    overlap = start_a < start_b + sb.duration and \
        start_b < start_a + sa.duration
    if not overlap:
        return True
    if sa.section == sb.section or sa.teacher == sb.teacher:
        return False
    if room_a == room_b:
        return False
    return True

def build_subset_csp(sessions, assignment, lecture_rooms, lab_rooms,
                     section="BCS-4B", pinned=6):
    subset = [s for s in sessions if s.section == section]
    subset_ids = {s.id for s in subset}
    rest = {sid: slot for sid, slot in assignment.items() if sid not in subset_ids}
    occupancy = build_occupancy(sessions, rest)

    domains = {}
    for index, s in enumerate(subset):
        if index < pinned:
            domains[s.id] = {assignment[s.id]}
            continue
        rooms = lab_rooms if s.room_type == "lab" else lecture_rooms
        if s.duration == 2:
            starts = [0, 2, 4]
        else:
            starts = list(range(PERIODS))
        values = set()
        for day in range(DAYS):
            for start in starts:
                if any((s.teacher, day, start + k) in occupancy["teacher"]
                       for k in range(s.duration)):
                    continue
                for room in rooms:
                    if any((room, day, start + k) in occupancy["room"]
                           for k in range(s.duration)):
                        continue
                    values.add((day, start, room))
        domains[s.id] = values

    neighbours = {s.id: [] for s in subset}
    for i, sa in enumerate(subset):
        for sb in subset[i + 1:]:
            neighbours[sa.id].append(sb.id)
            neighbours[sb.id].append(sa.id)
    return subset, domains, neighbours

def has_support(sa, va, sb, domain_b):
    # True if some value in domain_b is compatible with va. Domain sizes
    # are in the hundreds, so this checks grouped times instead of
    # scanning every value. The AC-3 algorithm itself is unchanged.
    if not domain_b:
        return False
    same_course = (sa.kind == "theory" and sb.kind == "theory"
                   and sa.section == sb.section and sa.code == sb.code)
    shared_person = sa.section == sb.section or sa.teacher == sb.teacher
    day_a, start_a, room_a = va
    times = {(day, start) for day, start, _room in domain_b}
    for day_b, start_b in times:
        if same_course and day_b == day_a:
            continue
        if day_b != day_a:
            return True
        overlap = start_a < start_b + sb.duration and \
            start_b < start_a + sa.duration
        if not overlap:
            return True
        if not shared_person:
            rooms_here = {room for day, start, room in domain_b
                          if day == day_b and start == start_b}
            if rooms_here - {room_a}:
                return True
    return False

def ac3(subset, domains, neighbours):
    by_id = {s.id: s for s in subset}
    domains = {sid: set(values) for sid, values in domains.items()}
    queue = deque((xi, xj) for xi in neighbours for xj in neighbours[xi])
    in_queue = set(queue)
    arcs_processed = 0
    values_pruned = 0
    while queue:
        xi, xj = queue.popleft()
        in_queue.discard((xi, xj))
        arcs_processed += 1
        removed = set()
        for value in domains[xi]:
            if not has_support(by_id[xi], value, by_id[xj], domains[xj]):
                removed.add(value)
        if removed:
            domains[xi] -= removed
            values_pruned += len(removed)
            if not domains[xi]:
                break
            for xk in neighbours[xi]:
                if xk != xj and (xk, xi) not in in_queue:
                    queue.append((xk, xi))
                    in_queue.add((xk, xi))
    stats = {"arcs_processed": arcs_processed, "values_pruned": values_pruned,
             "domain_wipeout": any(not d for d in domains.values())}
    return domains, stats

def is_arc_consistent(subset, domains, neighbours):
    by_id = {s.id: s for s in subset}
    for xi in neighbours:
        for xj in neighbours[xi]:
            for value in domains[xi]:
                if not has_support(by_id[xi], value, by_id[xj], domains[xj]):
                    return False
    return True

def lcv_order(session, values, subset, domains, neighbours):
    # Least constraining value first. Each value is scored by the exact
    # number of neighbour domain values it would eliminate.
    by_id = {s.id: s for s in subset}
    neighbour_data = []
    for nid in neighbours[session.id]:
        nb = by_id[nid]
        domain = domains[nid]
        neighbour_data.append(( nb, Counter((d, st) for d, st, _r in domain),
            Counter(domain),
            Counter(d for d, _st, _r in domain),
        ))

    scored = []
    for value in values:
        day, start, room = value
        eliminated = 0
        for nb, by_time, by_value, by_day in neighbour_data:
            same_course = (session.kind == "theory" and nb.kind == "theory"
                           and session.section == nb.section
                           and session.code == nb.code)
            shared_person = (session.section == nb.section or session.teacher == nb.teacher)
            if same_course:
                eliminated += by_day.get(day, 0)
                continue
            for (d, st), count in by_time.items():
                if d != day:
                    continue
                overlap = start < st + nb.duration and \
                    st < start + session.duration
                if not overlap:
                    continue
                if shared_person:
                    eliminated += count
                else:
                    eliminated += by_value.get((d, st, room), 0)
        scored.append((value, eliminated))
    scored.sort(key=lambda item: (item[1], item[0]))
    return scored

def degree(session_id, unassigned, neighbours):
    # Degree heuristic: constraints on still unassigned neighbours.
    count = 0
    for nid in neighbours[session_id]:
        if nid in unassigned:
            count += 1
    return count

def subset_backtracking(subset, domains, neighbours, strategy="mrv_degree",
                        node_limit=50000):
    by_id = {s.id: s for s in subset}
    started = time.time()
    stats = {"strategy": strategy, "nodes": 0, "backtracks": 0}

    def select(unassigned, current_domains):
        if strategy == "degree":
            return max(unassigned, key=lambda sid: (degree(sid, unassigned, neighbours),
                                        -sid))
        if strategy == "mrv":
            return min(unassigned, key=lambda sid: (len(current_domains[sid]), sid))
        return min(unassigned, key=lambda sid: (len(current_domains[sid]),
                                    -degree(sid, unassigned, neighbours),
                                    sid))

    def search(assignment, current_domains):
        if len(assignment) == len(subset):
            return assignment
        if stats["nodes"] > node_limit:
            return None
        unassigned = {s.id for s in subset} - set(assignment)
        sid = select(unassigned, current_domains)
        session = by_id[sid]
        ordered = lcv_order(session, current_domains[sid], subset,
                            current_domains, neighbours)
        for value, _eliminated in ordered:
            stats["nodes"] += 1
            pruned = {k: set(v) for k, v in current_domains.items()}
            pruned[sid] = {value}
            consistent = True
            for nid in neighbours[sid]:
                if nid in assignment:
                    if not values_compatible(session, value, by_id[nid], assignment[nid]):
                        consistent = False
                        break
                    continue
                kept = set()
                for v in pruned[nid]:
                    if values_compatible(session, value, by_id[nid], v):
                        kept.add(v)
                pruned[nid] = kept
                if not pruned[nid]:
                    consistent = False
                    break
            if not consistent:
                stats["backtracks"] += 1
                continue
            assignment[sid] = value
            result = search(assignment, pruned)
            if result is not None:
                return result
            del assignment[sid]
            stats["backtracks"] += 1
        return None

    result = search({}, {sid: set(v) for sid, v in domains.items()})
    stats["seconds"] = round(time.time() - started, 4)
    stats["solved"] = result is not None
    return result, stats
