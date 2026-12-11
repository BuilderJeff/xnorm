# xnorm

Normalized excess volatility for binary prediction-market prices, as defined in Adrian, C. Camerer and C. Camerer (2026), [Excess Volatility in Prediction Markets: Evidence from Polymarket and Kalshi](https://papers.ssrn.com/sol3/papers.cfm?abstract_id=7705802). The package computes the statistic for any set of price paths, includes a small Polymarket client, and has a command line tool that draws a sample of resolved markets and reports the statistic by market lifetime.

## What x_norm measures

A prediction-market price is a probability. If it is an unbiased forecast, it is a martingale: the expected next price equals the current price, and the price only moves when information arrives. For a market that resolves to 0 or 1 this pins down how much the price should move in total. The uncertainty at price p is u = p(1 - p), which is largest at 0.5 and zero at 0 or 1. Over the life of a market the uncertainty falls from its starting value to zero, and under a martingale the sum of squared price changes equals that drop on average.

x_norm is the ratio of the two. Movement m is the sum of squared price changes along each path, uncertainty reduction r is u at the first price minus u at the last, and x_norm is the sum of m over the sum of r across all paths. A value of 1 is the martingale benchmark. A value of 2 means prices moved twice as much as the uncertainty they resolved. Paths are sampled at a fixed interval (the first price in each interval, with the settlement value appended), because the statistic depends on how finely time is cut.

## Install

```
git clone https://github.com/BuilderJeff/xnorm
cd xnorm
pip install -e ".[test]"
```

Python 3.9 or newer. The only runtime dependency is NumPy.

## Usage

```python
import numpy as np
from xnorm import x_norm, path_terms, bootstrap_ci, with_settlement

# each path is a list of prices, ending at the settlement (0 or 1)
paths = [[0.50, 0.62, 0.55, 0.80, 1.0], [0.30, 0.20, 0.35, 0.10, 0.0], [0.70, 0.90, 1.0]]
print("x_norm:", x_norm(paths))

terms = [path_terms(p) for p in paths]
m = np.array([t.movement for t in terms])
r = np.array([t.reduction for t in terms])
print("95% CI:", bootstrap_ci(m, r, n_boot=1000))  # resamples whole paths
print(with_settlement([0.4, 0.6], 1))  # appends the settlement value: [0.4 0.6 1. ]
```

`resample_first(times, prices, step)` keeps the first price in each interval of `step` seconds, and `bootstrap_ci` takes a `clusters` argument so that paths from one event can be resampled together.

## Command line

```
xnorm pull --as-of 2026-12-10 --out data/sample.json.gz
xnorm report data/sample.json.gz --cluster market --boot 2000 --site-js site/results.js
```

`pull` reads Polymarket's public Gamma API and Data API one request at a time, 0.4 seconds apart, retries on rate limits, and caches every response under `.cache/xnorm`. `report` needs no network. It prints a table and can write JSON or the script that `site/index.html` loads. `--cluster event` resamples whole events instead of single markets.

The sample used below is committed as `data/sample.json.gz`, so `report` runs without pulling.

## How the sample was drawn

Polymarket's price-history endpoint is `data-api.polymarket.com/v2/prices-history`. The older CLOB endpoint now returns 410. Explicit time windows are capped at 15 days, and hourly buckets exist only for roughly the last three months, while 3-hour buckets are kept permanently. That shapes the sample.

- Candidates are resolved markets with two outcomes, a 0 or 1 settlement, listed start and end dates, and at least 1,000 USD of volume. The first outcome's price path is used, since the second mirrors it. Questions that name a crypto asset are dropped with a keyword filter.
- Hourly pool: markets listed in the 85 days before 2026-12-10, scanned newest first through up to 400 pages of 100 markets. Within each lifetime bucket a reservoir sample of 60 is kept with a fixed seed.
- 3-hourly pool: markets listed before about 100 days earlier and scheduled to end after about 70 days earlier, so the scheduled lifetime is at least 30 days. Up to 60 pages are scanned and 60 markets kept in each of the 30d-90d and >=90d buckets.
- Lifetime is the scheduled time from listed start to listed end. Paths run from the first returned price to the settlement.

319 markets are in the sample. The hourly 30d-90d group is empty because no market in the hourly pool had a lifetime that long.

## Results

Computed by this package on that sample. 95% intervals are from 2000 bootstrap draws resampling markets.

| prices | lifetime | markets | price changes | x_norm | 95% CI |
|---|---|---|---|---|---|
| hourly | <1h | 19 | 78 | 1.434 | [1.122, 1.910] |
| hourly | 1h-1d | 60 | 1349 | 1.295 | [1.038, 1.599] |
| hourly | 1d-7d | 60 | 4905 | 1.220 | [0.970, 1.532] |
| hourly | 7d-30d | 60 | 9848 | 1.108 | [0.856, 1.398] |
| 3-hourly | 30d-90d | 60 | 38434 | 4.248 | [3.344, 5.273] |
| 3-hourly | >=90d | 60 | 34724 | 4.179 | [3.326, 5.198] |

The paper's results cover 2.6 million markets on Polymarket and Kalshi. This table does not replace them. A static page with a chart is in `site/`, and it can be served from GitHub Pages by pointing Pages at that folder.

## Limitations

- The sample is a few hundred markets split into six groups, so the intervals are wide and neighboring groups cannot be told apart.
- Hourly and 3-hourly values use different sampling intervals and should not be compared. There is no pooled figure because the groups are capped by quota.
- Polymarket does not document how a bucket price is formed. If it is a last trade or a midpoint, the statistic can pick up bid-ask noise, which the paper discusses.
- The crypto filter is a keyword match and is rougher than the paper's exclusion. Combination contracts are not filtered.
- Only markets with at least 1,000 USD of volume were considered, and only Polymarket is covered.
- Sibling markets of one event are correlated. Intervals cluster by market by default, and `--cluster event` gives the event version.

## Tests

```
pytest
```

The tests include simulated Bayesian belief paths, where x_norm comes out near 1, and overreacting or noisy paths, where it is well above 1. The API client is tested against a fake transport.

## Citation

See `CITATION.cff`. The paper:

Adrian, J., Camerer, C., and Camerer, C. (2026). Excess Volatility in Prediction Markets: Evidence from Polymarket and Kalshi. SSRN 7705802.

## License

MIT.
