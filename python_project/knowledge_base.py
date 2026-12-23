# Lab 15 knowledge representation: rules with forward/backward chaining.
from collections import deque

class Rule:
    # Horn clause: head is true if every literal in body is true.
    def __init__(self, name, head, body, priority=0):
        self.name = name
        self.head = head
        self.body = body
        self.priority = priority

    @property
    def specificity(self):
        return len(self.body)

    def __str__(self):
        body = ", ".join(literal_text(lit) for lit in self.body)
        return f"{literal_text(self.head)} :- {body}."

def literal_text(literal):
    if literal[0] == "not":
        return "not " + literal_text(literal[1:])
    return f"{literal[0]}({', '.join(str(a) for a in literal[1:])})"

def is_variable(term):
    return isinstance(term, str) and term.startswith("?")

def apply_subst(term, subst):
    while is_variable(term) and term in subst:
        term = subst[term]
    return term

def unify(pattern, fact, subst):
    if len(pattern) != len(fact) or pattern[0] != fact[0]:
        return None
    subst = dict(subst)
    for p_arg, f_arg in zip(pattern[1:], fact[1:]):
        p_arg = apply_subst(p_arg, subst)
        if is_variable(p_arg):
            subst[p_arg] = f_arg
        elif p_arg != f_arg:
            return None
    return subst

def instantiate(literal, subst):
    result = [literal[0]]
    for arg in literal[1:]:
        result.append(apply_subst(arg, subst))
    return tuple(result)

def body_solutions(body, facts_by_pred, subst=None):
    # Yield every substitution that makes all body literals true.
    subst = subst or {}
    if not body:
        yield subst
        return
    literal = body[0]
    rest = body[1:]
    if literal[0] == "not":
        ground = instantiate(literal[1:], subst)
        if any(is_variable(a) for a in ground[1:]):
            return
        if ground not in facts_by_pred.get(ground[0], set()):
            yield from body_solutions(rest, facts_by_pred, subst)
        return
    for fact in facts_by_pred.get(literal[0], ()):
        extended = unify(literal, fact, subst)
        if extended is not None:
            yield from body_solutions(rest, facts_by_pred, extended)

class KnowledgeBase:
    # verdict(session, day, period, value) can hold only one value for a
    # candidate slot, so accept and reject derivations conflict.
    FUNCTIONAL = {"verdict": 3}

    def __init__(self, rules):
        self.rules = list(rules)
        self.facts = set()
        self.derivations = {}
        self.conflicts = []
        self.functional_index = {}

    def tell(self, fact):
        self.facts.add(fact)

    def facts_by_pred(self):
        index = {}
        for fact in self.facts:
            index.setdefault(fact[0], set()).add(fact)
        return index

    def forward_chain(self):
        # Firing queue: when new facts are derived, rules whose body
        # mentions that predicate are queued again. An empty queue
        # means the fact base is the deductive closure.
        queue = deque(self.rules)
        queued = {rule.name for rule in self.rules}
        rules_by_body_pred = {}
        for rule in self.rules:
            for literal in rule.body:
                pred = literal[1] if literal[0] == "not" else literal[0]
                rules_by_body_pred.setdefault(pred, []).append(rule)

        firings = 0
        derived = 0
        while queue:
            rule = queue.popleft()
            queued.discard(rule.name)
            firings += 1
            index = self.facts_by_pred()
            new_facts = []
            for subst in body_solutions(rule.body, index):
                head = instantiate(rule.head, subst)
                if any(is_variable(a) for a in head[1:]):
                    continue
                if head not in self.facts:
                    new_facts.append(head)
            for head in new_facts:
                if self.add_derived(head, rule):
                    derived += 1
                    for dependent in rules_by_body_pred.get(head[0], ()):
                        if dependent.name not in queued:
                            queue.append(dependent)
                            queued.add(dependent.name)
        return {"rule_firings": firings, "facts_derived": derived,
                "total_facts": len(self.facts),
                "conflicts_resolved": len(self.conflicts)}

    def add_derived(self, fact, rule):
        key_len = self.FUNCTIONAL.get(fact[0])
        if key_len is not None:
            key = fact[:1 + key_len]
            existing = self.functional_index.get(key)
            if existing is not None and existing != fact:
                old_rule, old_prio, old_spec = self.derivations.get(
                    existing, ("asserted", 10 ** 9, 10 ** 9))
                new_wins = (rule.priority, rule.specificity) > \
                    (old_prio, old_spec)
                self.conflicts.append({ "key": key, "kept": fact if new_wins else existing,
                    "dropped": existing if new_wins else fact,
                    "kept_rule": rule.name if new_wins else old_rule,
                    "dropped_rule": old_rule if new_wins else rule.name,
                    "reason": "higher priority, then specificity"})
                if not new_wins:
                    return False
                self.facts.discard(existing)
                self.derivations.pop(existing, None)
            self.functional_index[key] = fact
        self.facts.add(fact)
        self.derivations[fact] = (rule.name, rule.priority, rule.specificity)
        return True

    def prove(self, goal):
        # Backward chaining. Returns (proved, trace lines).
        trace = []
        proved = self.prove_goal(goal, frozenset(), trace, depth=0)
        return proved, trace

    def prove_goal(self, goal, visited, trace, depth):
        indent = "  " * depth
        if goal in visited:
            trace.append(f"{indent}circular goal skipped: "
                         f"{literal_text(goal)} already on proof path")
            return False
        if goal in self.facts:
            trace.append(f"{indent}fact: {literal_text(goal)}")
            return True
        visited = visited | {goal}
        proved_any = False
        for rule in self.rules:
            subst = unify(rule.head, goal, {})
            if subst is None:
                continue
            trace.append(f"{indent}goal {literal_text(goal)} "
                         f"via rule {rule.name}: {rule}")
            if self.prove_body(rule.body, subst, visited, trace, depth + 1):
                trace.append(f"{indent}proved {literal_text(goal)} " f"by {rule.name}")
                proved_any = True
            else:
                trace.append(f"{indent}rule {rule.name} failed for "
                             f"{literal_text(goal)}")
        if not proved_any:
            trace.append(f"{indent}FAILED: {literal_text(goal)}")
        return proved_any

    def prove_body(self, body, subst, visited, trace, depth):
        if not body:
            return True
        literal = body[0]
        rest = body[1:]
        indent = "  " * depth
        if literal[0] == "not":
            ground = instantiate(literal[1:], subst)
            if any(is_variable(a) for a in ground[1:]):
                trace.append(f"{indent}cannot test unbound negation "
                             f"{literal_text(literal)}")
                return False
            if ground in self.facts:
                trace.append(f"{indent}negation failed: "
                             f"{literal_text(ground)} is a fact")
                return False
            trace.append(f"{indent}negation holds: no fact " f"{literal_text(ground)}")
            return self.prove_body(rest, subst, visited, trace, depth)

        matched = False
        for fact in sorted(self.facts, key=str):
            extended = unify(literal, fact, subst)
            if extended is None:
                continue
            matched = True
            if self.prove_body(rest, extended, visited, trace, depth):
                return True
        if matched:
            return False
        ground = instantiate(literal, subst)
        if any(is_variable(a) for a in ground[1:]):
            return False
        if not self.prove_goal(ground, visited, trace, depth):
            return False
        return self.prove_body(rest, subst, visited, trace, depth)

def timetable_rules():
    return [ Rule("requires-lab-room", ("requires_room_type", "?s", "lab"),
             (("kind", "?s", "lab"),), priority=1),
        Rule("requires-lecture-room", ("requires_room_type", "?s", "lecture"),
             (("kind", "?s", "theory"),), priority=1),
        Rule("feasible-theory", ("feasible", "?s", "?d", "?p", "?r"),
             (("kind", "?s", "theory"), ("teacher_of", "?s", "?t"),
              ("section_of", "?s", "?sec"),
              ("room_type", "?r", "lecture"),
              ("slot", "?d", "?p"),
              ("not", "busy_teacher", "?t", "?d", "?p"),
              ("not", "busy_section", "?sec", "?d", "?p"),
              ("not", "busy_room", "?r", "?d", "?p")), priority=2),
        Rule("feasible-lab", ("feasible", "?s", "?d", "?p", "?r"),
             (("kind", "?s", "lab"), ("teacher_of", "?s", "?t"),
              ("section_of", "?s", "?sec"),
              ("room_type", "?r", "lab"),
              ("lab_start", "?d", "?p"),
              ("next_period", "?p", "?p2"),
              ("not", "busy_teacher", "?t", "?d", "?p"),
              ("not", "busy_teacher", "?t", "?d", "?p2"),
              ("not", "busy_section", "?sec", "?d", "?p"),
              ("not", "busy_section", "?sec", "?d", "?p2"),
              ("not", "busy_room", "?r", "?d", "?p"),
              ("not", "busy_room", "?r", "?d", "?p2")), priority=2),
        Rule("recommended-morning", ("recommended", "?s", "?d", "?p", "?r"),
             (("feasible", "?s", "?d", "?p", "?r"), ("morning", "?p")), priority=3),
        # The next two rules are deliberately cyclic. Backward chaining
        # must stop through the visited goal set, not loop forever.
        Rule("preferred-from-recommended", ("preferred", "?s", "?d", "?p", "?r"),
             (("recommended", "?s", "?d", "?p", "?r"),), priority=3),
        Rule("recommended-from-preferred", ("recommended", "?s", "?d", "?p", "?r"),
             (("preferred", "?s", "?d", "?p", "?r"),), priority=3),
        Rule("verdict-accept-morning", ("verdict", "?s", "?d", "?p", "accept"),
             (("kind", "?s", "theory"), ("slot", "?d", "?p"),
              ("morning", "?p")), priority=3),
        Rule("verdict-reject-teacher-overload", ("verdict", "?s", "?d", "?p", "reject"),
             (("teacher_of", "?s", "?t"), ("slot", "?d", "?p"),
              ("teacher_day_load", "?t", "?d", "?load"),
              ("overloaded", "?load")), priority=8),
    ]

def build_fact_base(sessions, assignment, lecture_rooms, lab_rooms, only_section=None):
    kb = KnowledgeBase(timetable_rules())
    by_id = {s.id: s for s in sessions}
    for room in lecture_rooms:
        kb.tell(("room_type", room, "lecture"))
    for room in lab_rooms:
        kb.tell(("room_type", room, "lab"))
    for day in range(6):
        for period in range(6):
            kb.tell(("slot", day, period))
            if period in (0, 2, 4):
                kb.tell(("lab_start", day, period))
            if period < 3:
                kb.tell(("morning", period))
    for period in range(5):
        kb.tell(("next_period", period, period + 1))
    for load in (3, 4, 5, 6):
        kb.tell(("overloaded", load))

    teacher_day_load = {}
    for sid, (day, start, room) in assignment.items():
        s = by_id[sid]
        for k in range(s.duration):
            p = start + k
            kb.tell(("busy_teacher", s.teacher, day, p))
            kb.tell(("busy_section", s.section, day, p))
            kb.tell(("busy_room", room, day, p))
            key = (s.teacher, day)
            teacher_day_load[key] = teacher_day_load.get(key, 0) + 1
    for (teacher, day), load in teacher_day_load.items():
        kb.tell(("teacher_day_load", teacher, day, load))

    for s in sessions:
        if only_section is not None and s.section != only_section:
            continue
        kb.tell(("kind", s.id, s.kind))
        kb.tell(("teacher_of", s.id, s.teacher))
        kb.tell(("section_of", s.id, s.section))
        kb.tell(("course_of", s.id, s.code))
    return kb
