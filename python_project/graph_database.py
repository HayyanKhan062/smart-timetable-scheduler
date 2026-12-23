from collections import deque

class GraphDatabase:
    def __init__(self):
        self.graph = {}

    def add_edge(self, start, relation, end):
        self.graph.setdefault(start, []).append((relation, end))
        self.graph.setdefault(end, []).append((relation + "_by", start))

    def neighbours(self, node, relation=None):
        result = []
        for rel, other in self.graph.get(node, []):
            if relation is None or rel == relation:
                result.append(other)
        return result

    def shortest_path(self, start, goal):
        queue = deque([start])
        parent = {start: None}
        while queue:
            node = queue.popleft()
            if node == goal:
                break
            for _, other in self.graph.get(node, []):
                if other not in parent:
                    parent[other] = node
                    queue.append(other)
        if goal not in parent:
            return []
        path = []
        node = goal
        while node is not None:
            path.append(node)
            node = parent[node]
        path.reverse()
        return path

    def node_count(self):
        return len(self.graph)

    def edge_count(self):
        return sum(len(v) for v in self.graph.values()) // 2

def build_graph(sessions, assignment, day_names):
    db = GraphDatabase()
    for s in sessions:
        day, start, room = assignment[s.id]
        session_node = "Session:" + s.label
        db.add_edge("Teacher:" + s.teacher, "teaches", session_node)
        db.add_edge("Section:" + s.section, "attends", session_node)
        db.add_edge(session_node, "uses_room", "Room:" + room)
        slot = "Slot:" + day_names[day] + " period " + str(start)
        db.add_edge(session_node, "at_slot", slot)
        db.add_edge("Course:" + s.code, "has_session", session_node)
    return db

def run_graph_demo(sessions, assignment, day_names, lecture_rooms):
    db = build_graph(sessions, assignment, day_names)
    sample = sessions[0]
    teacher_sessions = db.neighbours("Teacher:" + sample.teacher, "teaches")
    section_sessions = db.neighbours("Section:BCS-4B", "attends")
    room = assignment[sample.id][2]
    room_sessions = db.neighbours("Room:" + room, "uses_room_by")
    path = db.shortest_path("Teacher:" + sample.teacher, "Room:" + room)
    busy_rooms = set()
    for day, start, r in assignment.values():
        if day == 0 and start == 0:
            busy_rooms.add(r)
    free_rooms = [r for r in lecture_rooms if r not in busy_rooms]
    return {"nodes": db.node_count(), "edges": db.edge_count(), "teacher": sample.teacher,
            "teacher_sessions": len(teacher_sessions),
            "section_sessions": len(section_sessions),
            "room": room, "room_sessions": len(room_sessions),
            "path": path, "free_rooms_monday_p0": free_rooms[:5],
            "free_room_count": len(free_rooms)}
