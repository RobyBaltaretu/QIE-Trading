#!/usr/bin/env python3
"""Merge expert fragments into findings.json, coverage, sources, rules and scores.

Usage: python3 -I scripts/consolidate.py <audit_dir>
Reads _work/{findings,coverage,sources,rules,score}-E??.json and writes
_work/merged-*.json plus a weighted score table to stdout. Pure stdlib.
"""
import glob
import json
import os
import sys

WEIGHTS = {
    "Ventaja cuantitativa y estrategias": 15,
    "Rigor estadístico": 15,
    "Datos y fuentes de información": 15,
    "Ejecución y microestructura": 10,
    "Gestión de riesgos": 15,
    "Arquitectura y calidad de código": 10,
    "Inteligencia financiera e IA": 5,
    "Seguridad y resiliencia": 5,
    "Testing y observabilidad": 5,
    "Viabilidad y experiencia operativa": 5,
}
OWNER = {
    "Ventaja cuantitativa y estrategias": "E01",
    "Rigor estadístico": "E03",
    "Datos y fuentes de información": "E05",
    "Ejecución y microestructura": "E04",
    "Gestión de riesgos": "E06",
    "Arquitectura y calidad de código": "E07",
    "Inteligencia financiera e IA": "E08",
    "Seguridad y resiliencia": "E09",
    "Testing y observabilidad": "E09",
    "Viabilidad y experiencia operativa": "E10",
}


def load(path):
    try:
        with open(path, encoding="utf-8") as handle:
            data = json.load(handle)
    except (OSError, json.JSONDecodeError) as exc:
        print("WARN cannot load %s: %s" % (path, exc), file=sys.stderr)
        return None
    return data


def as_list(data):
    if data is None:
        return []
    if isinstance(data, list):
        return data
    for key in ("findings", "items", "files", "sources", "rules", "scores", "coverage"):
        if isinstance(data.get(key), list):
            return data[key]
    return [data]


def expert_of(path):
    return os.path.basename(path).rsplit("-", 1)[1].split(".")[0]


def main(root):
    work = os.path.join(root, "_work")
    out = {}
    for kind in ("findings", "coverage", "sources", "rules", "score"):
        merged = []
        for path in sorted(glob.glob(os.path.join(work, "%s-E??.json" % kind))):
            for item in as_list(load(path)):
                if isinstance(item, dict):
                    item.setdefault("_source_expert", expert_of(path))
                    merged.append(item)
        out[kind] = merged
        with open(os.path.join(work, "merged-%s.json" % kind), "w", encoding="utf-8") as handle:
            json.dump(merged, handle, ensure_ascii=False, indent=1)
    ids = [f.get("id") for f in out["findings"]]
    dupes = sorted({i for i in ids if ids.count(i) > 1})
    sev = {}
    for f in out["findings"]:
        sev[f.get("severity")] = sev.get(f.get("severity"), 0) + 1
    print("findings:", len(ids), "by severity:", sev, "duplicate ids:", dupes)
    print("coverage entries:", len(out["coverage"]), "sources:", len(out["sources"]),
          "rules:", len(out["rules"]))
    print("\nScores reported:")
    for s in out["score"]:
        print(" ", s.get("_source_expert"), "|", s.get("dimension"), "|",
              s.get("score_0_10", s.get("score")))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1] if len(sys.argv) > 1 else "."))
