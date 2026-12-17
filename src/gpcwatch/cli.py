"""gpcwatch: does a website honor Global Privacy Control?

    gpcwatch fetch-list [--top 500]                 download the Tranco list, keep the top N
    gpcwatch visit SITE                             visit one site twice and print the label
    gpcwatch crawl --sites FILE --out RUN.jsonl     visit many sites (resumes if RUN.jsonl exists)
    gpcwatch report RUN.jsonl --out results/        write summary.md, sites.csv, sites.json
"""

from __future__ import annotations

import argparse
import io
import json
import multiprocessing as mp
import sys
import time
import urllib.request
import zipfile
from pathlib import Path

from . import analyze, crawl
from .signals import label

TRANCO_ZIP = "https://tranco-list.eu/top-1m.csv.zip"
TRANCO_ID = "https://tranco-list.eu/top-1m-id"
UA = "gpcwatch/0.1 (privacy measurement)"


def read_sites(path: Path) -> list[tuple[int, str]]:
    out = []
    for line in path.read_text().splitlines():
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        if "," in line:
            rank, site = line.split(",", 1)
            out.append((int(rank), site.strip().lower()))
        else:
            out.append((len(out) + 1, line.lower()))
    return out


def cmd_fetch_list(a) -> int:
    data = Path(a.data)
    data.mkdir(exist_ok=True)
    req = lambda url: urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": UA}), timeout=60)  # noqa: E731
    list_id = req(TRANCO_ID).read().decode().strip()
    raw = req(TRANCO_ZIP).read()
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        rows = z.read(z.namelist()[0]).decode().splitlines()[: a.top]
    out = data / f"tranco-{list_id}-top{a.top}.csv"
    out.write_text(f"# Tranco list {list_id}, top {a.top}, fetched {time.strftime('%Y-%m-%d')}\n" + "\n".join(rows) + "\n")
    print(f"wrote {out} ({len(rows)} sites, list {list_id})")
    return 0


_browser = None


def _worker_init() -> None:
    global _browser
    from playwright.sync_api import sync_playwright

    pw = sync_playwright().start()
    _browser = pw.chromium.launch(headless=True)


def _visit_pair(item: tuple[int, str]) -> list[str]:
    rank, site = item
    lines = []
    for gpc in (False, True):
        try:
            v = crawl.visit(_browser, site, gpc)
            d = json.loads(v.to_json())
        except Exception as e:  # one broken site must not stop the run
            d = {"site": site, "gpc": gpc, "ok": False, "error": f"{type(e).__name__}: {e}"[:200]}
        d["rank"] = rank
        lines.append(json.dumps(d))
    return lines


def cmd_crawl(a) -> int:
    sites = read_sites(Path(a.sites))
    if a.limit:
        sites = sites[: a.limit]
    out = Path(a.out)
    done = set()
    if out.exists():
        for line in out.read_text().splitlines():
            if line.strip():
                done.add(json.loads(line)["site"])
    todo = [s for s in sites if s[1] not in done]
    meta_path = out.with_suffix(".meta.json")
    meta = json.loads(meta_path.read_text()) if meta_path.exists() else {
        "started": time.strftime("%Y-%m-%d %H:%M %Z"), "top": len(sites), "sites_file": str(a.sites),
        "vantage": a.vantage, "tranco_id": Path(a.sites).name.split("-")[1] if Path(a.sites).name.startswith("tranco-") else "?",
    }
    meta_path.write_text(json.dumps(meta, indent=1))
    print(f"{len(sites)} sites, {len(done)} already done, {len(todo)} to visit with {a.workers} workers", flush=True)
    with mp.get_context("spawn").Pool(a.workers, initializer=_worker_init) as pool, open(out, "a") as f:
        for i, lines in enumerate(pool.imap_unordered(_visit_pair, todo), 1):
            for line in lines:
                f.write(line + "\n")
            f.flush()
            if i % 25 == 0 or i == len(todo):
                print(f"  {i}/{len(todo)} visited", flush=True)
    meta["finished"] = time.strftime("%Y-%m-%d %H:%M %Z")
    meta_path.write_text(json.dumps(meta, indent=1))
    return 0


def cmd_visit(a) -> int:
    _worker_init()
    c = crawl.visit(_browser, a.site, False)
    g = crawl.visit(_browser, a.site, True)
    for v in (c, g):
        d = json.loads(v.to_json())
        d["hosts"] = f"{len(d['hosts'])} hosts"
        print(json.dumps(d, indent=1))
    lab = label(analyze.signals_from(json.loads(c.to_json())), analyze.signals_from(json.loads(g.to_json())))
    print(f"\nlabel: {lab.label}")
    for line in lab.honor + lab.ignore:
        print(f"  - {line}")
    return 0


def cmd_report(a) -> int:
    run = Path(a.run)
    meta_path = run.with_suffix(".meta.json")
    meta = json.loads(meta_path.read_text()) if meta_path.exists() else {}
    results = analyze.analyze(analyze.load_visits(run))
    analyze.write_outputs(results, meta, Path(a.out))
    print((Path(a.out) / "summary.md").read_text())
    return 0


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="gpcwatch", description="Does a website honor Global Privacy Control?")
    sub = p.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("fetch-list")
    s.add_argument("--top", type=int, default=500)
    s.add_argument("--data", default="data")
    s = sub.add_parser("visit")
    s.add_argument("site")
    s = sub.add_parser("crawl")
    s.add_argument("--sites", required=True)
    s.add_argument("--out", required=True)
    s.add_argument("--limit", type=int)
    s.add_argument("--workers", type=int, default=3)
    s.add_argument("--vantage", default="a residential connection in California")
    s = sub.add_parser("report")
    s.add_argument("run")
    s.add_argument("--out", default="results")
    a = p.parse_args(argv)
    return {"fetch-list": cmd_fetch_list, "visit": cmd_visit, "crawl": cmd_crawl, "report": cmd_report}[a.cmd](a)


if __name__ == "__main__":
    raise SystemExit(main())
