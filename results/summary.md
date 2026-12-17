# gpcwatch results

Run: 2026-12-16 17:58 PST to 2026-12-16 18:25 PST, from a residential connection in California. Sites: top 500 of the Tranco list `5QVVN`. Each site was visited twice in a fresh Chromium context, without and with Global Privacy Control.

- Reached on both visits: 241 of 500. Blocked the automated browser with an error page: 77. Did not load (no web page at that name, timeout, TLS error): 182
- Showed an opt-out mechanism in the browser (US Privacy string, GPP or OneTrust): 61 (25%)
  - US Privacy string: 16, GPP: 16, OneTrust cookie: 45
- Page scripts read `navigator.globalPrivacyControl`: 101 (42%)
- Publish `/.well-known/gpc.json` with `"gpc": true`: 12 (5%)

## Labels (sites reached on both visits)

| Label | Sites | Share of sites with a mechanism |
|---|---|---|
| honors | 55 | 55 (90%) |
| ignores | 4 | 4 (7%) |
| mixed | 0 | 0 (0%) |
| no signal | 182 |  |

"no signal" means the site showed no opt-out mechanism in the browser. It may still honor GPC on its servers; gpcwatch cannot see that and does not guess.

## Tracker requests (supporting count, not used for labels)

Of 140 sites that loaded at least one host from the short tracker list, 71 loaded fewer tracker hosts with GPC on, 3 loaded more, and 66 the same. Ads rotate between visits, so a single pair of visits is noisy.
