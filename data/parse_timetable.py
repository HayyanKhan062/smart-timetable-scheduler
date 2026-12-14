"""Parse the official Fall 2026 CS timetable text into a structured dataset.

Source PDF: COMSATS Islamabad, Department of Computer Science,
Time Table Undergraduate Programme Fall 2026 (15 pages).
Input text was produced with: pdftotext -layout <pdf> timetable_raw.txt

Each section block ends with a course table:
    BCS 1a   CSC103 - Programming Fundamentals    4 (3 1)    Mr. Rizwan Rashid
    BCS 1a   CSC103 - Programming Fundamentals    LAB        Anayat Ullah

We extract those rows. Rows whose instructor is HYBRID / TA / SEMINAR-only or
whose text layer is truncated are kept only when section, code and instructor
are all readable; the README documents this provenance honestly.
"""
import json
import re
from collections import Counter, defaultdict
from pathlib import Path

HERE = Path(__file__).parent
RAW = (HERE / "timetable_raw.txt").read_text(errors="ignore")

ROW = re.compile(
    r"^\s*(BCS|BSE|BAI|BDS|BCT)\s+(\d+[a-zA-Z]?)\s+"
    r"([A-Z]{2,4}\d{3}[A-Z]?)\s*-\s*(.+?)\s{2,}"
    r"(LAB|SEMINAR|\d\s*\(\d\s*\d\)|\d)\s+(.+?)\s*$"
)

LECTURE_ROOMS = ["105", "106", "107", "108", "109", "110", "111", "112",
                 "206", "207", "208", "209", "210", "211", "212",
                 "G-05", "G-06", "G-07", "G-08", "B-09", "B-10", "307"]
LAB_ROOMS = ["CL-2", "CL-5", "CL-6", "CL-7", "CL-8", "CL-9", "CL-10",
             "CL-11", "CL-12", "CL-13", "CL-14", "CL-15"]


def clean_teacher(name: str) -> str:
    name = re.sub(r"\s*\(VF\)\s*", "", name).strip()
    name = re.sub(r"\s+", " ", name)
    return name


def main() -> None:
    rows = []
    for line in RAW.splitlines():
        m = ROW.match(line)
        if not m:
            continue
        program, sec, code, title, credits, instructor = m.groups()
        instructor = clean_teacher(instructor)
        title = re.sub(r"\s+", " ", title).strip(" -")
        if instructor.upper() in {"HYBRID", "TA", "ONLINE CLASSES"}:
            continue
        if len(title) < 4 or len(instructor) < 4:
            continue
        section = f"{program}-{sec.upper()}"
        is_lab = credits.strip() == "LAB"
        # Weekly sessions: lab = one 3h block, 3+ credit theory = two 1.5h
        # lectures, smaller theory = one lecture. This mirrors the grid.
        if is_lab:
            sessions = 1
        elif credits.strip().startswith(("3", "4")):
            sessions = 2
        else:
            sessions = 1
        rows.append({
            "section": section, "program": program, "code": code,
            "title": title, "teacher": instructor,
            "kind": "lab" if is_lab else "theory", "sessions": sessions,
        })

    # De-duplicate identical rows (merged classes repeat in some blocks).
    seen, unique = set(), []
    for r in rows:
        key = (r["section"], r["code"], r["kind"], r["teacher"])
        if key not in seen:
            seen.add(key)
            unique.append(r)
    rows = unique

    sections = sorted({r["section"] for r in rows})
    teachers = sorted({r["teacher"] for r in rows})
    dataset = {
        "meta": {
            "source": "COMSATS CS Fall 2026 official timetable PDF, course tables parsed with pdftotext",
            "programs": ["BCS", "BSE", "BAI", "BDS", "BCT"],
            "days": ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday"],
            "periods": ["08:30", "10:00", "11:30", "13:00", "14:30", "16:00"],
            "period_minutes": 90,
        },
        "lecture_rooms": LECTURE_ROOMS,
        "lab_rooms": LAB_ROOMS,
        "sections": sections,
        "teachers": teachers,
        "courses": rows,
    }
    out = HERE / "department.json"
    out.write_text(json.dumps(dataset, indent=1))
    total_sessions = sum(r["sessions"] for r in rows)
    print(f"rows={len(rows)} sections={len(sections)} teachers={len(teachers)} "
          f"sessions={total_sessions}")
    print("by program:", dict(Counter(r["program"] for r in rows)))
    print("by kind:", dict(Counter(r["kind"] for r in rows)))
    per_section = Counter()
    for r in rows:
        per_section[r["section"]] += r["sessions"]
    print("sessions per section min/max:", min(per_section.values()), max(per_section.values()))
    load = Counter()
    for r in rows:
        load[r["teacher"]] += r["sessions"]
    print("teacher load max:", load.most_common(5))


if __name__ == "__main__":
    main()
