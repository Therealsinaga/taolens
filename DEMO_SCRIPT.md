# Demo video script (2–3 min, screen recording + voice/captions)

**0:00 Hook.** "Before you burn TAO to join a Bittensor subnet — is it
healthy, or is it captured? TaoLens answers in one command. No API key, no
wallet, no install."
[Screen: README title + quick-start block]

**0:20 Sample + analyze.** Run:
`python3 tao_lens.py sample --out sample_snapshot.json`
`python3 tao_lens.py analyze sample_snapshot.json`
"This is synthetic demo data, labelled as such — the same command runs on a
real metagraph export. Stake Gini 0.72, top-10 wallets hold 70% — that's
concentration you would never see in a raw table. Health score 62: watch.
It also flags one coldkey behind multiple UIDs, and the miners whose
incentive is wildly out of line with their stake."

**1:10 Emission.** Run the emission command from README.
"Now the money question. A subnet taking 2% of network emission receives
72 TAO a day. A miner at 3% incentive earns about 0.89 TAO a day — so a
2.5 TAO registration burn pays back in under 3 days. Staking 500 TAO here
yields roughly 4.3% simple APY. Every assumption is a flag and printed in
the output — verify the era, don't trust hidden constants."

**1:50 Diff + tests.** Run diff on two snapshots, then
`python3 -m unittest discover -s tests -v`.
"Diff mode shows who entered, who left, whose incentive moved, and whether
concentration is drifting. Fifteen unit tests, standard library only."

**2:20 Close.** "TaoLens: the pre-registration check for miners, stakers
and subnet owners. Open source, MIT, Track 2. Roadmap: live RPC ingestion,
alerts, cross-subnet rankings. Thank you."
[Screen: repo URL + track name]
