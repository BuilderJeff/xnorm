window.XNORM_RESULTS = {
  "meta": {
    "source": "Polymarket Gamma API and Data API v2 prices-history",
    "as_of": "2026-12-10",
    "per_bucket": 60,
    "seed": 7,
    "volume_min_usd": 1000,
    "xnorm_version": "0.1.0"
  },
  "cluster": "market",
  "n_boot": 2000,
  "total_markets": 319,
  "rows": [
    {
      "pool": "hourly",
      "bucket": "<1h",
      "markets": 19,
      "clusters": 19,
      "price_changes": 78,
      "x_norm": 1.434189679508138,
      "ci_low": 1.1224679367772783,
      "ci_high": 1.9098096853613487
    },
    {
      "pool": "hourly",
      "bucket": "1h-1d",
      "markets": 60,
      "clusters": 60,
      "price_changes": 1349,
      "x_norm": 1.2945065012773247,
      "ci_low": 1.0379553762663762,
      "ci_high": 1.5990868245801857
    },
    {
      "pool": "hourly",
      "bucket": "1d-7d",
      "markets": 60,
      "clusters": 60,
      "price_changes": 4905,
      "x_norm": 1.2198446740171363,
      "ci_low": 0.9704193231939139,
      "ci_high": 1.5320591826154564
    },
    {
      "pool": "hourly",
      "bucket": "7d-30d",
      "markets": 60,
      "clusters": 60,
      "price_changes": 9848,
      "x_norm": 1.1077238450594045,
      "ci_low": 0.8561787915764753,
      "ci_high": 1.39847533711058
    },
    {
      "pool": "3-hourly",
      "bucket": "30d-90d",
      "markets": 60,
      "clusters": 60,
      "price_changes": 38434,
      "x_norm": 4.247941012845593,
      "ci_low": 3.3436005718155193,
      "ci_high": 5.2731651420974615
    },
    {
      "pool": "3-hourly",
      "bucket": ">=90d",
      "markets": 60,
      "clusters": 60,
      "price_changes": 34724,
      "x_norm": 4.179103615988233,
      "ci_low": 3.3257290341214776,
      "ci_high": 5.198026758636291
    }
  ]
};
