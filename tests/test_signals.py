import pytest

from gpcwatch import domains
from gpcwatch.signals import Signals, gpp_gpc_flag, gpp_opt_outs, label, parse_onetrust, usp_opted_out


@pytest.mark.parametrize("usp,expected", [
    ("1YYN", True), ("1YNN", False), ("1yyn", True), ("1---", None), ("1Y-N", None),
    ("", None), (None, None), ("2YYN", None), ("1YY", None),
])
def test_usp(usp, expected):
    assert usp_opted_out(usp) is expected


ONETRUST_ON = ("isGpcEnabled=1&browserGpcFlag=1&version=202610.1.0&"
               "groups=C0001%3A1%2CC0002%3A0%2CC0004%3A0&landingPath=https%3A%2F%2Fexample.com%2F")


def test_parse_onetrust():
    ot = parse_onetrust(ONETRUST_ON)
    assert ot["isGpcEnabled"] == "1" and ot["browserGpcFlag"] == "1"
    assert ot["groups"] == {"C0001": True, "C0002": False, "C0004": False}


def test_parse_onetrust_empty():
    assert parse_onetrust(None) is None and parse_onetrust("") is None
    assert parse_onetrust("version=1")["groups"] == {}


GPP_ON = {"usnat": {"SaleOptOut": 1, "SharingOptOut": 1, "TargetedAdvertisingOptOut": 1, "Gpc": True}}
GPP_OFF = {"usnat": {"SaleOptOut": 2, "SharingOptOut": 2, "TargetedAdvertisingOptOut": 2, "Gpc": False}}


def test_gpp_helpers():
    assert gpp_opt_outs(GPP_ON) == {"usnat.SaleOptOut": 1, "usnat.SharingOptOut": 1, "usnat.TargetedAdvertisingOptOut": 1}
    assert gpp_gpc_flag(GPP_ON) and not gpp_gpc_flag(GPP_OFF)
    assert gpp_opt_outs({"tcfeuv2": [1, 2]}) == {}  # non-dict sections are ignored


def S(**kw):
    return Signals(**kw)


def test_unreachable():
    assert label(None, S()).label == "unreachable"
    assert label(S(), None).label == "unreachable"


def test_no_signal():
    assert label(S(), S(gpc_reads=3)).label == "no signal"


def test_usp_flip_honors():
    lab = label(S(usp="1YNN"), S(usp="1YYN"))
    assert lab.label == "honors" and "1YNN -> 1YYN" in lab.honor[0]


def test_usp_already_opted_out_in_control_is_not_credit():
    # Some sites opt every California visitor out; that is not a reaction to GPC.
    assert label(S(usp="1YYN"), S(usp="1YYN")).label == "no signal"


def test_usp_not_opted_out_with_gpc_ignores():
    lab = label(S(usp="1YNN"), S(usp="1YNN"))
    assert lab.label == "ignores"


def test_gpp_honors():
    lab = label(S(gpp_sections=GPP_OFF), S(gpp_sections=GPP_ON))
    assert lab.label == "honors" and any("Gpc = true" in h for h in lab.honor)


def test_gpp_ignores():
    lab = label(S(gpp_sections=GPP_OFF), S(gpp_sections=GPP_OFF))
    assert lab.label == "ignores" and "did not opt out" in lab.ignore[0]


def test_onetrust_flag_honors():
    off = parse_onetrust("isGpcEnabled=0&browserGpcFlag=0")
    lab = label(S(onetrust=off), S(onetrust=parse_onetrust(ONETRUST_ON)))
    assert lab.label == "honors"


def test_onetrust_saw_flag_but_did_not_act():
    seen = parse_onetrust("isGpcEnabled=0&browserGpcFlag=1")
    assert label(S(onetrust=seen), S(onetrust=seen)).label == "ignores"


def test_mixed_when_signals_disagree():
    lab = label(S(usp="1YNN", gpp_sections=GPP_OFF), S(usp="1YNN", gpp_sections=GPP_ON))
    assert lab.label == "mixed" and lab.honor and lab.ignore


def test_mechanisms():
    assert S(usp="1YNN", onetrust={"x": 1}).mechanisms() == ["usp", "onetrust"]


@pytest.mark.parametrize("host,reg", [
    ("www.example.com", "example.com"), ("a.b.example.co.uk", "example.co.uk"),
    ("example.com", "example.com"), ("EXAMPLE.com.", "example.com"), ("cdn.example.com:443", "example.com"),
])
def test_registrable(host, reg):
    assert domains.registrable(host) == reg


def test_third_party_and_trackers():
    assert not domains.third_party("static.cnn.com", "www.cnn.com")
    assert domains.third_party("securepubads.g.doubleclick.net", "cnn.com")
    assert domains.is_tracker("securepubads.g.doubleclick.net")
    assert not domains.is_tracker("cdn.cnn.com")


def test_browser_flag_alone_is_not_honoring():
    # Seen on real sites: OneTrust records that the browser sent GPC
    # (browserGpcFlag=1) but does not act on it (isGpcEnabled=0).
    off = parse_onetrust("isGpcEnabled=0&browserGpcFlag=0&groups=C0004%3A1")
    seen = parse_onetrust("isGpcEnabled=0&browserGpcFlag=1&groups=C0004%3A1")
    lab = label(S(onetrust=off), S(onetrust=seen))
    assert lab.label == "ignores" and "isGpcEnabled stayed 0" in lab.ignore[0]
