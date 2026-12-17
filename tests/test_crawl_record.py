import datetime
import json

from gpcwatch.crawl import Visit


def test_visit_record_survives_dates_in_gpp():
    # Some consent managers return Date objects inside GPP sections; Playwright
    # hands them back as datetime. The record must still serialize.
    v = Visit(site="x.test", gpc=True, gpp={"parsedSections": {"usnat": {"Created": datetime.datetime(2026, 1, 1)}}})
    d = json.loads(v.to_json())
    assert d["gpp"]["parsedSections"]["usnat"]["Created"].startswith("2026-01-01")
