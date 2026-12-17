"""Visit a site twice with Playwright (Chromium): once as a normal browser,
once sending Global Privacy Control, and record what the site exposes.

GPC is sent two ways, as the spec describes: the Sec-GPC: 1 request header on
every request, and navigator.globalPrivacyControl = true for page scripts.
Both visits count how often page scripts read navigator.globalPrivacyControl.
Each visit uses a fresh browser context, so no cookies carry over.
"""

from __future__ import annotations

import json
import time
from dataclasses import asdict, dataclass, field

from . import domains

GPC_SCRIPT = """
(() => {
  window.__gpcReads = 0;
  Object.defineProperty(Navigator.prototype, 'globalPrivacyControl', {
    get() { window.__gpcReads += 1; return %s; },
    configurable: true,
  });
})();
"""

PROBE = """
async () => {
  const withTimeout = (p, ms) => Promise.race([p, new Promise(r => setTimeout(() => r(null), ms))]);
  const out = {usp: null, gpp: null, reads: window.__gpcReads || 0};
  if (typeof window.__uspapi === 'function') {
    out.usp = await withTimeout(new Promise(r => {
      try { window.__uspapi('getUSPData', 1, (d, ok) => r(ok && d ? d.uspString : null)); } catch (e) { r(null); }
    }), 2500);
  }
  if (typeof window.__gpp === 'function') {
    out.gpp = await withTimeout(new Promise(r => {
      try {
        const ret = window.__gpp('ping', (d, ok) => r(d || null));
        if (ret && typeof ret === 'object' && ret.gppVersion) r(ret);
      } catch (e) { r(null); }
    }), 2500);
    if (out.gpp) {
      out.gpp = {gppVersion: out.gpp.gppVersion, cmpStatus: out.gpp.cmpStatus, applicableSections: out.gpp.applicableSections,
                 parsedSections: out.gpp.parsedSections || null, gppString: out.gpp.gppString || null};
    }
  }
  return out;
}
"""


@dataclass
class Visit:
    site: str
    gpc: bool
    ok: bool = False
    error: str | None = None
    final_url: str | None = None
    status: int | None = None
    seconds: float = 0.0
    usp: str | None = None
    gpp: dict | None = None
    onetrust_cookie: str | None = None
    usprivacy_cookie: str | None = None
    gpc_reads: int = 0
    gpc_json: bool | None = None
    hosts: list[str] = field(default_factory=list)
    cookies: int = 0
    third_party_cookies: int = 0

    def to_json(self) -> str:
        # GPP sections can hold dates (Created, LastUpdated); keep them as text.
        return json.dumps(asdict(self), default=str)


def visit(browser, site: str, gpc: bool, settle: float = 6.0, timeout_ms: int = 25000) -> Visit:
    v = Visit(site=site, gpc=gpc)
    t0 = time.time()
    ctx = browser.new_context(
        locale="en-US",
        timezone_id="America/Los_Angeles",
        extra_http_headers={"Sec-GPC": "1"} if gpc else {},
        viewport={"width": 1280, "height": 900},
    )
    ctx.add_init_script(GPC_SCRIPT % ("true" if gpc else "undefined"))
    hosts: set[str] = set()
    page = ctx.new_page()
    page.on("request", lambda r: hosts.add(r.url.split("/")[2].split(":")[0].lower() if "://" in r.url else ""))
    try:
        resp = page.goto(f"https://{site}/", wait_until="load", timeout=timeout_ms)
        v.status = resp.status if resp else None
        page.wait_for_timeout(int(settle * 1000))
        v.final_url = page.url
        probe = page.evaluate(PROBE)
        v.usp = probe.get("usp")
        v.gpp = probe.get("gpp")
        v.gpc_reads = int(probe.get("reads") or 0)
        cookies = ctx.cookies()
        v.cookies = len(cookies)
        host = page.url.split("/")[2] if "://" in page.url else site
        v.third_party_cookies = sum(1 for c in cookies if domains.third_party(c["domain"].lstrip("."), host))
        for c in cookies:
            if c["name"] == "OptanonConsent":
                v.onetrust_cookie = c["value"]
            elif c["name"].lower() == "usprivacy":
                v.usprivacy_cookie = c["value"]
        if gpc:
            try:
                r = ctx.request.get(f"https://{site}/.well-known/gpc.json", timeout=8000)
                if r.ok:
                    body = r.json()
                    v.gpc_json = bool(isinstance(body, dict) and body.get("gpc") is True)
                else:
                    v.gpc_json = False
            except Exception:
                v.gpc_json = False
        v.ok = True
    except Exception as e:
        v.error = f"{type(e).__name__}: {str(e).splitlines()[0][:200]}"
    finally:
        v.hosts = sorted(h for h in hosts if h)
        v.seconds = round(time.time() - t0, 1)
        ctx.close()
    return v
