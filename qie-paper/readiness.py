#!/usr/bin/env python3
"""Component-level readiness snapshot for the first QIE paper order."""

import hashlib
import json
from enum import Enum
from typing import NamedTuple


class ComponentStatus(str, Enum):
    READY = "READY"
    BLOCKED = "BLOCKED"
    PENDING_EVIDENCE = "PENDING_EVIDENCE"


class ComponentState(NamedTuple):
    name: str
    status: ComponentStatus
    evidence: str


class ReadinessSnapshot(NamedTuple):
    overall: ComponentStatus
    components: tuple
    blockers: tuple
    snapshot_hash: str


REQUIRED_COMPONENTS = (
    "paper_configuration", "credentials", "historical_dataset",
    "stream_health", "strategy_certification", "recommendation",
    "risk_reservation", "paper_preflight", "oms", "observability",
    "owner_paper_authorization",
)


def build_snapshot(components):
    components = tuple(components)
    names = [item.name for item in components if isinstance(item, ComponentState)]
    if (len(components) != len(REQUIRED_COMPONENTS)
            or set(names) != set(REQUIRED_COMPONENTS) or len(names) != len(set(names))):
        raise ValueError("paper readiness component set is incomplete")
    blockers = tuple(sorted(
        item.name for item in components if item.status != ComponentStatus.READY
    ))
    overall = ComponentStatus.READY if not blockers else ComponentStatus.BLOCKED
    ordered = tuple(sorted(components, key=lambda item: item.name))
    projection = {
        "overall": overall.value,
        "components": [item._asdict() for item in ordered],
        "blockers": blockers,
    }
    digest = hashlib.sha256(json.dumps(
        projection, sort_keys=True, separators=(",", ":"), default=str,
    ).encode("utf-8")).hexdigest()
    return ReadinessSnapshot(overall, ordered, blockers, digest)
