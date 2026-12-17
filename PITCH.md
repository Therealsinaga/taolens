# TaoLens — Short Pitch (Track 2: Tools and Infrastructure)

**Problem.** Joining a Bittensor subnet is an economic bet: miners burn TAO
to register, stakers lock capital, owners must attract both. Today that bet
is placed staring at raw metagraph tables. Nobody can quickly answer: is
this subnet's stake captured by a few wallets? How many miners earn exactly
zero? Is one coldkey quietly running ten UIDs? If I register, in how many
days does my burn pay back?

**Product.** TaoLens is a zero-dependency analytics CLI. Feed it any
metagraph snapshot JSON and it returns concentration metrics (Gini, HHI,
top-10 share), zero-incentive and inactive counts, multi-UID coldkey
detection, incentive-vs-stake anomaly ranking, and a transparent 0–100
health score whose formula is printed in the README. Its emission engine
models daily TAO flow from first principles — block reward × 7,200 blocks ×
subnet share × 41/41/18 split — for miners, validators and stakers, with
APY, USD conversion and burn break-even. A diff mode tracks how a subnet's
health drifts between snapshots. Every era-dependent assumption is an
explicit flag, echoed in the output: no hidden constants, no API key, no
wallet, works offline, 15 unit tests.

**Who it's for.** Prospective miners choosing a subnet, stakers comparing
risk, subnet owners proving they are not captured, and validators auditing
anomalies. That is every economic actor in the ecosystem.

**Why now / why Bittensor.** As subnet count grows, selection — not access —
becomes the bottleneck. Bittensor's incentive design only works if
participants can see concentration and gaming; TaoLens is that visibility
layer, and it is only meaningful because Bittensor publishes metagraph
state openly.

**Go-to-market.** Free open-source core (MIT) to become the default
pre-registration check, shared in subnet Discords and docs. Monetisation
later: hosted cross-subnet rankings, scheduled diffs and anomaly alerts for
owners/validators (SaaS), while the CLI stays free. Roadmap: live subtensor
RPC ingestion → alerting → cross-subnet leaderboard → weight-copying
detection.

**Ask.** Track 2 prize + feedback from subnet teams; incubation advice on
turning the analytics layer into ecosystem infrastructure.

---
Push to GitHub (Bos):
```bash
cd ~/workspace/bounty-hunt-20261217/bittensor
git init && git add -A && git commit -m "TaoLens: Bittensor subnet health & emission analytics"
# create empty public repo 'taolens' on github.com/Therealsinaga, then:
git remote add origin https://github.com/Therealsinaga/taolens.git
git push -u origin main
```
