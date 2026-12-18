"""Alpaca process-date evidence. Historical records cannot prove announcement time."""
import datetime
import hashlib
import json
from urllib.parse import urlencode


ENDPOINT = "https://data.alpaca.markets/v1/corporate-actions"


class ActionError(ValueError):
    pass


def query(symbols, start, end, token=None):
    if (not all(type(day) is datetime.date for day in (start, end)) or start > end
            or not isinstance(symbols, tuple) or not 1 <= len(symbols) <= 25
            or any(not isinstance(s, str) or not s.isascii() or s.upper() != s
                   or not s.replace(".", "").isalnum() for s in symbols)
            or len(set(symbols)) != len(symbols)):
        raise ActionError("invalid action scope")
    params = dict(symbols=",".join(symbols), start=start.isoformat(), end=end.isoformat(),
                  region="us", data_quality="all", limit=1000, sort="asc")
    if token is not None:
        if not isinstance(token, str) or not token.strip():
            raise ActionError("invalid cursor")
        params["page_token"] = token
    return ENDPOINT + "?" + urlencode(params)


def _unique(items):
    result = {}
    for key, value in items:
        if key in result:
            raise ActionError("duplicate response key")
        result[key] = value
    return result


def _page(raw):
    try:
        payload = json.loads(raw.decode("utf8"), object_pairs_hook=_unique)
    except (UnicodeError, json.JSONDecodeError) as exc:
        raise ActionError("unreadable corporate actions") from exc
    groups = payload.get("corporate_actions") if isinstance(payload, dict) else None
    if not isinstance(groups, dict):
        raise ActionError("missing corporate action groups")
    token = payload.get("next_page_token")
    if token is not None and (not isinstance(token, str) or not token.strip()):
        raise ActionError("invalid action cursor")
    count = 0
    for kind, rows in groups.items():
        if not kind.strip() or not isinstance(rows, list) or any(
                not isinstance(row, dict) or not row for row in rows):
            raise ActionError("malformed action records")
        count += len(rows)
    return token, count


def capture(root, symbols, start, end, get, clock, artifacts, maximum_pages=100):
    """Write one complete chain or nothing. get is the injected read-only transport."""
    if type(maximum_pages) is not int or not 1 <= maximum_pages <= 1000:
        raise ActionError("invalid page budget")
    pages, seen = [], set()
    token = previous = None
    total = 0
    for _ in range(maximum_pages):
        url = query(symbols, start, end, token)
        response = get(url)
        if response.status_code != 200 or not isinstance(response.body, bytes):
            raise ActionError("action evidence unavailable")
        now = clock()
        if (not isinstance(now, datetime.datetime) or now.utcoffset() is None
                or (previous is not None and now < previous)):
            raise ActionError("invalid capture clock")
        previous = now.astimezone(datetime.timezone.utc)
        token, count = _page(response.body)
        total += count
        pages.append(dict(request_url=url, response_hash=hashlib.sha256(response.body).hexdigest(),
                          raw_utf8=response.body.decode("utf8"), available_at=previous.isoformat()))
        if token is None:
            break
        if token in seen:
            raise ActionError("repeated action cursor")
        seen.add(token)
    else:
        raise ActionError("action page budget exceeded")
    document = dict(schema="qie.alpaca-corporate-actions.v1", provider="ALPACA",
                    pages=pages, records=total, symbols=list(symbols),
                    process_start=start.isoformat(), process_end=end.isoformat(),
                    status="REVIEW_REQUIRED" if total else "NO_RECORDS_OBSERVED",
                    certification_eligible=False, available_at=previous.isoformat())
    saved = artifacts.persist(root, "corporate-actions", document)
    restored, digest = artifacts.load(saved["path"])
    if restored != document or digest != saved["content_hash"]:
        raise ActionError("action evidence readback mismatch")
    return saved
