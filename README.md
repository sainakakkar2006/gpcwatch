# gpcwatch

<!-- BADGES:START -->
<p align="center">
  <img src="https://img.shields.io/badge/python-3.10%2B-blue" alt="Python 3.10+">
  <img src="https://img.shields.io/badge/Playwright-Chromium-green" alt="Playwright Chromium">
  <img src="https://img.shields.io/badge/sites%20crawled-500-orange" alt="500 sites crawled">
  <img src="https://img.shields.io/badge/license-MIT-green" alt="MIT license">
</p>
<!-- BADGES:END -->

Author: Saina Kakkar

### Project Description

Global Privacy Control (GPC) is a signal a browser sends to say "do not sell or share my data". In California it is a legal opt-out, and in 2026 states moved from writing these laws to enforcing them. I wanted to see for myself what happens when a site receives it.

gpcwatch visits each site twice in a fresh Chromium browser, once normally and once with GPC on (the `Sec-GPC: 1` header and `navigator.globalPrivacyControl = true`). After each visit it reads the opt-out signals a site exposes in the browser:

- the **US Privacy string** (`__uspapi` or the `usprivacy` cookie), where the third character `Y` means opted out,
- the **GPP** data from `__gpp('ping')`, with its SaleOptOut, SharingOptOut and TargetedAdvertisingOptOut fields and its Gpc flag,
- **OneTrust's** `OptanonConsent` cookie, where `isGpcEnabled=1` means OneTrust acted on the signal, and
- `/.well-known/gpc.json`, where a site can say it honors GPC.

It also counts how often page scripts read `navigator.globalPrivacyControl` and how many hosts from a short ad and analytics list load. That last count is only supporting evidence.

**This is not a new method.** Hausladen et al. measured GPC compliance with these same four signals on 11,708 sites ([USENIX Security 2025](https://www.usenix.org/conference/usenixsecurity25/presentation/hausladen)), and their crawler is open source ([privacy-tech-lab/gpc-web-crawler](https://github.com/privacy-tech-lab/gpc-web-crawler)). An earlier paper from the same group found only 12% of 464 sites with a US Privacy string honoring GPC ([PoPETs 2023](https://petsymposium.org/popets/2023/popets-2023-0052.php)). gpcwatch is my own small version of that approach, run in December 2026 with Playwright, so I could understand the signals by building it.

### What I found (Dec 16, 2026, top 500 Tranco sites, from California)

| | Sites |
|---|---|
| Reached on both visits | 241 of 500 |
| Blocked the automated browser with an error page | 77 |
| Did not load (no web page at that name, timeout, TLS error) | 182 |
| Showed an opt-out mechanism in the browser | 61 (25% of reached) |
| Page scripts read `navigator.globalPrivacyControl` | 101 (42%) |
| Publish `gpc.json` with `"gpc": true` | 12 (5%) |

Labels for the 241 sites reached on both visits:

| Label | Sites |
|---|---|
| honors (a signal flipped to opted out when GPC was on) | 55 |
| ignores (a signal saw GPC and stayed "not opted out") | 4 |
| no signal (nothing visible in the browser) | 182 |

All 16 sites with a US Privacy string flipped it to opted out under GPC, and all 16 with GPP set the opt-out fields to 1. The 4 "ignores" are OneTrust sites that recorded the browser's flag (`browserGpcFlag=1`) and kept `isGpcEnabled=0`.

My honor rate among sites with a signal (90%) is much higher than the 43 to 45% Hausladen et al. report. I do not think these numbers compare. My sample is the 500 most popular domains, which are large, well-configured sites, and I only looked at home pages. Theirs is 3,000+ sites with evidence of selling or sharing data, and they require every implemented string to agree. With 61 sites, one run and one vantage point, my numbers are a snapshot, not a finding.

Full results: [results/summary.md](results/summary.md). `make report` also writes a per-site table with the evidence for each label (`results/sites.csv`).

### How it works

```mermaid
flowchart LR
  list[Tranco top N] --> crawl[crawl: 4 workers, each its own Chromium]
  crawl --> v1[visit 1: normal]
  crawl --> v2[visit 2: Sec-GPC header + navigator.globalPrivacyControl]
  v1 --> run[run.jsonl, one line per visit]
  v2 --> run
  run --> label[signals.label: compare the two visits]
  label --> out[summary.md, sites.csv, sites.json]
```

| Part | What it does |
|---|---|
| `src/gpcwatch/crawl.py` | One visit: fresh context, GPC on or off, read the signals, cookies and requested hosts |
| `src/gpcwatch/signals.py` | Parse each signal and label a site from its two visits |
| `src/gpcwatch/analyze.py` | Turn a run into per-site results and the summary |
| `src/gpcwatch/domains.py` | First-party versus third-party hosts, and the short tracker list |
| `src/gpcwatch/cli.py` | `fetch-list`, `visit`, `crawl` (resumable), `report` |

### Setup

1. `make setup` (a virtualenv, Playwright and its Chromium build, about 190 MB)
2. `make list` (downloads the Tranco list and keeps the top 500)
3. `make crawl SITES=data/tranco-<id>-top500.csv` (about 30 minutes for 500 sites with 4 workers; rerun to resume)
4. `make report RUN=data/run-<date>.jsonl`

To check one site: `PYTHONPATH=src .venv/bin/python -m gpcwatch visit example.com`.

Raw visit records stay in `data/`, which git ignores, because they hold cookie values such as consent IDs.

### Verify

- `make test` runs 38 tests with no browser: each signal parser, every label rule (including the OneTrust case below), domain helpers, and a full report from a fixture run.
- `gpcwatch visit cnn.com` should show the GPP opt-out fields going from 2 to 1 and `isGpcEnabled=1` on the GPC visit.

### Limits

- **Only what the browser can see.** A site can honor GPC on its servers with no client-side signal. Those sites are "no signal", not "ignores".
- **No bot evasion.** 77 sites answered the headless browser with an error page. gpcwatch counts them as blocked and does not try to get past those checks, so its sample leans toward sites that tolerate automated visits.
- **One place, one time.** One crawl from a residential connection in California, home pages only, not logged in, first visit. Sites treat other states and logged-in users differently.
- **The tracker count is noisy.** Ads rotate between visits, and the list is a short hand-picked one. It is reported, never used for a label.
- **A label is not a legal conclusion.** It describes what the page exposed during two visits.
- The registrable-domain helper skips the public suffix list (no extra download) and gets rare suffixes wrong.

### Additional Notes

I could have stopped at "send the header and see if the cookie changes", but the interesting part was how many different places a site records its answer, and how easy it is to read them wrong.

Problems I ran into:

- **My first OneTrust rule was wrong.** The first full report said 97% of sites with a signal honored GPC and none ignored it. That was too good, so I counted the evidence. My rule treated `browserGpcFlag=1` as honoring, but that flag only records what the browser sent. `isGpcEnabled` is what shows OneTrust acted on it. Fixing the rule moved 4 sites to "ignores", and there is now a test built from that real-world case.
- **The crawl crashed at site 26.** Some consent managers return JavaScript Date objects inside GPP sections, Playwright hands them back as Python datetimes, and the JSON writer stopped the whole run. Records now store dates as text, one broken site can no longer stop a crawl, and the crawl resumes where it left off.
- **Bot checks.** The first site I tried answered with HTTP 403 to the headless browser. I chose to count those as blocked instead of disguising the browser.
- **Prior art.** I searched for existing GPC studies after starting and found that the Wesleyan and Princeton team had already done this properly and at scale. I kept the project as a learning re-measurement and say so above.
