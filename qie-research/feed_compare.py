#!/usr/bin/env python3
"""Retrospective IEX/reference-feed comparison; no certification or live feed mixing."""

import datetime
import hashlib
import json
from decimal import Decimal, InvalidOperation


SCHEMA = "qie.feed-comparison.v1"
SYMBOLS = ("SPY", "AAPL", "MSFT", "NVDA", "QQQ")


class FeedComparisonError(ValueError):
    pass


def _utc(value):
    try:
        parsed = (value if isinstance(value, datetime.datetime) else
                  datetime.datetime.fromisoformat(value.replace("Z", "+00:00")))
    except (AttributeError, TypeError, ValueError) as exc:
        raise FeedComparisonError("feed timestamp is invalid") from exc
    if parsed.tzinfo is None or parsed.utcoffset() is None:
        raise FeedComparisonError("feed timestamp is invalid")
    return parsed.astimezone(datetime.timezone.utc)


def _decimal(value, positive=True):
    try:
        number = Decimal(str(value))
    except (TypeError, InvalidOperation) as exc:
        raise FeedComparisonError("feed number is invalid") from exc
    if not number.is_finite() or number < 0 or (positive and number == 0):
        raise FeedComparisonError("feed number is invalid")
    return number


def _digest(value):
    return hashlib.sha256(json.dumps(
        value, sort_keys=True, separators=(",", ":"), allow_nan=False,
    ).encode("utf-8")).hexdigest()


def _source(document, expected_feed, now):
    if (not isinstance(document, dict)
            or set(document) != {"provider", "feed", "timeframe_seconds",
                                "price_basis", "captured_at", "response_hashes", "bars"}
            or document["provider"] != "ALPACA" or document["feed"] != expected_feed
            or document["timeframe_seconds"] != 300
            or document["price_basis"] != "RAW"
            or not isinstance(document["response_hashes"], list)
            or not document["response_hashes"]
            or not isinstance(document["bars"], list)):
        raise FeedComparisonError("feed source contract is invalid")
    if any(not isinstance(value, str) or len(value) != 64
           or any(character not in "0123456789abcdef" for character in value)
           for value in document["response_hashes"]):
        raise FeedComparisonError("feed source hashes are invalid")
    captured = _utc(document["captured_at"])
    if captured > now:
        raise FeedComparisonError("feed source was unavailable at comparison")
    bars = {}
    for row in document["bars"]:
        if (not isinstance(row, dict)
                or set(row) != {"symbol", "event_start", "observed_available_at",
                                    "close", "volume", "vwap"}
                or row["symbol"] not in SYMBOLS):
            raise FeedComparisonError("feed bar contract is invalid")
        start = _utc(row["event_start"])
        available = _utc(row["observed_available_at"])
        earliest = start + datetime.timedelta(
            minutes=20 if expected_feed == "SIP_DELAYED" else 5)
        if (start.second or start.microsecond or start.minute % 5
                or not earliest <= available <= captured):
            raise FeedComparisonError("feed bar timing is invalid")
        key = (row["symbol"], start)
        if key in bars:
            raise FeedComparisonError("feed bar is duplicated")
        bars[key] = {"close": _decimal(row["close"]),
                     "volume": _decimal(row["volume"], positive=False),
                     "vwap": _decimal(row["vwap"])}
    return captured, bars, _digest(document)


def _percentile(values, numerator, denominator):
    if not values:
        return None
    ordered = sorted(values)
    index = max(0, (len(ordered) * numerator + denominator - 1) // denominator - 1)
    return format(ordered[index], ".4f")


def compare(iex_document, reference_document, checked_at):
    """Compare only data already observed by QIE, with no causal trading claim."""
    now = _utc(checked_at)
    iex_at, iex, iex_hash = _source(iex_document, "IEX", now)
    reference_at, reference, reference_hash = _source(
        reference_document, "SIP_DELAYED", now)
    symbols = []
    for symbol in SYMBOLS:
        iex_keys = {start for name, start in iex if name == symbol}
        reference_keys = {start for name, start in reference if name == symbol}
        matched = sorted(iex_keys & reference_keys)
        close_differences, vwap_differences = [], []
        iex_volume = Decimal(0)
        reference_volume = Decimal(0)
        for start in matched:
            left, right = iex[(symbol, start)], reference[(symbol, start)]
            close_differences.append(abs(left["close"] - right["close"])
                                     / right["close"] * 10000)
            vwap_differences.append(abs(left["vwap"] - right["vwap"])
                                    / right["vwap"] * 10000)
            iex_volume += left["volume"]
            reference_volume += right["volume"]
        symbols.append({"symbol": symbol, "iex_bars": len(iex_keys),
                        "reference_bars": len(reference_keys),
                        "matched_bars": len(matched),
                        "missing_in_iex": len(reference_keys - iex_keys),
                        "missing_in_reference": len(iex_keys - reference_keys),
                        "matched_iex_volume_fraction":
                            format(iex_volume / reference_volume, ".6f")
                            if reference_volume > 0 else None,
                        "close_abs_diff_bps_p50": _percentile(close_differences, 1, 2),
                        "close_abs_diff_bps_p95": _percentile(close_differences, 95, 100),
                        "vwap_abs_diff_bps_p95": _percentile(vwap_differences, 95, 100)})
    report = {"schema_version": SCHEMA,
              "scope": "RETROSPECTIVE_DIAGNOSTIC_ONLY",
              "certification_eligible": False,
              "signal_disagreement_status": "NOT_EVALUATED",
              "raw_response_hash_verification": "CALLER_REQUIRED",
              "comparison_available_at": max(iex_at, reference_at).isoformat(),
              "checked_at": now.isoformat(),
              "source_hashes": {"IEX": iex_hash, "SIP_DELAYED": reference_hash},
              "symbols": symbols}
    report["report_hash"] = _digest(report)
    return report


def x1_decision(*, pairs, signals, disagreements, vwap_differences_bps,
                sip_stops_bps, correlations):
    """Apply the preregistered veto to diagnostics, never authorize use."""
    import statistics

    counts = (pairs, signals, disagreements)
    if (any(type(x) is not int for x in counts)
            or not 0 <= disagreements <= signals <= pairs <= 60 * len(SYMBOLS)):
        raise FeedComparisonError("invalid paired counts")
    gaps = sorted(_decimal(x, positive=False) for x in vwap_differences_bps)
    stops = [_decimal(x) for x in sip_stops_bps]
    if len(gaps) > signals or len(stops) > signals:
        raise FeedComparisonError("more observations than paired signals")
    expected = {(symbol, feature) for symbol in SYMBOLS
                for feature in ("rvol", "vwap", "opening_range_bps")}
    if not isinstance(correlations, dict) or set(correlations) - expected:
        raise FeedComparisonError("unexpected correlation key")
    missing = (pairs != 300 or signals < 30 or len(stops) < 30
               or len(gaps) != signals or set(correlations) != expected)
    vetoes = []
    if disagreements * 10 > signals:
        vetoes.append("SIGNAL_DISAGREEMENT")
    p95 = gaps[(95 * len(gaps) - 1) // 100] if gaps else None
    typical = statistics.median(stops) if stops else None
    if typical is not None and p95 is not None and p95 > typical:
        vetoes.append("VWAP_EXCEEDS_STOP")
    for key in sorted(correlations):
        value = correlations[key]
        if value is None:
            missing = True
            continue
        try:
            rho = Decimal(str(value))
        except InvalidOperation as exc:
            raise FeedComparisonError("invalid correlation") from exc
        if not rho.is_finite() or not -1 <= rho <= 1:
            raise FeedComparisonError("invalid correlation")
        if rho < Decimal("0.95"):
            vetoes.append("LOW_CORRELATION:" + "/".join(key))
    return dict(status="WATCH_ONLY" if vetoes else
                "INSUFFICIENT_EVIDENCE" if missing else "REVIEW_ONLY",
                incomplete=missing, vetoes=vetoes, certification_eligible=False,
                disagreement_rate=str(Decimal(disagreements) / signals) if signals else None,
                vwap_p95_bps=str(p95) if gaps else None,
                typical_stop_bps=str(typical) if stops else None)
