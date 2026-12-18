"""Synthetic period reuse probe. No data files or external services."""
import datetime
import importlib.util
from pathlib import Path

path = Path(__file__).resolve().parents[4] / "qie-research" / "experiment_registry.py"
module = importlib.util.spec_from_file_location("registry", path)
reg = importlib.util.module_from_spec(module)
module.loader.exec_module(reg)
now = datetime.datetime(2020, 3, 1, tzinfo=datetime.timezone.utc)
db = reg.connect(":memory:")
try:
    for index in (1, 2, 21):
        name = "synthetic-%d" % index
        spec = reg.ExperimentSpec(reg.REGISTRY_SCHEMA, name, "S", "1", index,
                                  "0.0025", "a"*64, ("%02x" % index)*32, "b"*64, "c"*64)
        if hasattr(spec, "holdout_start"):
            spec = spec._replace(holdout_start="2020-01-01", holdout_end="2020-02-28")
        try:
            reg.register_experiment(db, spec, now)
            reg.record_fold(db, name, "f1", "d"*64, now)
            reg.evaluate_holdout(db, name, "e"*64, now)
            print(name, "ACCEPTED")
        except reg.RegistryError as error:
            print(name, "BLOCKED", error)
finally:
    db.close()
