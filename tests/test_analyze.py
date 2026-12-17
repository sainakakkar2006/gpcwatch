import json
from pathlib import Path

from gpcwatch import analyze
from gpcwatch.cli import main, read_sites

FIX = Path(__file__).parent / "fixtures" / "run.jsonl"


def test_load_and_label_fixture_run():
    results = {r.site: r for r in analyze.analyze(analyze.load_visits(FIX))}
    assert results["honors.test"].label == "honors"
    assert results["ignores.test"].label == "ignores"
    assert results["quiet.test"].label == "no signal"
    assert results["blocked.test"].label == "blocked"
    assert results["down.test"].label == "unreachable"


def test_supporting_counts():
    r = {r.site: r for r in analyze.analyze(analyze.load_visits(FIX))}["honors.test"]
    assert r.trackers_control == 2 and r.trackers_gpc == 0
    assert r.third_party_hosts_control == 3
    assert r.reads_gpc and r.gpc_json is True
    assert r.mechanisms == ["usp"]


def test_results_sorted_by_rank():
    ranks = [r.rank for r in analyze.analyze(analyze.load_visits(FIX))]
    assert ranks == sorted(ranks)


def test_usprivacy_cookie_used_when_api_missing():
    v = {"ok": True, "status": 200, "usp": None, "usprivacy_cookie": "1YYN"}
    assert analyze.signals_from(v).usp == "1YYN"


def test_error_page_counts_as_blocked():
    assert analyze.blocked({"ok": True, "status": 403})
    assert not analyze.blocked({"ok": True, "status": 200})
    assert analyze.signals_from({"ok": True, "status": 403}) is None


def test_report_files(tmp_path):
    assert main(["report", str(FIX), "--out", str(tmp_path)]) == 0
    md = (tmp_path / "summary.md").read_text()
    assert "Reached on both visits: 3 of 5" in md
    assert "Blocked the automated browser with an error page: 1" in md
    assert "| honors | 1 |" in md and "| ignores | 1 |" in md
    csv = (tmp_path / "sites.csv").read_text().splitlines()
    assert csv[0].startswith("rank,site,label") and len(csv) == 6
    assert len(json.loads((tmp_path / "sites.json").read_text())) == 5


def test_read_sites(tmp_path):
    f = tmp_path / "s.csv"
    f.write_text("# header\n1,Google.com\n2,example.org\n\n")
    assert read_sites(f) == [(1, "google.com"), (2, "example.org")]
    g = tmp_path / "plain.txt"
    g.write_text("a.com\nb.com\n")
    assert read_sites(g) == [(1, "a.com"), (2, "b.com")]
