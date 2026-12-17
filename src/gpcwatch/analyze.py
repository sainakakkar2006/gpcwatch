"""Turn raw visit records into per-site results and a summary report."""

from __future__ import annotations

import json
from collections import Counter
from dataclasses import asdict, dataclass
from pathlib import Path

from . import domains
from .signals import Label, Signals, label, parse_onetrust


def blocked(v: dict | None) -> bool:
    """The site answered with an error page (often a bot check). gpcwatch
    does not try to get past those; it counts the site as blocked."""
    return bool(v and v.get("ok") and (v.get("status") or 0) >= 400)


def signals_from(v: dict | None) -> Signals | None:
    if not v or not v.get("ok") or blocked(v):
        return None
    gpp = v.get("gpp") or {}
    usp = v.get("usp") or v.get("usprivacy_cookie")
    return Signals(
        usp=usp,
        gpp_sections=gpp.get("parsedSections") or {},
        onetrust=parse_onetrust(v.get("onetrust_cookie")),
        gpc_reads=v.get("gpc_reads", 0),
        gpc_json=v.get("gpc_json"),
    )


@dataclass
class SiteResult:
    site: str
    rank: int
    label: str
    honor: list[str]
    ignore: list[str]
    mechanisms: list[str]
    reads_gpc: bool
    gpc_json: bool | None
    trackers_control: int
    trackers_gpc: int
    third_party_hosts_control: int
    third_party_hosts_gpc: int


def _hosts(v: dict | None, site: str) -> tuple[int, int]:
    if not v or not v.get("ok"):
        return 0, 0
    hs = v.get("hosts", [])
    return sum(1 for h in hs if domains.is_tracker(h)), sum(1 for h in hs if domains.third_party(h, site))


def load_visits(path: Path) -> dict[str, dict[str, dict]]:
    """{site: {"control": visit, "gpc": visit, "rank": n}}"""
    by_site: dict[str, dict] = {}
    for line in path.read_text().splitlines():
        if not line.strip():
            continue
        v = json.loads(line)
        entry = by_site.setdefault(v["site"], {"rank": v.get("rank", 0)})
        entry["gpc" if v["gpc"] else "control"] = v
    return by_site


def analyze(by_site: dict[str, dict]) -> list[SiteResult]:
    results = []
    for site, entry in by_site.items():
        c, g = entry.get("control"), entry.get("gpc")
        sc, sg = signals_from(c), signals_from(g)
        lab: Label = label(sc, sg)
        if lab.label == "unreachable" and (blocked(c) or blocked(g)):
            lab = Label("blocked", [], [])
        tc, pc = _hosts(c, site)
        tg, pg = _hosts(g, site)
        mech = sorted(set((sc.mechanisms() if sc else []) + (sg.mechanisms() if sg else [])))
        results.append(SiteResult(
            site=site, rank=entry.get("rank", 0), label=lab.label, honor=lab.honor, ignore=lab.ignore,
            mechanisms=mech, reads_gpc=bool(sg and sg.gpc_reads > 0), gpc_json=sg.gpc_json if sg else None,
            trackers_control=tc, trackers_gpc=tg, third_party_hosts_control=pc, third_party_hosts_gpc=pg,
        ))
    return sorted(results, key=lambda r: r.rank)


def summary_md(results: list[SiteResult], meta: dict) -> str:
    reached = [r for r in results if r.label not in ("unreachable", "blocked")]
    n_blocked = sum(1 for r in results if r.label == "blocked")
    n_unreach = sum(1 for r in results if r.label == "unreachable")
    labels = Counter(r.label for r in reached)
    with_mech = [r for r in reached if r.mechanisms]
    mech = Counter(m for r in reached for m in r.mechanisms)
    reads = sum(r.reads_gpc for r in reached)
    declares = sum(1 for r in reached if r.gpc_json)
    both_tr = [r for r in reached if r.trackers_control or r.trackers_gpc]
    fewer = sum(1 for r in both_tr if r.trackers_gpc < r.trackers_control)
    more = sum(1 for r in both_tr if r.trackers_gpc > r.trackers_control)

    def pct(n, d):
        return f"{n} ({100 * n / d:.0f}%)" if d else "0"

    lines = [
        "# gpcwatch results", "",
        f"Run: {meta.get('started', '?')} to {meta.get('finished', '?')}, from {meta.get('vantage', '?')}. "
        f"Sites: top {meta.get('top', '?')} of the Tranco list `{meta.get('tranco_id', '?')}`. "
        f"Each site was visited twice in a fresh Chromium context, without and with Global Privacy Control.", "",
        f"- Reached on both visits: {len(reached)} of {len(results)}. Blocked the automated browser with an error page: {n_blocked}. "
        f"Did not load (no web page at that name, timeout, TLS error): {n_unreach}",
        f"- Showed an opt-out mechanism in the browser (US Privacy string, GPP or OneTrust): {pct(len(with_mech), len(reached))}",
        f"  - US Privacy string: {mech.get('usp', 0)}, GPP: {mech.get('gpp', 0)}, OneTrust cookie: {mech.get('onetrust', 0)}",
        f"- Page scripts read `navigator.globalPrivacyControl`: {pct(reads, len(reached))}",
        f"- Publish `/.well-known/gpc.json` with `\"gpc\": true`: {pct(declares, len(reached))}",
        "",
        "## Labels (sites reached on both visits)", "",
        "| Label | Sites | Share of sites with a mechanism |", "|---|---|---|",
    ]
    for name in ("honors", "ignores", "mixed", "no signal"):
        n = labels.get(name, 0)
        share = "" if name == "no signal" else pct(n, len(with_mech))
        lines.append(f"| {name} | {n} | {share} |")
    lines += [
        "",
        "\"no signal\" means the site showed no opt-out mechanism in the browser. It may still honor GPC on its servers; "
        "gpcwatch cannot see that and does not guess.", "",
        "## Tracker requests (supporting count, not used for labels)", "",
        f"Of {len(both_tr)} sites that loaded at least one host from the short tracker list, {fewer} loaded fewer tracker "
        f"hosts with GPC on, {more} loaded more, and {len(both_tr) - fewer - more} the same. Ads rotate between visits, "
        "so a single pair of visits is noisy.", "",
    ]
    return "\n".join(lines)


def write_outputs(results: list[SiteResult], meta: dict, out_dir: Path) -> None:
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / "summary.md").write_text(summary_md(results, meta))
    with open(out_dir / "sites.csv", "w") as f:
        f.write("rank,site,label,mechanisms,reads_gpc,gpc_json,trackers_control,trackers_gpc,evidence\n")
        for r in results:
            ev = " | ".join(r.honor + r.ignore).replace('"', "'")
            f.write(f'{r.rank},{r.site},{r.label},{"+".join(r.mechanisms)},{int(r.reads_gpc)},'
                    f'{"" if r.gpc_json is None else int(r.gpc_json)},{r.trackers_control},{r.trackers_gpc},"{ev}"\n')
    (out_dir / "sites.json").write_text(json.dumps([asdict(r) for r in results], indent=1) + "\n")
