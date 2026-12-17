"""Read the opt-out signals a site exposes in the browser, and label a site
from two visits: one without Global Privacy Control and one with it.

Three places a site can show what it did with GPC:

1. The US Privacy string (IAB CCPA framework), from __uspapi or the
   "usprivacy" cookie. Four characters: version, notice given, opted out of
   sale, LSPA covered. "1YYN" means opted out; "1YNN" means not opted out.
2. The GPP string's parsed sections (IAB Global Privacy Platform), from
   __gpp('ping'). US sections carry SaleOptOut, SharingOptOut and
   TargetedAdvertisingOptOut (1 = opted out, 2 = did not opt out) and a Gpc
   flag.
3. OneTrust's OptanonConsent cookie, which records isGpcEnabled and
   browserGpcFlag and the consent groups.

A site with none of these can still honor GPC on its servers. gpcwatch
cannot see that, and labels it "no signal" instead of guessing.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from urllib.parse import parse_qs, unquote

OPT_OUT_FIELDS = ("SaleOptOut", "SharingOptOut", "TargetedAdvertisingOptOut")


@dataclass
class Signals:
    usp: str | None = None
    gpp_sections: dict = field(default_factory=dict)  # section name -> dict of fields
    onetrust: dict | None = None  # parsed OptanonConsent fields
    gpc_reads: int = 0
    gpc_json: bool | None = None  # /.well-known/gpc.json says {"gpc": true}

    def mechanisms(self) -> list[str]:
        found = []
        if self.usp:
            found.append("usp")
        if self.gpp_sections:
            found.append("gpp")
        if self.onetrust:
            found.append("onetrust")
        return found


def usp_opted_out(usp: str | None) -> bool | None:
    """True / False from the third character, None when unknown or '-'."""
    if not usp or len(usp) != 4 or usp[0] != "1":
        return None
    return {"Y": True, "N": False}.get(usp[2].upper())


def parse_onetrust(cookie_value: str | None) -> dict | None:
    if not cookie_value:
        return None
    raw = parse_qs(unquote(cookie_value), keep_blank_values=True)
    fields = {k: v[0] for k, v in raw.items()}
    groups = {}
    for part in fields.get("groups", "").split(","):
        if ":" in part:
            gid, state = part.split(":", 1)
            groups[gid.strip()] = state.strip() == "1"
    return {
        "isGpcEnabled": fields.get("isGpcEnabled"),
        "browserGpcFlag": fields.get("browserGpcFlag"),
        "groups": groups,
    }


def gpp_opt_outs(sections: dict) -> dict[str, int]:
    """Collect every opt-out field across US sections: {"usnat.SaleOptOut": 1, ...}."""
    out = {}
    for name, data in (sections or {}).items():
        if not isinstance(data, dict):
            continue
        for f in OPT_OUT_FIELDS:
            v = data.get(f)
            if isinstance(v, int):
                out[f"{name}.{f}"] = v
    return out


def gpp_gpc_flag(sections: dict) -> bool:
    return any(isinstance(d, dict) and d.get("Gpc") in (True, 1) for d in (sections or {}).values())


@dataclass
class Label:
    label: str  # honors, ignores, mixed, no signal, unreachable
    honor: list[str]
    ignore: list[str]


def label(control: Signals | None, gpc: Signals | None) -> Label:
    if control is None or gpc is None:
        return Label("unreachable", [], [])
    honor: list[str] = []
    ignore: list[str] = []

    g, c = usp_opted_out(gpc.usp), usp_opted_out(control.usp)
    if g is True and c is not True:
        honor.append(f"US Privacy string changed to opted out ({control.usp} -> {gpc.usp})")
    elif g is False:
        ignore.append(f"US Privacy string says not opted out with GPC on ({gpc.usp})")

    go, co = gpp_opt_outs(gpc.gpp_sections), gpp_opt_outs(control.gpp_sections)
    turned = [k for k, v in go.items() if v == 1 and co.get(k) != 1]
    if turned:
        honor.append("GPP opt-out set: " + ", ".join(sorted(turned)))
    if gpp_gpc_flag(gpc.gpp_sections):
        honor.append("GPP section records Gpc = true")
    still = [k for k, v in go.items() if v == 2]
    if still and not turned:
        ignore.append("GPP says did not opt out with GPC on: " + ", ".join(sorted(still)))

    if gpc.onetrust:
        # browserGpcFlag only records that the browser sent GPC. isGpcEnabled
        # is OneTrust acting on it, which is what counts.
        acted_g = gpc.onetrust.get("isGpcEnabled") == "1"
        acted_c = bool(control.onetrust) and control.onetrust.get("isGpcEnabled") == "1"
        saw_g = gpc.onetrust.get("browserGpcFlag") == "1"
        if acted_g and not acted_c:
            honor.append("OneTrust cookie: isGpcEnabled=1 with GPC on")
        elif saw_g and not acted_g:
            ignore.append("OneTrust saw the browser GPC flag (browserGpcFlag=1) but isGpcEnabled stayed 0")

    if honor and ignore:
        name = "mixed"
    elif honor:
        name = "honors"
    elif ignore:
        name = "ignores"
    else:
        name = "no signal"
    return Label(name, honor, ignore)
