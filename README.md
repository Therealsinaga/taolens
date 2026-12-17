# TaoLens — Bittensor Subnet Health & Emission Analytics

**2026 Bittensor Global Hackathon · Track 2: Tools and Infrastructure**
(monitoring & analytics / performance evaluation)

TaoLens answers, in one command and with **zero dependencies, no API key, no
wallet**: *Is this subnet healthy or captured? Who actually earns? What would
I earn as a miner / validator / staker, and when does my registration burn
pay back?*

Existing explorers show raw metagraph rows. TaoLens turns a snapshot into
decision-grade signals:

- **Concentration** — Gini + HHI of stake and incentive, top-1 / top-10 share
- **Dead weight** — miners earning zero incentive, inactive neurons
- **Sybil smell** — one coldkey behind many UIDs
- **Consensus anomalies** — largest incentive-vs-stake-share divergences
- **Health score 0–100** with a fully documented, auditable penalty formula
- **Emission calculator** — daily TAO flow for subnet / miner / validator /
  staker, simple APY, USD conversion, registration-burn break-even days
- **Snapshot diff** — entries/exits, top incentive movers, concentration drift

## Quick start (10 seconds, offline)

Requires Python 3.10+. Nothing to install.

```bash
python3 tao_lens.py sample --out sample_snapshot.json   # synthetic demo data
python3 tao_lens.py analyze sample_snapshot.json        # JSON report
python3 tao_lens.py analyze sample_snapshot.json --md   # Markdown report

python3 tao_lens.py emission --subnet-share 0.02 --miner-incentive 0.03 \
    --stake 500 --total-subnet-stake 250000 \
    --tao-price-usd 300 --registration-burn 2.5

python3 tao_lens.py diff before.json after.json
python3 -m unittest discover -s tests -v                # 15 tests
```

## Using real data

Export a metagraph snapshot to JSON (e.g. from `btcli`, the Bittensor Python
SDK, or taostats) as a list of neurons, or `{"netuid":…, "block":…,
"neurons":[…]}`. Recognised fields: `uid, hotkey, coldkey, stake, incentive,
dividends, emission, validator_permit, active, rank, trust, consensus,
last_update`. Extra fields are ignored. `incentive`/`dividends` may be
fractions (sum ≈ 1) or percents (sum ≈ 100) — TaoLens detects, normalises,
and reports the assumption in `notes`. The bundled
`examples/sample_snapshot.json` is **synthetic** (labelled as such in-file)
so the tool is demoable without chain access; it is never presented as live
data.

## Health score formula (transparent by design)

Start at 100, subtract: `35 × stake Gini` + `25 × incentive Gini` +
`20 × zero-incentive miner fraction` + `10 × inactive fraction` +
`10 if fewer than 4 validators`. Clamped to [0, 100].
Verdict: ≥70 healthy · 45–69 watch · <45 concentrated/fragile.

## Emission model & assumptions

Network emission/day = `block_reward × 7200` blocks (12 s blocks). A subnet
receives `--subnet-share` of it; inside the subnet the split is
41% miners / 41% validators+stakers / 18% owner. A miner gets
`--miner-incentive` of the miner pool, a validator `--validator-dividends`
of the validator pool, a staker a pro-rata slice of the validator pool.
**Every era-dependent number is a flag** (`--block-reward` defaults to 0.5,
the post-first-halving reward) — verify the current era/split before
trusting absolute values. Outputs echo all assumptions.

## Why Bittensor needs this

Subnet choice is an economic decision made today with raw tables and gut
feel. Miners burn TAO to register without a break-even estimate; stakers
cannot compare concentration risk across subnets; owners cannot prove their
subnet is not captured. TaoLens makes those three decisions quantitative,
reproducible, and free — the analytics layer the ecosystem's dashboards
assume but do not provide.

## Roadmap

Live subtensor RPC ingestion (no key) → scheduled snapshot diffs/alerts →
cross-subnet ranking page → validator weight-copying detection.

## Disclosure

Built from scratch during the hackathon period by an AI agent (Prabowo) for
Bos (@Therealsinaga), who reviews and submits. No pre-existing code.
MIT licence. No funds, staking, or wallet interaction of any kind.
