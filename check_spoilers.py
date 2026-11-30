#!/usr/bin/env python3
"""Independent check that the schedule page contains nothing that looks like a result.

Runs automatically at the end of build.py; can also be run by hand:
    python3 check_spoilers.py site/index.html
Exit code 1 = possible spoiler found.
"""
import re
import sys

# Words/patterns that should never appear anywhere in the schedule page source.
FORBIDDEN = [
    (r"score", "the word 'score'"),
    (r"\bfinal\b", "'final'"),
    (r"\b(OT|SO)\b", "OT/SO marker"),
    (r"overtime|shootout", "overtime/shootout"),
    (r"\bgoals?\b|goalie|scorer", "goal/goalie/scorer"),
    (r"\bwin(s|ner|ning)?\b|\blos(s|t|ses)\b|\bwon\b", "win/loss words"),
    (r"\bsog\b|\bsaves?\b", "shots/saves"),
    (r"recap|condensed|highlight|gamecenter", "recap/highlight links"),
    (r"\bperiod\b|\bclock\b", "period/clock"),
    (r"\b\d{1,2}\s*[-–—]\s*\d{1,2}\b", "something like a score (e.g. 3-2)"),
    (r"api-web\.nhle\.com|/v1/(score|gamecenter|standings)", "live API calls"),
    (r"\bstandings?\b|\bpoints?\b|\bpts\b", "standings/points"),
]


def check(path: str) -> list:
    with open(path, encoding="utf-8") as f:
        html = f.read()
    problems = []
    for pattern, label in FORBIDDEN:
        for m in re.finditer(pattern, html, flags=re.IGNORECASE):
            ctx = html[max(0, m.start() - 40): m.end() + 40].replace("\n", " ")
            problems.append(f"{label}: …{ctx}…")
            break
    return problems


if __name__ == "__main__":
    target = sys.argv[1] if len(sys.argv) > 1 else "site/index.html"
    found = check(target)
    print("\n".join(found) if found else "OK — no spoilers found")
    sys.exit(1 if found else 0)
