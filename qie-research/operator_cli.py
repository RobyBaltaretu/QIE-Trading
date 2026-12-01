#!/usr/bin/env python3
"""Local QIE research data operator; never certifies unverified data."""

import argparse
import datetime
import importlib.util
import json
import os


HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)


def _load(path, name):
    location = os.path.join(ROOT, path, name + ".py")
    spec = importlib.util.spec_from_file_location("qie_research_operator_" + name, location)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _timestamp(value):
    try:
        parsed = datetime.datetime.fromisoformat(value.replace("Z", "+00:00"))
    except (AttributeError, ValueError) as exc:
        raise ValueError("timestamp must be timezone-aware ISO-8601") from exc
    if parsed.tzinfo is None or parsed.utcoffset() is None:
        raise ValueError("timestamp must be timezone-aware ISO-8601")
    return parsed.astimezone(datetime.timezone.utc)


def default_dataset_root(environment=None):
    environment = os.environ if environment is None else environment
    base = environment.get("LOCALAPPDATA")
    if not base:
        raise ValueError("LOCALAPPDATA is unavailable")
    return os.path.join(base, "QIE", "datasets")


def fetch_unverified(symbols, start, end, availability_delay_seconds,
                     dataset_root, secret_path, sender, clock, modules):
    credentials = modules["secret_store"].load(
        secret_path, modules["config"].Credentials,
    )
    request = modules["alpaca_adapter"].build_historical_request(
        symbols, start, end,
    )
    pages = modules["alpaca_fetch"].fetch_all(
        request, credentials, sender, clock, modules["alpaca_adapter"],
    )
    parsed_pages = tuple(page.parsed_page for page in pages)
    model = modules["alpaca_dataset"].AvailabilityModel(
        "qie.bar-end-delay.v1", availability_delay_seconds,
        "EVENT_START_PLUS_TIMEFRAME_PLUS_DELAY", False, None,
    )
    created_at = clock()
    dataset = modules["alpaca_dataset"].build_dataset(
        parsed_pages, model, (), created_at,
    )
    stored = modules["dataset_store"].persist_bundle(
        dataset_root, dataset, pages, modules["alpaca_dataset"],
    )
    return {
        "status": "RESEARCH_DATASET_ONLY",
        "dataset_id": dataset.dataset_id,
        "symbols": list(dataset.symbols),
        "bar_count": len(dataset.bars),
        "certification_eligible": False,
        "availability_empirically_verified": False,
        "dataset_manifest_hash": dataset.manifest_hash,
        "bundle_manifest_hash": stored["manifest_hash"],
        "directory": stored["directory"],
    }


def main(argv=None):
    parser = argparse.ArgumentParser(description="QIE local research data operator")
    commands = parser.add_subparsers(dest="command", required=True)
    fetch = commands.add_parser("fetch-historical-unverified")
    fetch.add_argument("--symbol", action="append", required=True)
    fetch.add_argument("--start", required=True)
    fetch.add_argument("--end", required=True)
    fetch.add_argument("--availability-delay-seconds", type=int, default=5)
    fetch.add_argument("--dataset-root")
    fetch.add_argument("--secret-path")
    args = parser.parse_args(argv)
    modules = {
        name: _load("qie-research", name) for name in (
            "alpaca_adapter", "alpaca_fetch", "alpaca_dataset", "dataset_store",
        )
    }
    modules.update({
        name: _load("qie-paper", name) for name in ("config", "secret_store")
    })
    secret_path = args.secret_path or modules["secret_store"].default_path()
    result = fetch_unverified(
        tuple(args.symbol), _timestamp(args.start), _timestamp(args.end),
        args.availability_delay_seconds,
        args.dataset_root or default_dataset_root(), secret_path,
        modules["alpaca_fetch"].urllib_sender,
        lambda: datetime.datetime.now(datetime.timezone.utc), modules,
    )
    print(json.dumps(result, sort_keys=True, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
