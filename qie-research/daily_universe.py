"""Research-only daily screens rebuilt from dated observations and pinned listings."""
from decimal import Decimal, InvalidOperation
from statistics import median


def _positive(value):
    try:
        n = Decimal(str(value))
    except InvalidOperation as exc:
        raise ValueError("invalid liquidity observation") from exc
    if not n.is_finite() or n <= 0:
        raise ValueError("invalid liquidity observation")
    return n


def _hash(value):
    if (not isinstance(value, str) or len(value) != 64 or value == "0"*64
            or any(c not in "0123456789abcdef" for c in value)):
        raise ValueError("invalid observation digest")
    return value


def build(document, fx, dataset, sessions, benchmark, root, modules, timestamp, runtime_root):
    u, policy = modules["universe"], modules["policy"]
    artifacts = modules["artifact_io"]
    if not isinstance(document, dict) or document.get("schema") != "qie.daily-liquidity.v1":
        raise ValueError("daily liquidity evidence required")
    symbols = set(dataset.symbols) - {benchmark}
    days = sorted({bar.event_start.date().isoformat() for bar in dataset.bars})
    calendar = sorted(sessions)
    window = policy.DEFAULT_POLICY.universe.min_history_sessions
    if not symbols or not days or not set(days) <= set(calendar):
        raise ValueError("invalid replay coverage")
    required = [d for d in calendar if days[0] <= d <= days[-1]]
    if days != required or set(document["sessions"]) != set(days):
        raise ValueError("missing or extra replay session")
    _hash(fx.response_hash)
    for rate in fx.rates:
        _hash(rate.source_hash)
    first = calendar.index(days[0])
    if first < window:
        raise ValueError("insufficient prior sessions")
    prior = calendar[first-window:calendar.index(days[-1])]
    observed_spreads = modules["daily_spreads"].rebuild(
        runtime_root, {d: sessions[d] for d in prior}, modules, timestamp)
    result = {}
    for day in days:
        opened = sessions[day][0]
        if opened.date().isoformat() != day:
            raise ValueError("session date mismatch")
        index = calendar.index(day)
        previous = calendar[max(0, index-window):index]
        batch = document["sessions"][day]
        if len(previous) != window or set(batch) != symbols:
            raise ValueError("incomplete daily coverage")
        listing = modules["listing_history"].as_of(root, opened, artifacts)
        listed_at = timestamp(listing["available_at"])
        if listed_at.date() != opened.date() or listed_at > opened:
            raise ValueError("directory unavailable at open")
        digest = artifacts.digest(listing)
        broker = {row["id"]: row for status in ("active", "inactive")
                  for row in listing["sources"][status]["rows"]}
        assets, metrics = [], []
        observed = listed_at
        for symbol in sorted(symbols):
            item = batch[symbol]
            identity = item["asset_id"]
            record = listing["records"][identity]
            raw = broker[identity]
            at = timestamp(item["observed_at"])
            if (record["symbol"] != symbol or raw["symbol"] != symbol
                    or at.date() != opened.date() or at > opened
                    or not isinstance(item["sector"], str) or not item["sector"].strip()
                    or type(raw["shortable"]) is not bool):
                raise ValueError("asset evidence mismatch")
            observed = max(observed, at)
            assets.append(u.AssetEvidence(
                symbol, raw["class"], record["exchange"],
                record["status"] == "active" and record["directory_match"],
                record["tradable"], raw["fractionable"], raw["shortable"],
                item["leveraged_or_inverse"], item["sector"], digest))
            rows = item["history"]
            if not isinstance(rows, list) or not rows:
                raise ValueError("missing liquidity history")
            if [r["session"] for r in rows] != previous:
                raise ValueError("liquidity history must cover prior sessions in order")
            volumes, spreads = [], []
            for row in rows:
                if not sessions[row["session"]][1] <= timestamp(row["available_at"]) <= at:
                    raise ValueError("liquidity not available before selection")
                _hash(row["volume_hash"])
                _hash(row["quote_hash"])
                volumes.append(_positive(row["dollar_volume_usd"]))
                quote = observed_spreads[row["session"]][symbol]
                if (not quote["distinct"] or quote["quote_hash"] != row["quote_hash"]
                        or _positive(row["spread_bps"]) != _positive(quote["spread_bps"])):
                    raise ValueError("daily spread evidence mismatch")
                spreads.append(_positive(quote["spread_bps"]))
                close = _positive(row["close_usd"])
            metrics.append(u.LiquidityEvidence(symbol, window, str(close),
                           str(median(volumes)), str(median(spreads)), artifacts.digest(item)))
        result[day] = u.select_at_open(assets, metrics, opened, observed, fx,
                                       modules["ecb_fx"], policy)
    return result
