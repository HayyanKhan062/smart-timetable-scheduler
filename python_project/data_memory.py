import sys
import tracemalloc

def deep_size(obj, seen=None):
    if seen is None:
        seen = set()
    if id(obj) in seen:
        return 0
    seen.add(id(obj))
    size = sys.getsizeof(obj)
    if isinstance(obj, dict):
        for key, value in obj.items():
            size += deep_size(key, seen) + deep_size(value, seen)
    elif isinstance(obj, (list, tuple, set)):
        for item in obj:
            size += deep_size(item, seen)
    return size

def memory_report(data, sessions):
    tracemalloc.start()
    teachers = set(s.teacher for s in sessions)
    sections = set(s.section for s in sessions)
    by_section = {}
    for s in sessions:
        by_section.setdefault(s.section, []).append(s.id)
    current, peak = tracemalloc.get_traced_memory()
    tracemalloc.stop()
    return { "courses": len(data["courses"]), "sessions": len(sessions),
        "teachers": len(teachers),
        "sections": len(sections),
        "data_kb": deep_size(data) / 1024,
        "index_kb": deep_size(by_section) / 1024,
        "traced_current_kb": current / 1024,
        "traced_peak_kb": peak / 1024,
    }
