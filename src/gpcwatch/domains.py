"""Small helpers for telling first-party from third-party hosts.

There is no public suffix list here on purpose (no extra download). The
registrable domain is the last two labels, or the last three when the last
two are a known two-part suffix such as co.uk. That is wrong for rare cases,
and the README says so. The tracker list is a short, hand-picked set of large
ad and analytics hosts, used only as a supporting count, never for a label.
"""

from __future__ import annotations

TWO_PART_SUFFIXES = {
    "co.uk", "org.uk", "ac.uk", "gov.uk", "com.au", "net.au", "org.au", "co.jp", "ne.jp", "or.jp",
    "co.in", "co.kr", "com.br", "com.cn", "com.mx", "com.tr", "co.nz", "co.za", "com.sg", "com.hk",
    "com.tw", "com.ar", "co.id", "com.my", "com.ph", "com.vn", "co.il",
}

TRACKERS = {
    "doubleclick.net", "googlesyndication.com", "googleadservices.com", "google-analytics.com",
    "googletagmanager.com", "googletagservices.com", "adnxs.com", "facebook.net", "facebook.com",
    "criteo.com", "criteo.net", "taboola.com", "outbrain.com", "amazon-adsystem.com", "adsrvr.org",
    "rubiconproject.com", "pubmatic.com", "openx.net", "casalemedia.com", "scorecardresearch.com",
    "quantserve.com", "bing.com", "tiktok.com", "snapchat.com", "pinterest.com", "linkedin.com",
    "hotjar.com", "segment.io", "segment.com", "mixpanel.com", "demdex.net", "omtrdc.net",
    "everesttech.net", "bluekai.com", "krxd.net", "rlcdn.com", "id5-sync.com", "3lift.com",
    "sharethrough.com", "media.net", "yieldmo.com", "teads.tv", "smartadserver.com", "moatads.com",
    "doubleverify.com", "adsafeprotected.com", "chartbeat.com", "newrelic.com", "nr-data.net",
    "clarity.ms", "yahoo.com", "advertising.com", "liadm.com", "tapad.com", "agkn.com",
}


def registrable(host: str) -> str:
    host = host.lower().strip(".").split(":")[0]
    parts = host.split(".")
    if len(parts) <= 2:
        return host
    if ".".join(parts[-2:]) in TWO_PART_SUFFIXES:
        return ".".join(parts[-3:])
    return ".".join(parts[-2:])


def third_party(host: str, site: str) -> bool:
    return registrable(host) != registrable(site)


def is_tracker(host: str) -> bool:
    return registrable(host) in TRACKERS
