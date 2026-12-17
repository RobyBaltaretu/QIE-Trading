#!/usr/bin/env python3
"""E07 - Reproducciones aisladas de hallazgos estructurales (sin red, sin secretos).

Todo se ejecuta en /tmp/qie-audit-E07/. Importa el codigo del repo igual que
tests/_load.py (spec_from_file_location), sin modificarlo.

  R1  readiness_registry.record: carrera entre procesos -> cadena hash rota.
  R2  ProcessLock: el lock del dashboard impide 'kill-switch' (mismo fichero).
  R3  ProcessLock: carrera TOCTOU al limpiar un lock obsoleto (dos titulares).
  R4  Reserva BOUND huerfana: validate_and_bind compromete reservations.sqlite3
      y luego register_intent falla en oms.sqlite3 (no hay transaccion comun).
  R5  _flags(): owner_authorized siempre True; preflight_ready nunca True.

Uso: python3 -I E07_repro.py <raiz_repo>
"""

import datetime
import importlib.util
import json
import multiprocessing
import os
import shutil
import sys
import time

ROOT = os.path.abspath(sys.argv[1] if len(sys.argv) > 1 else ".")
WORK = "/tmp/qie-audit-E07/repro"
UTC = datetime.timezone.utc


def load(folder, name):
    spec = importlib.util.spec_from_file_location(
        "e07_" + folder.replace("-", "_") + "_" + name, os.path.join(ROOT, folder, name + ".py"))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


# ---------------------------------------------------------------- R1
def _writer(args):
    root, path, worker, count, barrier_at = args
    sys.argv = [sys.argv[0], root]
    registry = load("qie-paper", "readiness_registry")
    while time.time() < barrier_at:
        pass
    errors = 0
    for index in range(count):
        connection = registry.connect(path)
        try:
            registry.record(connection, "FX", "VERIFIED", ("%064x" % (worker * 100000 + index)),
                            "/tmp/qie-audit-E07/fake-artifact.json",
                            datetime.datetime.now(UTC))
        except Exception:
            errors += 1
        finally:
            connection.close()
    return errors


def r1():
    registry = load("qie-paper", "readiness_registry")
    results = []
    for trial in range(5):
        path = os.path.join(WORK, "readiness-race-%d.sqlite3" % trial)
        for suffix in ("", "-wal", "-shm"):
            if os.path.exists(path + suffix):
                os.unlink(path + suffix)
        registry.connect(path).close()
        start = time.time() + 1.0
        with multiprocessing.get_context("spawn").Pool(4) as pool:
            errors = pool.map(_writer, [(ROOT, path, w, 50, start) for w in range(4)])
        connection = registry.connect(path)
        rows = connection.execute("SELECT COUNT(*), COUNT(DISTINCT previous_hash) FROM readiness_events").fetchone()
        try:
            registry.verify(connection)
            chain = "OK"
        except registry.ReadinessRegistryError as exc:
            chain = "ROTA: %s" % exc
        try:
            registry.latest(connection, datetime.datetime.now(UTC))
            latest = "OK"
        except registry.ReadinessRegistryError:
            latest = "latest() FALLA -> todos los gates de readiness quedan bloqueados"
        connection.close()
        results.append({"trial": trial, "rows": rows[0], "distinct_previous": rows[1],
                        "writer_errors": sum(errors), "chain": chain, "latest": latest})
    return results


# ---------------------------------------------------------------- R2/R3
def r2():
    lock_module = load("qie-paper", "process_lock")
    cli_module = load("qie-paper", "operator_cli")
    path = os.path.join(WORK, "runtime", "qie-paper.lock")
    if os.path.exists(path):
        os.unlink(path)
    modules = cli_module._modules()
    modules["runtime"].default_root = lambda: os.path.realpath(os.path.dirname(path))
    cli_module._modules = lambda: modules
    dashboard_lock = lock_module.ProcessLock(path).acquire()   # 'dashboard' lo mantiene
    try:
        # Exercise the actual CLI, rather than assuming it must acquire this lock.
        try:
            import contextlib
            import io
            with contextlib.redirect_stdout(io.StringIO()):
                result = cli_module.main(["--runtime-root", os.path.realpath(os.path.dirname(path)),
                                          "--secret-path", os.path.join(WORK, "unused.dpapi"),
                                          "kill-switch", "--reason", "E07 R2 test"])
            outcome = "kill-switch CLI result=%s" % result
        except Exception as exc:
            outcome = "kill-switch BLOQUEADO: %s" % exc
    finally:
        dashboard_lock.release()
    return outcome


def _stale_contender(args):
    root, path, barrier_at = args
    sys.argv = [sys.argv[0], root]
    lock_module = load("qie-paper", "process_lock")
    original_unlink = os.unlink

    def slow_unlink(target, *a, **k):
        # Ensancha la ventana entre leer el pid obsoleto y borrar el fichero.
        time.sleep(0.05)
        return original_unlink(target, *a, **k)

    os.unlink = slow_unlink
    while time.time() < barrier_at:
        pass
    try:
        held = lock_module.ProcessLock(path).acquire()
        try:
            time.sleep(0.5)  # Keep the OS descriptor alive during contention.
            return "ADQUIRIDO pid=%d" % os.getpid()
        finally:
            held.release()
    except lock_module.ProcessLockError as exc:
        return "rechazado: %s" % exc


def r3():
    path = os.path.join(WORK, "runtime", "stale.lock")
    summary = []
    for trial in range(10):
        with open(path, "w", encoding="ascii") as fh:
            json.dump({"pid": 999999}, fh)   # pid inexistente -> lock obsoleto
        start = time.time() + 0.8
        with multiprocessing.get_context("spawn").Pool(2) as pool:
            outcomes = pool.map(_stale_contender, [(ROOT, path, start)] * 2)
        summary.append(sum(o.startswith("ADQUIRIDO") for o in outcomes))
        if os.path.exists(path):
            os.unlink(path)
    return {"trials": len(summary), "trials_with_two_holders": sum(c == 2 for c in summary),
            "holders_per_trial": summary}


# ---------------------------------------------------------------- R4
def r4():
    reservations = load("qie-paper", "reservations")
    path = os.path.join(WORK, "reservations-orphan.sqlite3")
    for suffix in ("", "-wal", "-shm"):
        if os.path.exists(path + suffix):
            os.unlink(path + suffix)
    connection = reservations.connect(path)
    now = datetime.datetime(2026, 12, 3, 15, 0, tzinfo=UTC)
    risk_hash = "a" * 64
    rid = reservations.derive_reservation_id("rec-1", risk_hash)
    reservations.reserve(connection, rid, "b" * 64, risk_hash, 100, 5000, now,
                         now + datetime.timedelta(minutes=15))

    class Release:  # proyeccion minima que validate_active consulta
        reservation_id = rid
        recommendation_hash = "b" * 64
        risk_decision_hash = risk_hash
        risk_minor = 100
        notional_minor = 5000

    class Intent:
        intent_hash = "c" * 64

    class SyntheticPermit:
        nonce = "1" * 32
        approval_hash = "2" * 64

    reservations.validate_and_bind(connection, Release, Intent, now, SyntheticPermit)

    def register_intent_crashes(*_a, **_k):
        raise OSError("simulated crash / disk error in oms.sqlite3")

    try:  # equivale a execution.submit_once:73-75
        register_intent_crashes()
    except OSError:
        pass
    status = connection.execute("SELECT status, intent_hash FROM paper_risk_reservations").fetchone()
    # Nueva reserva dentro del mismo periodo: el limite 200/16000 sigue consumido.
    outcomes = []
    for label, rec_hash, risk in (("rec-2", "e" * 64, "d" * 64), ("rec-3", "f" * 64, "9" * 64)):
        rid_n = reservations.derive_reservation_id(label, risk)
        try:
            reservations.reserve(connection, rid_n, rec_hash, risk, 100, 5000, now,
                                 now + datetime.timedelta(minutes=15))
            outcomes.append(label + ": aceptada")
        except reservations.PaperReservationError as exc:
            outcomes.append(label + ": rechazada (%s)" % exc)
    second = outcomes
    callers = []
    for current, _dirs, names in os.walk(os.path.join(ROOT, "qie-paper")):
        for name in names:
            if name.endswith(".py"):
                text = open(os.path.join(current, name), encoding="utf-8").read()
                if '["reservations"].release' in text or "reservations.release(" in text:
                    callers.append(name)
    connection.close()
    return {"reservation_after_crash": status, "second_reservation": second,
            "production_callers_of_release": callers}


# ---------------------------------------------------------------- R5
def r5():
    cli = load("qie-paper", "operator_cli")
    modules = cli._modules()
    root = os.path.join(WORK, "flags-runtime")
    os.makedirs(root, exist_ok=True)
    flags = cli._flags(os.path.join(WORK, "no-secret.bin"), root, modules,
                       datetime.datetime.now(UTC))
    runtime = modules["runtime"]
    connections = runtime.open_runtime(os.path.join(WORK, "flags-ledgers"), modules["oms"],
                                       modules["reservations"], modules["risk_ledger"],
                                       modules["observability"], modules["performance"])
    try:
        state = runtime.dashboard_state(connections, flags, datetime.datetime.now(UTC),
                                        modules["oms"], modules["risk_ledger"],
                                        modules["observability"], modules["performance"])
    finally:
        runtime.close_runtime(connections)
    writers = {}
    for kind in ("STREAM", "PREFLIGHT", "UNIVERSE"):
        writers[kind] = []
        for folder in ("qie-paper", "qie-research"):
            for name in os.listdir(os.path.join(ROOT, folder)):
                if name.endswith(".py") and name != "readiness_registry.py":
                    text = open(os.path.join(ROOT, folder, name), encoding="utf-8").read()
                    if "record(" in text and ('"%s"' % kind) in text and "readiness" in text:
                        writers[kind].append(folder + "/" + name)
    return {"flags_without_credentials_or_evidence": flags, "mode": state["mode"],
            "readiness_writers": writers}


if __name__ == "__main__":
    if os.path.isdir(WORK):
        shutil.rmtree(WORK)
    os.makedirs(os.path.join(WORK, "runtime"), exist_ok=True)
    with open("/tmp/qie-audit-E07/fake-artifact.json", "w") as fh:
        fh.write("{}")
    report = {}
    for name, fn in (("R1_readiness_race", r1), ("R2_lock_blocks_kill_switch", r2),
                     ("R3_stale_lock_toctou", r3), ("R4_orphan_bound_reservation", r4),
                     ("R5_flags", r5)):
        started = time.perf_counter()
        try:
            report[name] = fn()
        except Exception as exc:  # registrar, no ocultar
            report[name] = {"error": "%s: %s" % (exc.__class__.__name__, exc)}
        report[name + "_seconds"] = round(time.perf_counter() - started, 3)
        print(name, json.dumps(report[name], default=str)[:900])
    with open("/tmp/qie-audit-E07/repro.json", "w") as fh:
        json.dump(report, fh, indent=1, default=str)
