"""Command line interface: ``xnorm pull`` and ``xnorm report``."""

from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

from .polymarket import PolymarketClient
from .sample import draw_sample, load_sample, save_sample, summarize


def _table(rows: list[dict]) -> str:
    head = f"{'sampling':<9} {'lifetime':<8} {'markets':>7} {'changes':>8} {'x_norm':>7}  95% CI"
    lines = [head, "-" * len(head)]
    for r in rows:
        lines.append(
            f"{r['pool']:<9} {r['bucket']:<8} {r['markets']:>7} {r['price_changes']:>8} "
            f"{r['x_norm']:>7.3f}  [{r['ci_low']:.3f}, {r['ci_high']:.3f}]"
        )
    return "\n".join(lines)


def _pull(args: argparse.Namespace) -> int:
    if args.as_of:
        as_of = int(datetime.strptime(args.as_of, "%Y-%m-%d").replace(tzinfo=timezone.utc).timestamp())
    else:
        as_of = int(datetime.now(timezone.utc).replace(hour=0, minute=0, second=0, microsecond=0).timestamp())
    client = PolymarketClient(cache_dir=args.cache_dir, min_interval=args.min_interval)
    sample = draw_sample(client, as_of, per_bucket=args.per_bucket, seed=args.seed)
    save_sample(sample, args.out)
    print(f"wrote {len(sample['markets'])} markets to {args.out} ({client.network_requests} network requests)")
    return 0


def _report(args: argparse.Namespace) -> int:
    sample = load_sample(args.sample)
    rows = summarize(sample, n_boot=args.boot, cluster=args.cluster)
    print(_table(rows))
    payload = {
        "meta": sample["meta"],
        "cluster": args.cluster,
        "n_boot": args.boot,
        "total_markets": sum(r["markets"] for r in rows),
        "rows": rows,
    }
    if args.json:
        Path(args.json).write_text(json.dumps(payload, indent=2) + "\n")
        print(f"\nwrote {args.json}")
    if args.site_js:
        # the static page loads this with a script tag, so it also works from file://
        Path(args.site_js).write_text("window.XNORM_RESULTS = " + json.dumps(payload, indent=2) + ";\n")
        print(f"wrote {args.site_js}")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="xnorm", description="Excess volatility on Polymarket price paths.")
    sub = parser.add_subparsers(dest="cmd", required=True)

    pull = sub.add_parser("pull", help="draw a sample of resolved Polymarket markets and store it")
    pull.add_argument("--out", default="data/sample.json.gz")
    pull.add_argument("--cache-dir", default=".cache/xnorm")
    pull.add_argument("--per-bucket", type=int, default=60, help="markets per lifetime bucket and pool")
    pull.add_argument("--seed", type=int, default=7)
    pull.add_argument("--as-of", help="UTC date YYYY-MM-DD that fixes the sampling window (default today)")
    pull.add_argument("--min-interval", type=float, default=0.4, help="seconds between requests")
    pull.set_defaults(func=_pull)

    rep = sub.add_parser("report", help="compute x_norm by lifetime bucket from a stored sample")
    rep.add_argument("sample", nargs="?", default="data/sample.json.gz")
    rep.add_argument("--boot", type=int, default=2000, help="bootstrap draws")
    rep.add_argument("--cluster", choices=["market", "event"], default="market")
    rep.add_argument("--json", help="also write the table to this JSON file")
    rep.add_argument("--site-js", help="also write the table as a script for site/index.html")
    rep.set_defaults(func=_report)

    args = parser.parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
