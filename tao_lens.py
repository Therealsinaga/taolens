#!/usr/bin/env python3
"""TaoLens — Bittensor subnet health & emission analytics (stdlib only, no API keys).

Track 2 (Tools and Infrastructure) entry for the 2026 Bittensor Global Hackathon.

What it does
------------
1. `analyze`  — read a metagraph snapshot JSON (exported from btcli / taostats /
   your own subtensor script) and report concentration (Gini, HHI), role counts,
   zero-incentive miners, incentive-vs-stake divergence and a 0-100 health score.
2. `emission` — estimate daily TAO flow for a subnet / miner / validator / staker
   from first principles (block reward x blocks/day x shares), with break-even
   registration-burn maths. Every assumption is an explicit flag.
3. `diff`     — compare two snapshots: who entered/left, incentive movers,
   concentration drift.
4. `sample`   — write a deterministic synthetic snapshot so anyone can try the
   tool in 10 seconds without a wallet, node, or API key.

Snapshot format (list of neuron objects; extra fields are ignored):
  {"uid": 0, "hotkey": "5...", "coldkey": "5...", "stake": 1234.5,
   "incentive": 0.012, "dividends": 0.03, "emission": 1.23,
   "validator_permit": true, "active": true, "rank": 0.5, "trust": 0.9,
   "consensus": 0.8, "last_update": 1234567}
A top-level object {"netuid": 1, "block": 123, "neurons": [...]} also works.
`incentive`/`dividends` may be fractions (sum ~1) or percents (sum ~100);
TaoLens detects and normalises, and says which it assumed.
"""
from __future__ import annotations

import argparse
import json
import math
import random
import sys
from dataclasses import dataclass, field

BLOCK_SECONDS = 12  # Bittensor block time
BLOCKS_PER_DAY = 86_400 // BLOCK_SECONDS  # 7200


# --------------------------------------------------------------------------- #
# Loading / normalisation
# --------------------------------------------------------------------------- #
@dataclass
class Neuron:
    uid: int
    hotkey: str = ""
    coldkey: str = ""
    stake: float = 0.0
    incentive: float = 0.0
    dividends: float = 0.0
    emission: float = 0.0
    validator_permit: bool = False
    active: bool = True
    rank: float = 0.0
    trust: float = 0.0
    consensus: float = 0.0
    last_update: int = 0


@dataclass
class Snapshot:
    netuid: int | None = None
    block: int | None = None
    neurons: list[Neuron] = field(default_factory=list)
    notes: list[str] = field(default_factory=list)


def _f(v, default=0.0):
    try:
        return float(v)
    except (TypeError, ValueError):
        return default


def load_snapshot(path: str) -> Snapshot:
    with open(path, encoding="utf-8") as fh:
        raw = json.load(fh)
    snap = Snapshot()
    if isinstance(raw, dict):
        snap.netuid = raw.get("netuid")
        snap.block = raw.get("block")
        rows = raw.get("neurons") or raw.get("metagraph") or raw.get("data") or []
    elif isinstance(raw, list):
        rows = raw
    else:
        raise ValueError("snapshot must be a JSON list or an object with 'neurons'")
    if not isinstance(rows, list) or not rows:
        raise ValueError("snapshot contains no neurons")
    for i, r in enumerate(rows):
        if not isinstance(r, dict):
            raise ValueError(f"neuron #{i} is not an object")
        snap.neurons.append(Neuron(
            uid=int(r.get("uid", i)),
            hotkey=str(r.get("hotkey", "")),
            coldkey=str(r.get("coldkey", "")),
            stake=_f(r.get("stake")),
            incentive=_f(r.get("incentive")),
            dividends=_f(r.get("dividends")),
            emission=_f(r.get("emission")),
            validator_permit=bool(r.get("validator_permit", r.get("validatorPermit", False))),
            active=bool(r.get("active", True)),
            rank=_f(r.get("rank")), trust=_f(r.get("trust")),
            consensus=_f(r.get("consensus")),
            last_update=int(_f(r.get("last_update", r.get("lastUpdate", 0)))),
        ))
    # Normalise percent-style incentive/dividends (sum ~100) to fractions.
    for attr in ("incentive", "dividends"):
        total = sum(getattr(n, attr) for n in snap.neurons)
        if total > 1.5:  # cannot be fractions
            for n in snap.neurons:
                setattr(n, attr, getattr(n, attr) / 100.0)
            snap.notes.append(f"{attr} looked like percents (sum={total:.2f}); divided by 100")
    return snap


# --------------------------------------------------------------------------- #
# Statistics
# --------------------------------------------------------------------------- #
def gini(values: list[float]) -> float:
    """Gini coefficient in [0,1]. 0 = perfectly equal, 1 = one holder has all."""
    xs = sorted(max(0.0, v) for v in values)  # zeros count: earning nothing is inequality
    n = len(xs)
    if n == 0:
        return 0.0
    total = sum(xs)
    if total == 0:
        return 0.0
    cum = sum((i + 1) * x for i, x in enumerate(xs))
    return (2 * cum) / (n * total) - (n + 1) / n


def hhi(values: list[float]) -> float:
    """Herfindahl-Hirschman Index on shares, scaled 0..10000 (antitrust scale)."""
    total = sum(values)
    if total <= 0:
        return 0.0
    return sum((100 * v / total) ** 2 for v in values)


def top_share(values: list[float], k: int) -> float:
    total = sum(values)
    if total <= 0:
        return 0.0
    return sum(sorted(values, reverse=True)[:k]) / total


def analyze(snap: Snapshot) -> dict:
    ns = snap.neurons
    validators = [n for n in ns if n.validator_permit]
    miners = [n for n in ns if not n.validator_permit]
    stakes = [n.stake for n in ns]
    incentives = [n.incentive for n in miners]
    total_stake = sum(stakes)
    zero_inc = [n for n in miners if n.incentive <= 0]
    inactive = [n for n in ns if not n.active]

    # Incentive-vs-stake divergence: miners earning far more/less incentive
    # than their stake share would predict — a cheap consensus-anomaly flag.
    divergences = []
    if total_stake > 0:
        for n in miners:
            stake_share = n.stake / total_stake
            divergences.append((abs(n.incentive - stake_share), n.uid,
                                n.incentive, stake_share))
    divergences.sort(reverse=True)

    # Coldkey concentration: one owner behind many UIDs (Sybil smell).
    by_coldkey: dict[str, int] = {}
    for n in ns:
        if n.coldkey:
            by_coldkey[n.coldkey] = by_coldkey.get(n.coldkey, 0) + 1
    multi_uid_owners = {k: v for k, v in by_coldkey.items() if v > 1}

    stake_gini, inc_gini = gini(stakes), gini(incentives)
    stake_hhi = hhi(stakes)
    zero_frac = len(zero_inc) / len(miners) if miners else 0.0

    # Health score: transparent, documented penalties (see README).
    score = 100.0
    score -= 35 * stake_gini                      # stake concentration
    score -= 25 * inc_gini                        # incentive concentration
    score -= 20 * zero_frac                       # miners earning nothing
    score -= 10 * (len(inactive) / len(ns))       # inactive neurons
    if len(validators) < 4:
        score -= 10                               # too few validators
    score = max(0.0, min(100.0, score))

    return {
        "netuid": snap.netuid, "block": snap.block, "notes": snap.notes,
        "neurons": len(ns), "validators": len(validators), "miners": len(miners),
        "inactive": len(inactive),
        "total_stake_tao": round(total_stake, 4),
        "stake_gini": round(stake_gini, 4), "incentive_gini": round(inc_gini, 4),
        "stake_hhi": round(stake_hhi, 1),
        "top1_stake_share": round(top_share(stakes, 1), 4),
        "top10_stake_share": round(top_share(stakes, 10), 4),
        "zero_incentive_miners": len(zero_inc),
        "zero_incentive_frac": round(zero_frac, 4),
        "multi_uid_coldkeys": len(multi_uid_owners),
        "max_uids_one_coldkey": max(multi_uid_owners.values(), default=1),
        "top_divergences": [
            {"uid": uid, "incentive": round(inc, 6), "stake_share": round(ss, 6),
             "abs_gap": round(gap, 6)}
            for gap, uid, inc, ss in divergences[:5]
        ],
        "health_score": round(score, 1),
        "verdict": ("healthy" if score >= 70 else
                    "watch" if score >= 45 else "concentrated / fragile"),
    }


# --------------------------------------------------------------------------- #
# Emission maths
# --------------------------------------------------------------------------- #
def emission_estimate(*, block_reward_tao: float, subnet_share: float,
                      miner_incentive: float = 0.0, validator_dividends: float = 0.0,
                      stake_tao: float = 0.0, total_subnet_stake_tao: float = 0.0,
                      tao_price_usd: float | None = None,
                      registration_burn_tao: float | None = None) -> dict:
    """First-principles daily TAO flow. All shares are fractions in [0,1].

    Model (documented, deliberately simple): network emission per day =
    block_reward * 7200 blocks. A subnet receives `subnet_share` of it.
    Inside a subnet the emission splits 41% miners / 41% validators+stakers /
    18% subnet owner (the long-standing Bittensor split); a miner then gets
    `miner_incentive` of the miner pool, a validator `validator_dividends`
    of the validator pool, and a staker a pro-rata slice of the validator
    pool by stake. Verify the split/reward for the current era before
    trusting absolute numbers — that is why they are flags, not constants
    buried in code.
    """
    for name, v in (("subnet_share", subnet_share),
                    ("miner_incentive", miner_incentive),
                    ("validator_dividends", validator_dividends)):
        if not 0.0 <= v <= 1.0:
            raise ValueError(f"{name} must be a fraction in [0,1], got {v}")
    if block_reward_tao < 0:
        raise ValueError("block_reward_tao must be >= 0")

    network_day = block_reward_tao * BLOCKS_PER_DAY
    subnet_day = network_day * subnet_share
    miner_pool, validator_pool, owner_pool = (0.41 * subnet_day,
                                              0.41 * subnet_day,
                                              0.18 * subnet_day)
    out = {
        "assumptions": {
            "block_reward_tao": block_reward_tao, "blocks_per_day": BLOCKS_PER_DAY,
            "subnet_share": subnet_share, "split_miner_validator_owner": [0.41, 0.41, 0.18],
        },
        "network_tao_per_day": round(network_day, 4),
        "subnet_tao_per_day": round(subnet_day, 4),
        "miner_pool_tao_per_day": round(miner_pool, 4),
        "validator_pool_tao_per_day": round(validator_pool, 4),
        "owner_pool_tao_per_day": round(owner_pool, 4),
        "miner_tao_per_day": round(miner_pool * miner_incentive, 6),
        "validator_tao_per_day": round(validator_pool * validator_dividends, 6),
    }
    if stake_tao > 0 and total_subnet_stake_tao > 0:
        if stake_tao > total_subnet_stake_tao:
            raise ValueError("stake_tao cannot exceed total_subnet_stake_tao")
        staker_day = validator_pool * stake_tao / total_subnet_stake_tao
        out["staker_tao_per_day"] = round(staker_day, 6)
        out["staker_simple_apy_pct"] = round(100 * staker_day * 365 / stake_tao, 2)
    if tao_price_usd:
        for k in ("subnet_tao_per_day", "miner_tao_per_day", "validator_tao_per_day"):
            out[k.replace("_tao_", "_usd_")] = round(out[k] * tao_price_usd, 2)
    if registration_burn_tao is not None and out["miner_tao_per_day"] > 0:
        out["burn_break_even_days"] = round(
            registration_burn_tao / out["miner_tao_per_day"], 1)
    return out


# --------------------------------------------------------------------------- #
# Snapshot diff
# --------------------------------------------------------------------------- #
def diff(a: Snapshot, b: Snapshot) -> dict:
    am = {n.uid: n for n in a.neurons}
    bm = {n.uid: n for n in b.neurons}
    movers = []
    for uid in sorted(set(am) & set(bm)):
        d = bm[uid].incentive - am[uid].incentive
        if abs(d) > 1e-9:
            movers.append({"uid": uid, "incentive_delta": round(d, 6),
                           "stake_delta": round(bm[uid].stake - am[uid].stake, 4)})
    movers.sort(key=lambda m: abs(m["incentive_delta"]), reverse=True)
    ha, hb = analyze(a), analyze(b)
    return {
        "entered_uids": sorted(set(bm) - set(am)),
        "left_uids": sorted(set(am) - set(bm)),
        "top_incentive_movers": movers[:10],
        "health_before": ha["health_score"], "health_after": hb["health_score"],
        "stake_gini_before": ha["stake_gini"], "stake_gini_after": hb["stake_gini"],
        "total_stake_before": ha["total_stake_tao"],
        "total_stake_after": hb["total_stake_tao"],
    }


# --------------------------------------------------------------------------- #
# Deterministic sample data
# --------------------------------------------------------------------------- #
def sample_snapshot(netuid: int = 1, neurons: int = 64, seed: int = 42) -> dict:
    rng = random.Random(seed)
    rows, raw_inc, raw_div = [], [], []
    for uid in range(neurons):
        is_val = uid < 8
        stake = round(rng.lognormvariate(6.5, 1.4) * (8 if is_val else 1), 4)
        inc = 0.0 if is_val else rng.random() ** 2
        div = rng.random() ** 2 if is_val else 0.0
        raw_inc.append(inc); raw_div.append(div)
        rows.append({
            "uid": uid, "hotkey": f"5SampleHotkey{uid:04d}",
            "coldkey": f"5SampleColdkey{uid // 3:04d}" if uid % 7 == 0
                       else f"5SampleColdkey{uid:04d}",
            "stake": stake, "incentive": inc, "dividends": div,
            "emission": 0.0, "validator_permit": is_val,
            "active": rng.random() > 0.05,
            "rank": round(rng.random(), 4), "trust": round(rng.random(), 4),
            "consensus": round(rng.random(), 4), "last_update": 3_000_000 - uid,
        })
    si, sd = sum(raw_inc) or 1, sum(raw_div) or 1
    for r in rows:
        r["incentive"] = round(r["incentive"] / si, 8)
        r["dividends"] = round(r["dividends"] / sd, 8)
    return {"netuid": netuid, "block": 3_000_000,
            "note": "SYNTHETIC sample generated by `tao_lens.py sample` — not live chain data",
            "neurons": rows}


# --------------------------------------------------------------------------- #
# Reporting / CLI
# --------------------------------------------------------------------------- #
def render_markdown(report: dict, title: str) -> str:
    lines = [f"# {title}", ""]
    for k, v in report.items():
        if isinstance(v, (dict, list)):
            lines += [f"## {k}", "", "```json",
                      json.dumps(v, indent=2), "```", ""]
        else:
            lines.append(f"- **{k}**: {v}")
    return "\n".join(lines) + "\n"


def main(argv=None) -> int:
    p = argparse.ArgumentParser(prog="tao_lens", description=__doc__.splitlines()[0])
    sub = p.add_subparsers(dest="cmd", required=True)

    a = sub.add_parser("analyze", help="health/concentration report for a snapshot")
    a.add_argument("snapshot"); a.add_argument("--md", action="store_true")

    e = sub.add_parser("emission", help="daily TAO flow estimate")
    e.add_argument("--block-reward", type=float, default=0.5,
                   help="TAO per block (default 0.5 post-first-halving; verify era)")
    e.add_argument("--subnet-share", type=float, required=True,
                   help="subnet share of network emission, fraction 0..1")
    e.add_argument("--miner-incentive", type=float, default=0.0)
    e.add_argument("--validator-dividends", type=float, default=0.0)
    e.add_argument("--stake", type=float, default=0.0)
    e.add_argument("--total-subnet-stake", type=float, default=0.0)
    e.add_argument("--tao-price-usd", type=float, default=None)
    e.add_argument("--registration-burn", type=float, default=None)
    e.add_argument("--md", action="store_true")

    d = sub.add_parser("diff", help="compare two snapshots")
    d.add_argument("before"); d.add_argument("after"); d.add_argument("--md", action="store_true")

    s = sub.add_parser("sample", help="write a synthetic snapshot to try the tool")
    s.add_argument("--out", default="sample_snapshot.json")
    s.add_argument("--netuid", type=int, default=1)
    s.add_argument("--neurons", type=int, default=64)
    s.add_argument("--seed", type=int, default=42)

    args = p.parse_args(argv)
    try:
        if args.cmd == "sample":
            data = sample_snapshot(args.netuid, args.neurons, args.seed)
            with open(args.out, "w", encoding="utf-8") as fh:
                json.dump(data, fh, indent=2)
            print(f"wrote {args.out} ({args.neurons} synthetic neurons, netuid {args.netuid})")
            return 0
        if args.cmd == "analyze":
            report, title = analyze(load_snapshot(args.snapshot)), "TaoLens subnet report"
        elif args.cmd == "diff":
            report = diff(load_snapshot(args.before), load_snapshot(args.after))
            title = "TaoLens snapshot diff"
        else:
            report = emission_estimate(
                block_reward_tao=args.block_reward, subnet_share=args.subnet_share,
                miner_incentive=args.miner_incentive,
                validator_dividends=args.validator_dividends,
                stake_tao=args.stake, total_subnet_stake_tao=args.total_subnet_stake,
                tao_price_usd=args.tao_price_usd,
                registration_burn_tao=args.registration_burn)
            title = "TaoLens emission estimate"
    except (OSError, ValueError, json.JSONDecodeError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    print(render_markdown(report, title) if args.md else json.dumps(report, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
