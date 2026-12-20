#!/usr/bin/env python3
"""Versioned owner-approved research policy for QIE.

Amounts in the risk policy use minor currency units (euro cents). Percentages
use basis points. The policy grants no paper or live trading capability.
"""

from typing import NamedTuple


POLICY_SCHEMA = "qie.research-policy.v4"


class PolicyError(ValueError):
    pass


class RiskPolicy(NamedTuple):
    base_currency: str
    capital_minor: int
    max_trade_risk_minor: int
    max_open_risk_minor: int
    max_daily_loss_minor: int
    max_weekly_loss_minor: int
    drawdown_pause_minor: int
    hard_drawdown_stop_minor: int
    max_gross_exposure_bps: int
    max_symbol_exposure_bps: int
    max_sector_exposure_bps: int
    max_open_positions: int
    allow_short: bool
    allow_margin: bool
    allow_overnight: bool


class UniversePolicy(NamedTuple):
    @property
    def max_price_usd(self):
        return MAX_USD_NOTIONAL_PER_SYMBOL

    asset_class: str
    max_symbols: int
    min_price_usd: float
    min_history_sessions: int
    min_median_dollar_volume_usd: float
    max_median_spread_bps: float
    require_active: bool
    require_tradable: bool
    require_fractionable: bool
    regular_hours_only: bool
    allow_otc: bool
    allow_penny_stocks: bool
    allow_leveraged_or_inverse: bool


class ProviderPolicy(NamedTuple):
    external_budget_eur_monthly: int
    broker_candidate: str
    broker_mode: str
    market_data_plan: str
    real_time_equities_feed: str
    max_stream_symbols: int
    allow_paid_fallback: bool
    allow_live_endpoint: bool
    verified_on: str


class ResearchPolicy(NamedTuple):
    schema_version: str
    project_name: str
    mode: str
    risk: RiskPolicy
    universe: UniversePolicy
    provider: ProviderPolicy


DEFAULT_POLICY = ResearchPolicy(
    schema_version=POLICY_SCHEMA,
    project_name="Quant Intelligence Engine (QIE)",
    mode="RESEARCH_ONLY",
    risk=RiskPolicy(
        base_currency="EUR",
        capital_minor=50_000,
        max_trade_risk_minor=100,
        max_open_risk_minor=200,
        max_daily_loss_minor=300,
        max_weekly_loss_minor=600,
        drawdown_pause_minor=1_000,
        hard_drawdown_stop_minor=2_000,
        max_gross_exposure_bps=8_000,
        max_symbol_exposure_bps=2_500,
        max_sector_exposure_bps=5_000,
        max_open_positions=4,
        allow_short=False,
        allow_margin=False,
        allow_overnight=False,
    ),
    universe=UniversePolicy(
        asset_class="US_EQUITY_AND_ETF",
        max_symbols=25,
        min_price_usd=5.0,
        min_history_sessions=60,
        min_median_dollar_volume_usd=20_000_000.0,
        max_median_spread_bps=20.0,
        require_active=True,
        require_tradable=True,
        require_fractionable=False,
        regular_hours_only=True,
        allow_otc=False,
        allow_penny_stocks=False,
        allow_leveraged_or_inverse=False,
    ),
    provider=ProviderPolicy(
        external_budget_eur_monthly=0,
        broker_candidate="ALPACA",
        broker_mode="FUTURE_PAPER_CANDIDATE",
        market_data_plan="BASIC_FREE",
        real_time_equities_feed="IEX",
        max_stream_symbols=30,
        allow_paid_fallback=False,
        allow_live_endpoint=False,
        verified_on="2026-12-01",
    ),
)


def validate_policy(policy):
    if not isinstance(policy, ResearchPolicy) or policy.schema_version != POLICY_SCHEMA:
        raise PolicyError("unsupported research policy schema")
    if policy.mode != "RESEARCH_ONLY":
        raise PolicyError("only RESEARCH_ONLY is authorized")
    risk = policy.risk
    integer_limits = (
        risk.capital_minor,
        risk.max_trade_risk_minor,
        risk.max_open_risk_minor,
        risk.max_daily_loss_minor,
        risk.max_weekly_loss_minor,
        risk.drawdown_pause_minor,
        risk.hard_drawdown_stop_minor,
        risk.max_gross_exposure_bps,
        risk.max_symbol_exposure_bps,
        risk.max_sector_exposure_bps,
        risk.max_open_positions,
    )
    if any(not isinstance(value, int) or isinstance(value, bool) or value <= 0
           for value in integer_limits):
        raise PolicyError("risk limits must be positive integers")
    if risk.base_currency != "EUR" or risk.capital_minor != DEFAULT_POLICY.risk.capital_minor:
        raise PolicyError("paper research capital must be EUR 500")
    approved = DEFAULT_POLICY.risk
    bounded_fields = (
        "max_trade_risk_minor", "max_open_risk_minor", "max_daily_loss_minor",
        "max_weekly_loss_minor", "drawdown_pause_minor", "hard_drawdown_stop_minor",
        "max_gross_exposure_bps", "max_symbol_exposure_bps",
        "max_sector_exposure_bps", "max_open_positions",
    )
    if any(getattr(risk, field) > getattr(approved, field)
           for field in bounded_fields):
        raise PolicyError("risk limit exceeds selected paper policy")
    if risk.max_trade_risk_minor > risk.max_open_risk_minor:
        raise PolicyError("per-trade risk exceeds aggregate open risk")
    if not (risk.max_daily_loss_minor <= risk.max_weekly_loss_minor
            <= risk.drawdown_pause_minor <= risk.hard_drawdown_stop_minor
            < risk.capital_minor):
        raise PolicyError("drawdown limits are inconsistent")
    if not (risk.max_symbol_exposure_bps <= risk.max_sector_exposure_bps
            <= risk.max_gross_exposure_bps <= 10_000):
        raise PolicyError("exposure limits are inconsistent")
    if risk.allow_short or risk.allow_margin or risk.allow_overnight:
        raise PolicyError("short, margin and overnight are not authorized")

    universe = policy.universe
    if universe.asset_class != "US_EQUITY_AND_ETF":
        raise PolicyError("unsupported initial asset class")
    if not 1 <= universe.max_symbols <= policy.provider.max_stream_symbols:
        raise PolicyError("universe exceeds the verified stream cap")
    if universe.min_price_usd < 5 or universe.min_history_sessions < 60:
        raise PolicyError("universe quality floor is below policy")
    if universe.min_median_dollar_volume_usd < 20_000_000:
        raise PolicyError("liquidity floor is below policy")
    if not all((universe.require_active, universe.require_tradable,
                universe.regular_hours_only)) or universe.require_fractionable is not False:
        raise PolicyError("required universe safety flags are disabled")
    if universe.allow_otc or universe.allow_penny_stocks or universe.allow_leveraged_or_inverse:
        raise PolicyError("excluded asset class was enabled")

    provider = policy.provider
    if provider.external_budget_eur_monthly != 0 or provider.allow_paid_fallback:
        raise PolicyError("paid external services are not authorized")
    if provider.broker_candidate != "ALPACA" or provider.broker_mode != "FUTURE_PAPER_CANDIDATE":
        raise PolicyError("Alpaca is approved only as a future paper candidate")
    if provider.allow_live_endpoint:
        raise PolicyError("live broker endpoints are forbidden")
    if provider.market_data_plan != "BASIC_FREE" or provider.real_time_equities_feed != "IEX":
        raise PolicyError("provider configuration exceeds verified free capabilities")
    return True


MAX_USD_NOTIONAL_PER_SYMBOL = 150  # ADR-0009, still subject to the EUR budget
validate_policy(DEFAULT_POLICY)


# ADR-0006. Derive exposure ceilings in EUR cents from the approved percentages.
CAPITAL_MINOR = DEFAULT_POLICY.risk.capital_minor
SYMBOL_MINOR = CAPITAL_MINOR * DEFAULT_POLICY.risk.max_symbol_exposure_bps // 10_000
SECTOR_MINOR = CAPITAL_MINOR * DEFAULT_POLICY.risk.max_sector_exposure_bps // 10_000
GROSS_MINOR = CAPITAL_MINOR * DEFAULT_POLICY.risk.max_gross_exposure_bps // 10_000
