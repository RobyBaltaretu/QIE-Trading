#!/usr/bin/env python3
"""E07 - Analisis estructural estatico (solo lectura) del codigo Python de QIE.

Produce, sin importar ni ejecutar el codigo auditado:
  * inventario de modulos (lineas, funciones, clases, puntos de entrada);
  * complejidad ciclomatica aproximada (McCabe) por funcion;
  * grafo de dependencias por inyeccion ``modules["x"]`` y por carga dinamica;
  * funciones publicas sin llamadores en codigo productivo (candidatas a codigo muerto);
  * manejadores ``except Exception`` / ``except: pass`` y clases que sombrean builtins;
  * referencias de tests a cada modulo.

Uso: python3 -I E07_structure.py <raiz_repo> <salida_json>
"""

import ast
import builtins
import json
import os
import re
import sys

ROOT = os.path.abspath(sys.argv[1] if len(sys.argv) > 1 else ".")
OUT = sys.argv[2] if len(sys.argv) > 2 else "/tmp/qie-audit-E07/structure.json"
PROD_DIRS = [d for d in sorted(os.listdir(ROOT))
             if os.path.isdir(os.path.join(ROOT, d))
             and (d.startswith("qie-") or d.startswith("trader-"))]
BUILTIN_NAMES = set(dir(builtins))


def complexity(node):
    score = 1
    for child in ast.walk(node):
        if isinstance(child, (ast.If, ast.For, ast.While, ast.AsyncFor, ast.IfExp,
                              ast.ExceptHandler, ast.With, ast.AsyncWith, ast.Assert,
                              ast.comprehension, ast.match_case)):
            score += 1
        elif isinstance(child, ast.BoolOp):
            score += len(child.values) - 1
    return score


def analyse(path):
    with open(path, encoding="utf-8") as fh:
        source = fh.read()
    tree = ast.parse(source)
    lines = source.count("\n") + 1
    functions, classes, broad, shadow, injected, entry = [], [], [], [], set(), False
    for node in ast.walk(tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            functions.append({"name": node.name, "line": node.lineno,
                              "length": (node.end_lineno or node.lineno) - node.lineno + 1,
                              "complexity": complexity(node),
                              "args": len(node.args.args) + len(node.args.kwonlyargs)})
        elif isinstance(node, ast.ClassDef):
            classes.append({"name": node.name, "line": node.lineno})
            if node.name in BUILTIN_NAMES:
                shadow.append({"name": node.name, "line": node.lineno})
        elif isinstance(node, ast.ExceptHandler):
            kind = None
            if node.type is None:
                kind = "bare"
            elif isinstance(node.type, ast.Name) and node.type.id in {"Exception", "BaseException"}:
                kind = node.type.id
            if kind:
                swallowed = all(isinstance(stmt, ast.Pass) for stmt in node.body)
                broad.append({"line": node.lineno, "kind": kind, "swallowed": swallowed})
        elif isinstance(node, ast.Subscript):
            if (isinstance(node.value, ast.Name) and node.value.id == "modules"
                    and isinstance(node.slice, ast.Constant) and isinstance(node.slice.value, str)):
                injected.add(node.slice.value)
        elif isinstance(node, ast.If):
            test = node.test
            if (isinstance(test, ast.Compare) and isinstance(test.left, ast.Name)
                    and test.left.id == "__name__"):
                entry = True
    return {"lines": lines, "functions": functions, "classes": classes,
            "broad_excepts": broad, "builtin_shadowing": shadow,
            "injected_modules": sorted(injected), "has_main": entry,
            "source": source}


def main():
    modules = {}
    for directory in PROD_DIRS:
        for name in sorted(os.listdir(os.path.join(ROOT, directory))):
            if name.endswith(".py"):
                rel = directory + "/" + name
                modules[rel] = analyse(os.path.join(ROOT, rel))
    # Production call-site search for public functions (attribute access or name).
    corpus = {rel: data["source"] for rel, data in modules.items()}
    tests_corpus = {}
    for base in ("tests", "audit-tests"):
        folder = os.path.join(ROOT, base)
        for current, _dirs, names in os.walk(folder):
            for name in names:
                if name.endswith(".py"):
                    path = os.path.join(current, name)
                    with open(path, encoding="utf-8") as fh:
                        tests_corpus[os.path.relpath(path, ROOT)] = fh.read()
    unused = []
    for rel, data in modules.items():
        for fn in data["functions"]:
            name = fn["name"]
            if name.startswith("_") or name in {"main"}:
                continue
            pattern = re.compile(r"(\.|\b)%s\s*\(|\.%s\b|\b%s\b(?!\s*\()" % (name, name, name))
            used_prod = False
            for other_rel, text in corpus.items():
                hits = [m for m in re.finditer(r"\b%s\b" % re.escape(name), text)]
                if other_rel == rel:
                    hits = [m for m in hits if not text[max(0, m.start() - 4):m.start()].endswith("def ")]
                if hits:
                    used_prod = True
                    break
            used_tests = any(re.search(r"\b%s\b" % re.escape(name), text)
                             for text in tests_corpus.values())
            if not used_prod:
                unused.append({"module": rel, "function": name, "line": fn["line"],
                               "referenced_by_tests": used_tests})
    # Test references per module (by load("folder","name") or path string).
    test_refs = {}
    for rel in modules:
        folder, filename = rel.split("/")
        stem = filename[:-3]
        refs = [t for t, text in tests_corpus.items()
                if re.search(r"""["']%s["']\s*,\s*["']%s["']""" % (re.escape(folder), re.escape(stem)), text)
                or (folder + "/" + filename) in text]
        test_refs[rel] = sorted(refs)
    # Duplicated helper names across modules (e.g. _utc, _hash, _canonical).
    helper_counts = {}
    for rel, data in modules.items():
        for fn in data["functions"]:
            helper_counts.setdefault(fn["name"], set()).add(rel)
    duplicated = {name: sorted(rels) for name, rels in helper_counts.items()
                  if len(rels) >= 4}
    summary = {
        "root": ROOT,
        "modules": {rel: {k: v for k, v in data.items() if k != "source"}
                    for rel, data in modules.items()},
        "unused_public_functions": unused,
        "test_references": test_refs,
        "duplicated_helper_names": duplicated,
    }
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    with open(OUT, "w", encoding="utf-8") as fh:
        json.dump(summary, fh, indent=1, sort_keys=True)
    # Console summary.
    total_lines = sum(d["lines"] for d in modules.values())
    all_fn = [(rel, f) for rel, d in modules.items() for f in d["functions"]]
    print("modules=%d lines=%d functions=%d" % (len(modules), total_lines, len(all_fn)))
    for prefix in ("qie-research", "qie-paper", "trader-"):
        subset = [(r, f) for r, f in all_fn if r.startswith(prefix)]
        lines = sum(d["lines"] for r, d in modules.items() if r.startswith(prefix))
        cc = [f["complexity"] for _r, f in subset]
        print("%-12s files=%d lines=%d functions=%d cc_mean=%.2f cc>10=%d cc>20=%d" % (
            prefix, sum(1 for r in modules if r.startswith(prefix)), lines, len(subset),
            sum(cc) / max(1, len(cc)), sum(c > 10 for c in cc), sum(c > 20 for c in cc)))
    print("\nTop-20 complejidad:")
    for rel, f in sorted(all_fn, key=lambda x: -x[1]["complexity"])[:20]:
        print("  %3d  %4d lin  %s:%d %s" % (f["complexity"], f["length"], rel, f["line"], f["name"]))
    print("\nexcept Exception/bare:")
    for rel, d in modules.items():
        for b in d["broad_excepts"]:
            print("  %s:%d %s%s" % (rel, b["line"], b["kind"], " (pass)" if b["swallowed"] else ""))
    print("\nClases que sombrean builtins:")
    for rel, d in modules.items():
        for s in d["builtin_shadowing"]:
            print("  %s:%d %s" % (rel, s["line"], s["name"]))
    print("\nPuntos de entrada __main__:")
    print("  " + ", ".join(rel for rel, d in modules.items() if d["has_main"]))
    print("\nFunciones publicas sin llamador productivo (%d):" % len(unused))
    for item in unused:
        print("  %s:%d %s%s" % (item["module"], item["line"], item["function"],
                                " [solo tests]" if item["referenced_by_tests"] else " [sin tests]"))
    print("\nModulos sin referencia directa en tests:")
    for rel, refs in test_refs.items():
        if not refs:
            print("  " + rel)
    print("\nHelpers duplicados (>=4 modulos):")
    for name, rels in sorted(duplicated.items(), key=lambda x: -len(x[1])):
        print("  %-14s %d modulos" % (name, len(rels)))


if __name__ == "__main__":
    main()
