#!/usr/bin/env python3
"""Fail-closed configuration and secret handling for QIE Alpaca paper."""

import urllib.parse
from typing import NamedTuple


PAPER_BASE_URL = "https://paper-api.alpaca.markets"
DATA_BASE_URL = "https://data.alpaca.markets"
LIVE_HOST = "api.alpaca.markets"


class PaperConfigError(ValueError):
    pass


class PaperConfig(NamedTuple):
    mode: str
    trading_base_url: str
    data_base_url: str
    network_enabled: bool
    owner_paper_authorized: bool
    live_trading_forbidden: bool


DEFAULT_CONFIG = PaperConfig(
    mode="RESEARCH_ONLY",
    trading_base_url=PAPER_BASE_URL,
    data_base_url=DATA_BASE_URL,
    network_enabled=False,
    owner_paper_authorized=False,
    live_trading_forbidden=True,
)


class Credentials:
    __slots__ = ("_key_id", "_secret_key")

    def __init__(self, key_id, secret_key):
        if not isinstance(key_id, str) or not key_id.strip():
            raise PaperConfigError("Alpaca key ID is missing")
        if not isinstance(secret_key, str) or not secret_key.strip():
            raise PaperConfigError("Alpaca secret key is missing")
        self._key_id = key_id.strip()
        self._secret_key = secret_key.strip()

    def __repr__(self):
        return "Credentials(<redacted>)"

    def headers(self):
        return {
            "APCA-API-KEY-ID": self._key_id,
            "APCA-API-SECRET-KEY": self._secret_key,
        }


def credentials_from_environment(environment):
    if not isinstance(environment, dict):
        raise PaperConfigError("environment mapping is required")
    return Credentials(
        environment.get("ALPACA_API_KEY_ID"),
        environment.get("ALPACA_API_SECRET_KEY"),
    )


def _validate_https_url(value, expected_host):
    parsed = urllib.parse.urlparse(value)
    if (parsed.scheme != "https" or parsed.hostname != expected_host
            or parsed.port is not None or parsed.path not in ("", "/")
            or parsed.params or parsed.query or parsed.fragment):
        raise PaperConfigError("endpoint is outside the QIE allowlist")


def validate_config(config, for_execution=False):
    if not isinstance(config, PaperConfig):
        raise PaperConfigError("paper configuration is invalid")
    _validate_https_url(config.trading_base_url, "paper-api.alpaca.markets")
    _validate_https_url(config.data_base_url, "data.alpaca.markets")
    if not config.live_trading_forbidden:
        raise PaperConfigError("live trading must remain forbidden")
    if config.mode not in {"RESEARCH_ONLY", "PAPER"}:
        raise PaperConfigError("unsupported QIE mode")
    if not all(isinstance(value, bool) for value in (
            config.network_enabled, config.owner_paper_authorized,
            config.live_trading_forbidden)):
        raise PaperConfigError("paper configuration flags are invalid")
    if for_execution and (config.mode != "PAPER" or not config.network_enabled
                          or not config.owner_paper_authorized):
        raise PaperConfigError("paper execution is not authorized")
    return True


def execution_config(owner_paper_authorized, network_enabled):
    config = DEFAULT_CONFIG._replace(
        mode="PAPER",
        owner_paper_authorized=owner_paper_authorized,
        network_enabled=network_enabled,
    )
    validate_config(config, for_execution=True)
    return config


def research_network_config(network_enabled):
    config = DEFAULT_CONFIG._replace(network_enabled=network_enabled)
    validate_config(config, for_execution=False)
    return config
