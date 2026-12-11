"""Small client for Polymarket's public market-data endpoints.

Two services are used, both without authentication:

* Gamma API (``gamma-api.polymarket.com``) lists markets and their metadata.
  The ``/markets/keyset`` route pages with an opaque cursor.
* Data API (``data-api.polymarket.com``) serves ``/v2/prices-history`` for one
  outcome token. Explicit ``start``/``end`` windows are capped at 15 days, and
  fine bucket widths are only kept for a limited time, so hourly history
  exists for roughly the last three months. Three-hour buckets are kept
  permanently.

Requests are serial, spaced by a minimum interval, retried on 429 and 5xx
responses, and every response body is cached on disk by URL.
"""

from __future__ import annotations

import hashlib
import json
import time
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Callable, Iterator

from .buckets import lifetime_bucket

GAMMA = "https://gamma-api.polymarket.com"
DATA = "https://data-api.polymarket.com"
MAX_WINDOW = 14 * 86400  # the API caps explicit windows at 15 days

Fetch = Callable[[str], bytes]


class ApiError(RuntimeError):
    pass


@dataclass(frozen=True)
class MarketInfo:
    """Metadata for one resolved binary market.

    ``token_id`` is the first listed outcome (usually Yes) and ``settlement``
    is that outcome's payout. The second outcome mirrors it, so using only the
    first avoids counting one market twice.
    """

    id: str
    event_id: str
    question: str
    token_id: str
    start_ts: int
    end_ts: int
    closed_ts: int | None
    settlement: int
    volume: float

    @property
    def lifetime(self) -> int:
        """Scheduled lifetime in seconds, listed start to listed end."""
        return self.end_ts - self.start_ts

    @property
    def bucket(self) -> str:
        return lifetime_bucket(self.lifetime)

    @property
    def last_ts(self) -> int:
        """Last second at which this market can have price history."""
        return min(self.end_ts, self.closed_ts) if self.closed_ts else self.end_ts


def _iso_to_ts(text: str) -> int:
    text = text.strip().replace("Z", "+00:00").replace(" ", "T", 1)
    if text.endswith("+00"):
        text += ":00"
    dt = datetime.fromisoformat(text)
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return int(dt.timestamp())


def parse_market(raw: dict) -> MarketInfo | None:
    """Turn a Gamma market record into a MarketInfo, or None if unusable.

    A market is usable when it has exactly two outcomes, a clean 0/1
    settlement, and both listed dates with the end after the start.
    """
    try:
        outcomes = json.loads(raw["outcomes"])
        prices = [float(x) for x in json.loads(raw["outcomePrices"])]
        tokens = json.loads(raw["clobTokenIds"])
        start = _iso_to_ts(raw["startDate"])
        end = _iso_to_ts(raw["endDate"])
    except (KeyError, TypeError, ValueError):
        return None
    if len(outcomes) != 2 or len(prices) != 2 or len(tokens) != 2:
        return None
    if prices not in ([1.0, 0.0], [0.0, 1.0]):
        return None
    if end <= start:
        return None
    closed = raw.get("closedTime")
    try:
        closed_ts = _iso_to_ts(closed) if closed else None
    except ValueError:
        closed_ts = None
    events = raw.get("events") or [{}]
    return MarketInfo(
        id=str(raw["id"]),
        event_id=str(events[0].get("id", raw["id"])),
        question=str(raw.get("question", "")),
        token_id=str(tokens[0]),
        start_ts=start,
        end_ts=end,
        closed_ts=closed_ts,
        settlement=int(prices[0]),
        volume=float(raw.get("volumeNum") or 0.0),
    )


_MARKET_KEYS = (
    "id", "question", "outcomes", "outcomePrices", "clobTokenIds",
    "startDate", "endDate", "closedTime", "volumeNum",
)


def _trim_page(page: dict) -> dict:
    """Keep only the fields parse_market reads, so cached pages stay small."""
    markets = []
    for raw in page.get("markets", []):
        slim = {k: raw[k] for k in _MARKET_KEYS if k in raw}
        slim["events"] = [{"id": e.get("id")} for e in (raw.get("events") or [])[:1]]
        markets.append(slim)
    out = {"markets": markets}
    if page.get("next_cursor"):
        out["next_cursor"] = page["next_cursor"]
    return out


class PolymarketClient:
    """Rate-limited, caching reader for the two endpoints above.

    ``fetch`` may be replaced with any function from URL to response bytes,
    which is how the tests run without a network.
    """

    def __init__(
        self,
        cache_dir: str | Path = ".cache/xnorm",
        min_interval: float = 0.4,
        fetch: Fetch | None = None,
        max_retries: int = 5,
        user_agent: str = "xnorm/0.1 (research; serial requests)",
    ) -> None:
        self.cache_dir = Path(cache_dir)
        self.min_interval = min_interval
        self.max_retries = max_retries
        self.user_agent = user_agent
        self._fetch = fetch or self._http_get
        self._last_request = 0.0
        self.network_requests = 0

    # transport ----------------------------------------------------------

    def _http_get(self, url: str) -> bytes:
        req = urllib.request.Request(url, headers={"User-Agent": self.user_agent})
        with urllib.request.urlopen(req, timeout=60) as resp:
            return resp.read()

    def _get_json(self, url: str, trim: Callable[[dict], dict] | None = None):
        path = self.cache_dir / (hashlib.sha256(url.encode()).hexdigest()[:40] + ".json")
        if path.exists():
            return json.loads(path.read_text())
        delay = 2.0
        for attempt in range(self.max_retries + 1):
            wait = self.min_interval - (time.monotonic() - self._last_request)
            if wait > 0:
                time.sleep(wait)
            self._last_request = time.monotonic()
            self.network_requests += 1
            try:
                body = self._fetch(url)
                break
            except urllib.error.HTTPError as err:
                if err.code not in (429, 500, 502, 503, 504) or attempt == self.max_retries:
                    raise ApiError(f"HTTP {err.code} for {url}") from err
                retry_after = err.headers.get("Retry-After") if err.headers else None
                time.sleep(float(retry_after) if retry_after else delay)
                delay = min(delay * 2, 60.0)
            except (urllib.error.URLError, TimeoutError) as err:
                if attempt == self.max_retries:
                    raise ApiError(f"network error for {url}: {err}") from err
                time.sleep(delay)
                delay = min(delay * 2, 60.0)
        data = json.loads(body)
        if trim is not None:
            data = trim(data)
        self.cache_dir.mkdir(parents=True, exist_ok=True)
        tmp = path.with_suffix(".tmp")
        tmp.write_text(json.dumps(data))
        tmp.replace(path)
        return data

    # markets ------------------------------------------------------------

    def resolved_markets(
        self,
        end_date_min: int | None = None,
        end_date_max: int | None = None,
        start_date_max: int | None = None,
        volume_min: float = 1000.0,
        max_pages: int = 50,
    ) -> Iterator[MarketInfo]:
        """Yield resolved markets, newest listed start first.

        Date arguments are Unix seconds. Markets that cannot be parsed into a
        two-outcome record with a 0/1 settlement are skipped.
        """
        params: dict[str, str] = {
            "closed": "true",
            "limit": "100",
            "order": "startDate",
            "ascending": "false",
            "volume_num_min": str(volume_min),
        }
        for key, value in (
            ("end_date_min", end_date_min),
            ("end_date_max", end_date_max),
            ("start_date_max", start_date_max),
        ):
            if value is not None:
                params[key] = datetime.fromtimestamp(value, timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
        cursor = None
        for _ in range(max_pages):
            q = dict(params)
            if cursor:
                q["after_cursor"] = cursor
            page = self._get_json(f"{GAMMA}/markets/keyset?{urllib.parse.urlencode(q)}", _trim_page)
            for raw in page.get("markets", []):
                info = parse_market(raw)
                if info is not None:
                    yield info
            cursor = page.get("next_cursor")
            if not cursor:
                return

    # prices -------------------------------------------------------------

    def price_history(
        self, token_id: str, start: int, end: int, bucket_seconds: int
    ) -> tuple[list[int], list[float]]:
        """Price points for one token between two Unix times, oldest first.

        The span is cut into windows below the API cap. Duplicate timestamps
        at window edges are dropped. The final point of a resolved market is
        the settlement price.
        """
        seen: dict[int, float] = {}
        lo = start
        while lo < end:
            hi = min(lo + MAX_WINDOW, end)
            cursor = None
            while True:
                q = {"token_id": token_id, "start": lo, "end": hi, "bucket_seconds": bucket_seconds}
                if cursor:
                    q["cursor"] = cursor
                body = self._get_json(f"{DATA}/v2/prices-history?{urllib.parse.urlencode(q)}")
                for pt in body.get("data", []):
                    seen.setdefault(int(pt["timestamp"]), float(pt["price"]))
                cursor = (body.get("pagination") or {}).get("next_cursor")
                if not cursor:
                    break
            lo = hi
        ts = sorted(seen)
        return ts, [seen[t] for t in ts]

    def price_history_max(self, token_id: str, bucket_seconds: int) -> tuple[list[int], list[float]]:
        """Full-life price points in one request, for coarse buckets only.

        ``interval=max`` is not limited to 15 days, but the server only holds
        3-hour and 12-hour buckets for old markets, so use 10800 or 43200.
        """
        seen: dict[int, float] = {}
        cursor = None
        while True:
            q = {"token_id": token_id, "interval": "max", "bucket_seconds": bucket_seconds}
            if cursor:
                q["cursor"] = cursor
            body = self._get_json(f"{DATA}/v2/prices-history?{urllib.parse.urlencode(q)}")
            for pt in body.get("data", []):
                seen.setdefault(int(pt["timestamp"]), float(pt["price"]))
            cursor = (body.get("pagination") or {}).get("next_cursor")
            if not cursor:
                break
        ts = sorted(seen)
        return ts, [seen[t] for t in ts]
