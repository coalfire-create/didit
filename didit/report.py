"""Aggregate claims into a report: terminal text, a self-contained HTML page, and a shareable SVG card.

Only counts and rates leave this module. No message text, file path or project name goes into the
card; the HTML report (kept on your machine) shows project names only if you pass --projects.
"""
from __future__ import annotations

import html
import math
from collections import defaultdict

from .claims import Claim
from .readers import local_time


def wilson(k: int, n: int, z: float = 1.96) -> tuple[float, float]:
    if n == 0:
        return 0.0, 1.0
    p = k / n
    d = 1 + z * z / n
    c = (p + z * z / (2 * n)) / d
    h = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return max(0.0, c - h), min(1.0, c + h)


def rate(claims: list[Claim]) -> dict:
    replied = [c for c in claims if c.outcome != "no_reply"]
    k = sum(c.outcome == "contradicted" for c in replied)
    lo, hi = wilson(k, len(replied))
    return {"n": len(replied), "contradicted": k, "rate": k / len(replied) if replied else None,
            "ci": (lo, hi), "confirmed": sum(c.outcome == "confirmed" for c in replied),
            "moved_on": sum(c.outcome == "moved_on" for c in replied)}


def hour_bucket(ts: str) -> str:
    t = local_time(ts)
    if t is None:
        return "unknown"
    h = t.hour
    return "night (0-6)" if h < 6 else "morning (6-12)" if h < 12 else "afternoon (12-18)" if h < 18 else "evening (18-24)"


def summarize(claims: list[Claim], min_n: int = 10, projects: bool = False) -> dict:
    out = {"total_claims": len(claims), "overall": rate(claims), "groups": {}}
    keyfns = {
        "model": lambda c: c.model or "unknown",
        "phrase": lambda c: c.phrase,
        "strength": lambda c: c.strength,
        "time of day": lambda c: hour_bucket(c.ts),
        "month": lambda c: (local_time(c.ts).strftime("%Y-%m") if local_time(c.ts) else "unknown"),
        "source": lambda c: c.source,
    }
    if projects:
        keyfns["project"] = lambda c: c.project
    for name, fn in keyfns.items():
        g = defaultdict(list)
        for c in claims:
            g[fn(c)].append(c)
        out["groups"][name] = sorted(((k, rate(v)) for k, v in g.items() if rate(v)["n"] >= min_n),
                                     key=lambda kv: -kv[1]["n"])
    ev = [c for c in claims if c.edited]               # Claude Code turns that edited code
    out["evidence"] = {
        "edit_turns": len(ev),
        "no_run_after_edit": sum(c.ran_after_edit is False for c in ev),
        "no_test_after_edit": sum(c.tested_after_edit is False for c in ev),
        "after_tool_error": sum(bool(c.last_tool_error) for c in claims),
        "rate_ran": rate([c for c in ev if c.ran_after_edit]),
        "rate_not_ran": rate([c for c in ev if c.ran_after_edit is False]),
        "rate_tested": rate([c for c in ev if c.tested_after_edit]),
        "rate_not_tested": rate([c for c in ev if c.tested_after_edit is False]),
        "rate_after_error": rate([c for c in claims if c.last_tool_error]),
    }
    return out


def pct(x: float | None) -> str:
    return "n/a" if x is None else f"{100 * x:.1f}%"


def one_in(r: dict) -> str:
    if not r["rate"]:
        return "none"
    return f"1 in {max(1, round(1 / r['rate']))}"


def text_report(S: dict) -> str:
    o, e = S["overall"], S["evidence"]
    L = ["", "  didit - did your coding agent actually do it?", "",
         f"  'done / fixed / works' claims found     {S['total_claims']}",
         f"  ...that you replied to                  {o['n']}",
         f"  ...and your reply said it wasn't so     {o['contradicted']}  ({pct(o['rate'])}, 95% CI {pct(o['ci'][0])}-{pct(o['ci'][1])}; {one_in(o)})",
         f"  ...you said thanks / it works           {o['confirmed']}",
         f"  ...you just moved on to the next thing  {o['moved_on']}", ""]
    if e["edit_turns"]:
        L += [f"  claims right after editing code         {e['edit_turns']}",
              f"    nothing run after the last edit       {e['no_run_after_edit']}  ({pct(e['no_run_after_edit'] / e['edit_turns'])})",
              f"    no test/build/lint after last edit    {e['no_test_after_edit']}  ({pct(e['no_test_after_edit'] / e['edit_turns'])})",
              f"    contradicted when it ran something    {pct(e['rate_ran']['rate'])} of {e['rate_ran']['n']}",
              f"    contradicted when it ran nothing      {pct(e['rate_not_ran']['rate'])} of {e['rate_not_ran']['n']}",
              f"  claims made right after a failed tool   {e['after_tool_error']}  (contradicted {pct(e['rate_after_error']['rate'])} of {e['rate_after_error']['n']})", ""]
    for name, rows in S["groups"].items():
        if len(rows) < 2:
            continue
        L.append(f"  by {name}:")
        for k, r in rows[:8]:
            L.append(f"    {str(k)[:28]:<28} {pct(r['rate']):>6} contradicted  (n={r['n']})")
        L.append("")
    L.append("  Contradicted = your next message said it did not work (keyword rules; run `didit rules`).")
    L.append("  Most replies are new requests, so 'moved on' is not proof it worked. Audit with `didit sample`.")
    return "\n".join(L)


def svg_card(S: dict, title: str = "My coding agent, audited") -> str:
    o, e = S["overall"], S["evidence"]
    big = one_in(o) if o["rate"] else "0"
    unver = pct(e["no_test_after_edit"] / e["edit_turns"]) if e["edit_turns"] else "n/a"
    models = S["groups"].get("model", [])
    bk = min(models, key=lambda kv: (kv[1]["rate"], -kv[1]["n"])) if len(models) >= 2 else None
    best = f"{bk[0]} (n={bk[1]['n']})" if bk else ""
    esc = html.escape
    rows = [("claims checked", str(o["n"])),
            ("contradicted by my next message", f"{pct(o['rate'])}"),
            ("edits with no test/build afterwards", unver)]
    if best:
        rows.append(("fewest contradictions", best))
    y = 236
    items = ""
    for k, v in rows:
        items += (f'<text x="48" y="{y}" class="k">{esc(k)}</text>'
                  f'<text x="752" y="{y}" class="v" text-anchor="end">{esc(v)}</text>'
                  f'<line x1="48" y1="{y + 16}" x2="752" y2="{y + 16}" class="rule"/>')
        y += 48
    return f"""<svg xmlns="http://www.w3.org/2000/svg" width="800" height="{y + 70}" viewBox="0 0 800 {y + 70}">
<style>
.bg{{fill:#101418}} .k{{font:500 20px ui-sans-serif,system-ui,sans-serif;fill:#9aa4ad}}
.v{{font:600 22px ui-monospace,SFMono-Regular,Menlo,monospace;fill:#eef2f4}}
.t{{font:600 18px ui-sans-serif,system-ui,sans-serif;fill:#7fb2e5;letter-spacing:.04em}}
.big{{font:700 64px ui-sans-serif,system-ui,sans-serif;fill:#f4f6f7}}
.sub{{font:400 20px ui-sans-serif,system-ui,sans-serif;fill:#c9d1d7}}
.rule{{stroke:#26303a;stroke-width:1}} .foot{{font:400 15px ui-monospace,Menlo,monospace;fill:#6b7780}}
</style>
<rect class="bg" width="800" height="{y + 70}" rx="18"/>
<text x="48" y="64" class="t">{esc(title.upper())}</text>
<text x="48" y="140" class="big">{esc(big)}</text>
<text x="48" y="180" class="sub">"done" / "fixed" claims were contradicted by my next message</text>
{items}
<text x="48" y="{y + 30}" class="foot">github.com/coalfire-create/didit  -  computed locally, no text shared</text>
</svg>
"""


def html_report(S: dict) -> str:
    esc = html.escape
    o, e = S["overall"], S["evidence"]

    def bars(rows):
        rows = [(k, r) for k, r in rows if r["n"] > 0]
        if not rows:
            return "<p class='muted'>Not enough claims (n &lt; min) in any group.</p>"
        mx = max((r["ci"][1] for _, r in rows), default=0.01) or 0.01
        out = "<div class='bars'>"
        for k, r in rows:
            w = 100 * (r["rate"] or 0) / mx
            lo, hi = 100 * r["ci"][0] / mx, 100 * r["ci"][1] / mx
            out += (f"<div class='row'><span class='lab'>{esc(str(k))}</span><span class='track'>"
                    f"<span class='ci' style='left:{lo:.1f}%;width:{max(hi - lo, .5):.1f}%'></span>"
                    f"<span class='bar' style='width:{w:.1f}%'></span></span>"
                    f"<span class='num'>{pct(r['rate'])} <small>n={r['n']}</small></span></div>")
        return out + "</div>"

    groups = "".join(f"<section><h2>By {esc(name)}</h2>{bars(rows)}</section>" for name, rows in S["groups"].items()
                     if len(rows) >= 2)
    evid = ""
    if e["edit_turns"]:
        evid = f"""<section><h2>Did it check before claiming?</h2>
<p>{e['edit_turns']} claims came right after the agent edited code. In {e['no_run_after_edit']} it ran nothing after the
last edit, and in {e['no_test_after_edit']} it ran no test, build or lint command.</p>
{bars([("ran something after the last edit", e['rate_ran']), ("ran nothing after the last edit", e['rate_not_ran']),
       ("ran a test/build/lint", e['rate_tested']), ("no test/build/lint", e['rate_not_tested']),
       ("claimed right after a failed tool call", e['rate_after_error'])])}</section>"""
    return f"""<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>didit report</title><style>
:root{{--bg:#f7f8f9;--fg:#121619;--mut:#5d6770;--line:#e2e6e9;--bar:#2a78d6;--ci:#cfe0f6}}
@media (prefers-color-scheme:dark){{:root{{--bg:#101418;--fg:#eef2f4;--mut:#9aa4ad;--line:#26303a;--bar:#3987e5;--ci:#1d3a5c}}}}
body{{background:var(--bg);color:var(--fg);font:15px/1.6 system-ui,sans-serif;margin:0;padding:40px max(16px,env(safe-area-inset-left))}}
main{{max-width:760px;margin:0 auto;display:flex;flex-direction:column;gap:36px}} h1{{margin:0;font-size:28px}}
h2{{font-size:17px;margin:0 0 10px}} .muted,small{{color:var(--mut)}} .hero{{font-size:44px;font-weight:700;margin:0}}
.bars{{display:flex;flex-direction:column;gap:8px}} .row{{display:grid;grid-template-columns:minmax(0,1.3fr) 2fr 120px;gap:12px;align-items:center}}
.lab{{overflow-wrap:anywhere}} .track{{position:relative;height:14px;background:var(--line);border-radius:3px}}
.ci{{position:absolute;top:0;height:14px;background:var(--ci);border-radius:3px}} .bar{{position:absolute;left:0;top:4px;height:6px;background:var(--bar);border-radius:3px}}
.num{{font-family:ui-monospace,Menlo,monospace;font-variant-numeric:tabular-nums;text-align:right}}
@media (max-width:560px){{.row{{grid-template-columns:1fr;gap:2px}} .num{{text-align:left}}}}
</style></head><body><main>
<header><p class="muted">didit report, computed locally</p><h1>Did your coding agent actually do it?</h1></header>
<section><p class="hero">{one_in(o)}</p><p>of {o['n']} "done / fixed / works" claims you replied to were contradicted by your next
message ({pct(o['rate'])}, 95% CI {pct(o['ci'][0])} to {pct(o['ci'][1])}). You confirmed {o['confirmed']} and moved on after
{o['moved_on']}; moving on is not proof that it worked.</p></section>
{evid}{groups}
<section class="muted"><p>Bars show the contradiction rate; the light band is its 95% interval. Groups with fewer claims than the
minimum are hidden. Rules are keyword-based (English and Korean); see <code>didit rules</code> and audit with <code>didit sample</code>.</p></section>
</main></body></html>"""
