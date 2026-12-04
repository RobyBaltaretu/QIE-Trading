#!/usr/bin/env python3
"""E09 approximate line coverage without the coverage package.

Runs pytest in-process under sys.settrace/threading.settrace and counts executed
lines for production files (qie-paper, qie-research, trader-*). Executable lines
are derived from compiled code objects (co_lines). Output:
/tmp/qie-audit-E09/line_coverage.json
Run from the repository root:
  python3 docs/audit/multidisciplinary/scripts/E09_line_coverage.py
"""

import json
import os
import sys
import threading
import types

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", "..", ".."))
PROD_DIRS = ("qie-paper", "qie-research") + tuple(
    d for d in os.listdir(ROOT) if d.startswith("trader-"))
HITS = {}


def production(path):
    if not path or not path.endswith(".py"):
        return False
    rel = os.path.relpath(os.path.abspath(path), ROOT)
    return rel.split(os.sep)[0] in PROD_DIRS


def tracer(frame, event, arg):
    path = frame.f_code.co_filename
    if not production(path):
        return None
    lines = HITS.setdefault(os.path.abspath(path), set())
    lines.add(frame.f_lineno)

    def local(frame, event, arg):
        if event == "line":
            lines.add(frame.f_lineno)
        return local
    return local


def executable_lines(path):
    with open(path, encoding="utf-8") as source:
        code = compile(source.read(), path, "exec")
    result, stack = set(), [code]
    while stack:
        item = stack.pop()
        for _, _, line in item.co_lines():
            if line is not None:
                result.add(line)
        stack.extend(c for c in item.co_consts if isinstance(c, types.CodeType))
    return result


def main():
    import pytest
    os.chdir(ROOT)
    threading.settrace(tracer)
    sys.settrace(tracer)
    code = pytest.main(["-q", "-p", "no:cacheprovider", "tests", "audit-tests", "--no-header",
                        "--deselect", "tests/test_repo.py::Repo::test_no_em_dashes_and_no_personal_email",
                        "--deselect", "tests/test_repo.py::Repo::test_root_matches_the_reel"])
    sys.settrace(None)
    threading.settrace(None)
    report = []
    for folder in PROD_DIRS:
        for name in sorted(os.listdir(os.path.join(ROOT, folder))):
            if not name.endswith(".py"):
                continue
            path = os.path.join(ROOT, folder, name)
            exe = executable_lines(path)
            hit = HITS.get(path, set()) & exe
            report.append({"file": "%s/%s" % (folder, name), "executable": len(exe),
                           "executed": len(hit),
                           "pct": round(100.0 * len(hit) / len(exe), 1) if exe else None})
    os.makedirs("/tmp/qie-audit-E09", exist_ok=True)
    with open("/tmp/qie-audit-E09/line_coverage.json", "w", encoding="utf-8") as out:
        json.dump({"pytest_exit": int(code), "files": report}, out, indent=1)
    for row in report:
        print("%6s%%  %5d/%-5d %s" % (row["pct"], row["executed"], row["executable"], row["file"]))


if __name__ == "__main__":
    main()
