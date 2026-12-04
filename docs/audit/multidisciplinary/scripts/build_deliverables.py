#!/usr/bin/env python3
"""Build findings.json, 15/19/20 tables from expert fragments plus committee decisions.

Usage: python3 -I scripts/build_deliverables.py <audit_dir>
Pure stdlib. Re-runnable: it only reads _work/ and _shared/ and rewrites outputs.
"""
import collections
import json
import os
import sys

COMMIT = "0c8ad5b99e0a1ec67931d8dd36df8a96af5583c7"

# Committee clusters: consolidated issue -> (title, committee severity, status,
# member finding ids, reviewers, phase, note)
CLUSTERS = [
    ("C01", "El replay certifica una estrategia de 10-15 min distinta de la que ejecutaría el paper (bracket day sin salida por tiempo)",
     "P0", "confirmado", ["QIE-AUD-100", "QIE-AUD-200", "QIE-AUD-308"], ["E01", "E02", "E03", "coordinador"], "A",
     "E01 lo calificó P0; E02 y E03, P1. El comité adopta P0: invalida fundamentalmente cualquier resultado de certificación (definición P0 del encargo)."),
    ("C02", "El Risk Gateway nunca se invoca: PASS_RESEARCH codificado en paper_orchestrator.py:123",
     "P0", "confirmado", ["QIE-AUD-600", "QIE-AUD-706"], ["E06", "E07", "coordinador"], "A",
     "Latente: hoy no explotable porque el envío no está cableado (QIE-AUD-404), pero bloquea cualquier promoción a paper. Reservas y preflight cubren parte del control (riesgo agregado, exposición bruta); no cubren frescura de cotización, spread ni riesgo diario desconocido."),
    ("C03", "Sin cierre intradía ni cancelación al expirar: posición puede quedar overnight y sin stop",
     "P1", "confirmado", ["QIE-AUD-201", "QIE-AUD-402", "QIE-AUD-602"], ["E02", "E04", "E06"], "A",
     "La expiración de las patas 'day' al cierre se apoya en documentación A para la entrada y en evidencia D para las patas; debe confirmarse en paper con 1 acción."),
    ("C04", "Las liquidaciones nunca llegan al risk ledger y el OMS no tiene fuente de verdad de cantidades: límites diario/semanal/drawdown/hard stop inoperantes",
     "P1", "confirmado", ["QIE-AUD-601", "QIE-AUD-405"], ["E04", "E06", "coordinador"], "A", ""),
    ("C05", "Límites que solo paran tras rebasarse y riesgo planificado ≠ pérdida máxima (costes, gaps, halts)",
     "P1", "confirmado", ["QIE-AUD-603", "QIE-AUD-605"], ["E06", "E04"], "A", ""),
    ("C06", "Ruta heredada LLM→Alpaca MCP publicada como plugin, fuera de todos los controles de QIE y capaz de operar en real",
     "P1", "confirmado", ["QIE-AUD-604", "QIE-AUD-705", "QIE-AUD-800", "QIE-AUD-801", "QIE-AUD-905", "QIE-AUD-213"], ["E02", "E06", "E07", "E08", "E09"], "A",
     "Desacuerdo legítimo: podría tratarse como P0 (vía a órdenes reales en un proyecto que las prohíbe). Se mantiene P1 porque exige configuración deliberada (claves live + ALPACA_PAPER_TRADE=false) y aprobación 'Allow once'; corrección trivial y primera de la Fase A."),
    ("C07", "Panel 'solo loopback' publicado por el túnel cloudflared de KOGNIT, sin validación de Host y con 9/10 endpoints sin autenticación",
     "P1", "probable", ["QIE-AUD-900", "QIE-AUD-1002"], ["E09", "E10", "coordinador"], "A",
     "Escala a P0 si el túnel no tiene Cloudflare Access delante: la configuración del túnel no está en el repo. Además rompe el aislamiento declarado respecto a KOGNIT."),
    ("C08", "La autorización del propietario no autentica a ningún humano (SHA-256 sin clave de una frase pública; owner_authorized=True fijo)",
     "P1", "confirmado", ["QIE-AUD-901", "QIE-AUD-704"], ["E09", "E07", "coordinador"], "A", ""),
    ("C09", "Kill switch inutilizable con el panel abierto, lock con carrera, ledger manipulable y reloj adelantado ignoran el kill switch",
     "P1", "confirmado", ["QIE-AUD-702", "QIE-AUD-903", "QIE-AUD-703"], ["E07", "E09", "coordinador"], "A", ""),
    ("C10", "Ciclo de orden frágil: carrera cancel/fill, eventos no mapeables tumban el stream, POST ambiguo queda en SUBMITTING, evento venenoso, verificación bracket manual",
     "P1", "confirmado", ["QIE-AUD-400", "QIE-AUD-401", "QIE-AUD-902", "QIE-AUD-904", "QIE-AUD-410"], ["E04", "E09"], "C", ""),
    ("C11", "Un minuto IEX sin operaciones se trata como hueco irreparable: el stream muere tras 5 barras",
     "P1", "confirmado", ["QIE-AUD-500"], ["E05", "E04"], "C", ""),
    ("C12", "No existe cadena en vivo: features/régimen/señal solo en replay; propuesta, universo y catalizadores son JSON manuales sin productor",
     "P1", "confirmado", ["QIE-AUD-204", "QIE-AUD-700", "QIE-AUD-203", "QIE-AUD-501", "QIE-AUD-806", "QIE-AUD-108"], ["E01", "E02", "E05", "E07", "E08"], "B", ""),
    ("C13", "Universo incompatible con 1 acción entera y 50 EUR por símbolo (SPY/QQQ/AAPL/MSFT/NVDA inoperables) y desconectado del pipeline",
     "P1", "confirmado", ["QIE-AUD-106", "QIE-AUD-202", "QIE-AUD-1000", "QIE-AUD-710"], ["E01", "E02", "E06", "E07", "E10"], "B", ""),
    ("C14", "Diseño de certificación: conjunción de folds de 63 sesiones sin potencia, alpha 0,0025 inerte, stress de costes duplicado, holdout reutilizable, estabilidad vacía, certificación de JSON editable",
     "P1", "confirmado", ["QIE-AUD-305", "QIE-AUD-300", "QIE-AUD-302", "QIE-AUD-303", "QIE-AUD-102", "QIE-AUD-709"], ["E01", "E03", "E07", "coordinador"], "B",
     "Control negativo: 0 % de 2.000 experimentos aleatorios certifican (no es permisiva). Control positivo: +0,20R/op pasa 0 %; +0,40R/op pasa menos al añadir datos (rechaza ventajas reales)."),
    ("C15", "Simulador optimista y costes irreales: fill limit al precio de apertura, coste fijo ~6 bps, señales no ejecutadas desaparecen",
     "P1", "confirmado", ["QIE-AUD-306", "QIE-AUD-103", "QIE-AUD-101", "QIE-AUD-209"], ["E01", "E02", "E03"], "B", ""),
    ("C16", "Régimen y features mal especificados: el régimen mide volatilidad; features homónimas con fórmulas distintas; RVOL sesgado",
     "P1", "confirmado", ["QIE-AUD-104", "QIE-AUD-105", "QIE-AUD-211", "QIE-AUD-807"], ["E01", "E02", "E08"], "B", ""),
    ("C17", "Inviabilidad estadística y económica con 200 EUR y ≤1 operación por sesión (300 operaciones ≈ 2,5-3,3 años; detecta solo ≥0,11R)",
     "P1", "probable", ["QIE-AUD-1003", "QIE-AUD-107", "QIE-AUD-112"], ["E01", "E03", "E06", "E10"], "B", ""),
    ("C18", "Cadena hash de readiness se rompe con escritores concurrentes y bloquea todos los gates",
     "P1", "confirmado", ["QIE-AUD-701"], ["E07"], "C", "Revisión por un solo experto; reproducido 5/5."),
]


def load(path):
    with open(path, encoding="utf-8") as handle:
        return json.load(handle)


def md_escape(text):
    return str(text if text is not None else "").replace("|", "\\|").replace("\n", " ")


def main(root):
    work = os.path.join(root, "_work")
    findings = load(os.path.join(work, "merged-findings.json"))
    by_id = {f["id"]: f for f in findings}
    cluster_of = {}
    for cid, _title, sev, status, members, reviewers, phase, note in CLUSTERS:
        for member in members:
            if member not in by_id:
                print("WARN cluster %s references unknown %s" % (cid, member), file=sys.stderr)
            cluster_of[member] = (cid, sev)
    for finding in findings:
        cid = cluster_of.get(finding["id"])
        finding["committee_cluster"] = cid[0] if cid else None
        finding["committee_severity"] = cid[1] if cid else finding.get("severity")
    out = {
        "audit": "QIE multidisciplinary independent audit",
        "commit": COMMIT,
        "generated_by": "scripts/build_deliverables.py",
        "counts": {
            "findings": len(findings),
            "by_expert_severity": dict(collections.Counter(f.get("severity") for f in findings)),
            "by_committee_severity": dict(collections.Counter(f["committee_severity"] for f in findings)),
            "by_status": dict(collections.Counter(f.get("status") for f in findings)),
        },
        "clusters": [
            {"id": c[0], "title": c[1], "committee_severity": c[2], "status": c[3],
             "members": c[4], "reviewers": c[5], "roadmap_phase": c[6], "note": c[7]}
            for c in CLUSTERS
        ],
        "findings": findings,
    }
    with open(os.path.join(root, "findings.json"), "w", encoding="utf-8") as handle:
        json.dump(out, handle, ensure_ascii=False, indent=1)

    # 15 — consolidated table of every finding
    sev_order = {"P0": 0, "P1": 1, "P2": 2, "P3": 3}
    rows = sorted(findings, key=lambda f: (sev_order.get(f["committee_severity"], 9), f["id"]))
    lines = ["| ID | Experto | Sev. experto | Sev. comité | Estado | Clúster | Título | Ubicación |", "|---|---|---|---|---|---|---|---|"]
    for f in rows:
        lines.append("| %s | %s | %s | %s | %s | %s | %s | `%s` |" % (
            f["id"], f.get("_source_expert"), f.get("severity"), f["committee_severity"],
            md_escape(f.get("status")), f["committee_cluster"] or "—",
            md_escape(f.get("title")), md_escape(f.get("location"))[:120]))
    with open(os.path.join(work, "table-findings.md"), "w", encoding="utf-8") as handle:
        handle.write("\n".join(lines) + "\n")

    # 19 — sources
    sources = load(os.path.join(work, "merged-sources.json"))
    seen = {}
    for s in sources:
        key = s.get("url")
        seen.setdefault(key, {"item": s, "experts": set()})["experts"].add(s.get("_source_expert"))
    lines = ["| Nivel | Fuente (URL) | Autor/organización | Fecha | Afirmación respaldada | Leída | Expertos | Limitaciones |", "|---|---|---|---|---|---|---|---|"]
    for url, entry in sorted(seen.items(), key=lambda kv: (str(kv[1]["item"].get("level")), str(kv[0]))):
        s = entry["item"]
        lines.append("| %s | %s | %s | %s | %s | %s | %s | %s |" % (
            md_escape(s.get("level")), md_escape(url), md_escape(s.get("author_or_org")),
            md_escape(s.get("date")), md_escape(s.get("claim_supported"))[:220],
            "sí" if s.get("accessed") else "no", ",".join(sorted(entry["experts"])),
            md_escape(s.get("limitations"))[:160]))
    with open(os.path.join(work, "table-sources.md"), "w", encoding="utf-8") as handle:
        handle.write("\n".join(lines) + "\n")
    level_counts = collections.Counter(str(e["item"].get("level")) for e in seen.values())
    accessed = sum(1 for e in seen.values() if e["item"].get("accessed"))

    # 20 — coverage per file (best status across experts)
    coverage = load(os.path.join(work, "merged-coverage.json"))
    rank = {"completo": 3, "parcial": 2, "muestreo": 1, "no revisado": 0}
    per_file = {}
    for c in coverage:
        path = c.get("file")
        entry = per_file.setdefault(path, {"status": "no revisado", "experts": set(), "findings": set(), "lines": []})
        if rank.get(c.get("status"), 0) > rank.get(entry["status"], 0):
            entry["status"] = c.get("status")
        entry["experts"].add(c.get("_source_expert"))
        entry["findings"].update(c.get("findings") or [])
        if c.get("lines_reviewed"):
            entry["lines"].append("%s:%s" % (c.get("_source_expert"), c.get("lines_reviewed")))
    inventory = load(os.path.join(root, "_shared", "inventory.json"))["files"]
    lines = ["| Archivo | Líneas | Criticidad | Mejor estado | Expertos | Líneas revisadas | Hallazgos |", "|---|---|---|---|---|---|---|"]
    status_counter = collections.Counter()
    crit_counter = collections.defaultdict(collections.Counter)
    for item in inventory:
        path = item["path"]
        entry = per_file.get(path)
        status = entry["status"] if entry else "no revisado"
        if path.startswith("tests/fixtures/"):
            status = entry["status"] if entry else "fixture (integridad por hash)"
        status_counter[status] += 1
        crit_counter[item["criticality"]][status] += 1
        lines.append("| `%s` | %d | %s | %s | %s | %s | %s |" % (
            path, item["lines"], item["criticality"], status,
            ",".join(sorted(entry["experts"])) if entry else "—",
            md_escape("; ".join(entry["lines"]))[:120] if entry else "—",
            ", ".join(sorted(entry["findings"]))[:120] if entry else "—"))
    with open(os.path.join(work, "table-coverage.md"), "w", encoding="utf-8") as handle:
        handle.write("\n".join(lines) + "\n")
    summary = {
        "status_counts": dict(status_counter),
        "by_criticality": {k: dict(v) for k, v in crit_counter.items()},
        "sources_unique": len(seen), "sources_accessed": accessed,
        "sources_by_level": dict(level_counts),
    }
    with open(os.path.join(work, "coverage-summary.json"), "w", encoding="utf-8") as handle:
        json.dump(summary, handle, ensure_ascii=False, indent=1)
    print(json.dumps(out["counts"], ensure_ascii=False))
    print(json.dumps(summary, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1] if len(sys.argv) > 1 else "."))
