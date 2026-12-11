import json
import urllib.parse

from xnorm.polymarket import DATA, GAMMA, PolymarketClient, parse_market
from xnorm.sample import is_crypto_price, load_sample, save_sample, summarize


def raw_market(**kw):
    base = {
        "id": "10",
        "question": "Will it rain?",
        "outcomes": json.dumps(["Yes", "No"]),
        "outcomePrices": json.dumps(["1", "0"]),
        "clobTokenIds": json.dumps(["111", "222"]),
        "startDate": "2026-10-01T00:00:00Z",
        "endDate": "2026-10-03T00:00:00Z",
        "closedTime": "2026-10-02 12:00:00+00",
        "volumeNum": 5000.0,
        "events": [{"id": "7"}],
    }
    base.update(kw)
    return base


def test_parse_market():
    m = parse_market(raw_market())
    assert m.token_id == "111" and m.settlement == 1 and m.event_id == "7"
    assert m.lifetime == 2 * 86400 and m.bucket == "1d-7d"
    assert m.last_ts < m.end_ts


def test_parse_market_second_outcome_wins():
    assert parse_market(raw_market(outcomePrices=json.dumps(["0", "1"]))).settlement == 0


def test_parse_market_skips_unclean():
    assert parse_market(raw_market(outcomePrices=json.dumps(["0.5", "0.5"]))) is None
    assert parse_market(raw_market(endDate="2026-09-01T00:00:00Z")) is None
    assert parse_market(raw_market(outcomes=json.dumps(["A", "B", "C"]))) is None
    assert parse_market({"id": "1"}) is None


def test_crypto_filter():
    assert is_crypto_price("Bitcoin above 100k on Friday?")
    assert not is_crypto_price("Will the Fed cut rates?")


class FakeApi:
    def __init__(self):
        self.urls = []

    def __call__(self, url):
        self.urls.append(url)
        parsed = urllib.parse.urlparse(url)
        q = urllib.parse.parse_qs(parsed.query)
        if parsed.path.endswith("/markets/keyset"):
            if "after_cursor" not in q:
                return json.dumps({"markets": [raw_market()], "next_cursor": "abc"}).encode()
            return json.dumps({"markets": [raw_market(id="11", question="Ethereum up?")]}).encode()
        start, end = int(q["start"][0]), int(q["end"][0])
        pts = [{"timestamp": t, "price": 0.5, "resolution_seconds": 3600} for t in range(start, end, 3600)]
        return json.dumps({"data": pts, "pagination": {"next_cursor": None}}).encode()


def test_client_pages_markets_and_caches(tmp_path):
    api = FakeApi()
    client = PolymarketClient(cache_dir=tmp_path, min_interval=0, fetch=api)
    ids = [m.id for m in client.resolved_markets()]
    assert ids == ["10", "11"]
    n = len(api.urls)
    assert [m.id for m in client.resolved_markets()] == ["10", "11"]
    assert len(api.urls) == n  # second pass came from disk


def test_price_history_windows_and_dedupe(tmp_path):
    api = FakeApi()
    client = PolymarketClient(cache_dir=tmp_path, min_interval=0, fetch=api)
    start, end = 1_700_000_000, 1_700_000_000 + 40 * 86400
    ts, px = client.price_history("111", start, end, 3600)
    assert len(api.urls) == 3  # 14 + 14 + 12 days
    assert ts == sorted(set(ts)) and len(ts) == len(px)
    assert all(DATA in u for u in api.urls) and GAMMA not in api.urls[0]


def test_sample_roundtrip_and_summary(tmp_path):
    # two markets whose hourly path goes 0.5 -> 0.5 -> settlement 1
    recs = []
    for i in range(3):
        recs.append(
            {
                "id": str(i), "event": "e", "question": "q", "bucket": "1d-7d", "pool": "hourly",
                "grain": 3600, "lifetime": 200000, "settlement": 1, "volume": 1.0,
                "t": [0, 3600, 7200], "p": [0.5, 0.5, 0.5],
            }
        )
    path = tmp_path / "s.json.gz"
    save_sample({"meta": {}, "markets": recs}, path)
    rows = summarize(load_sample(path), n_boot=100)
    assert len(rows) == 1
    row = rows[0]
    assert row["markets"] == 3 and row["clusters"] == 3 and row["price_changes"] == 9
    assert abs(row["x_norm"] - 1.0) < 1e-9
    assert summarize(load_sample(path), n_boot=100, cluster="event")[0]["clusters"] == 1
