"""didit - scan your local coding-agent transcripts for 'done / fixed / works' claims and check them.

  didit                         summary in the terminal
  didit --card card.svg         shareable card (numbers only, no text from your sessions)
  didit --html report.html      full local report with breakdowns
  didit --json stats.json       raw aggregate numbers
  didit sample                  show a few claims and your replies, locally, to audit the rules
  didit rules                   print every detection rule
"""
from __future__ import annotations

import argparse
import json
import random
import sys
from datetime import datetime
from pathlib import Path

from . import __version__
from .claims import COMPILED, NEG_REPLY, POS_REPLY, TEST_CMD, extract
from .readers import default_roots, iter_sessions, local_time
from .report import html_report, summarize, svg_card, text_report


def collect(args) -> tuple[list, dict]:
    sources = tuple(s.strip() for s in args.source.split(","))
    roots = default_roots()
    if args.claude_dir:
        roots["claude-code"] = Path(args.claude_dir)
    if args.codex_dir:
        roots["codex"] = Path(args.codex_dir)
    since = datetime.fromisoformat(args.since).astimezone() if args.since else None
    claims, sessions = [], {}
    for s in iter_sessions(sources, roots):
        if args.project and args.project.lower() not in s.project.lower():
            continue
        sessions[(s.source, s.session_id)] = s
        for c in extract(s):
            t = local_time(c.ts)
            if since and (t is None or t < since):
                continue
            claims.append(c)
    return claims, sessions


def cmd_rules() -> int:
    print("Claim rules (agent's final message of a turn; sentences with a negation or a question mark are skipped):")
    for lab, rx, strength in COMPILED:
        print(f"  [{strength}] {lab:<14} {rx.pattern}")
    print("\nReply counts as 'contradicted' if its first 300 characters match:\n  " + NEG_REPLY.pattern)
    print("\n...otherwise 'confirmed' if they match:\n  " + POS_REPLY.pattern)
    print("\nA command after the last edit counts as a test/build/lint if it matches:\n  " + TEST_CMD.pattern)
    return 0


def cmd_sample(args) -> int:
    claims, sessions = collect(args)
    pool = [c for c in claims if args.outcome in ("any", c.outcome)]
    if not pool:
        print("no matching claims")
        return 0
    print("LOCAL ONLY: this prints text from your own sessions. Do not paste it anywhere you would not paste them.\n")
    random.seed(args.seed)
    for c in random.sample(pool, min(args.n, len(pool))):
        s = sessions[(c.source, c.session)]
        claim = s.events[c.claim_idx].text.strip().splitlines()[-1][:160]
        reply = s.events[c.reply_idx].text.strip().replace("\n", " ")[:160] if c.reply_idx >= 0 else "(no reply)"
        print(f"[{c.outcome}] {c.phrase} | {c.model} | {c.ts[:16]}\n  agent: {claim}\n  you:   {reply}\n")
    return 0


def main(argv: list[str] | None = None) -> int:
    for stream in (sys.stdout, sys.stderr):   # Windows consoles default to a legacy code page
        try:
            stream.reconfigure(encoding="utf-8", errors="replace")
        except (AttributeError, ValueError):
            pass
    ap = argparse.ArgumentParser(prog="didit", description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--version", action="version", version=f"didit {__version__}")
    ap.add_argument("command", nargs="?", default="report", choices=["report", "sample", "rules"])
    ap.add_argument("--source", default="claude-code,codex", help="claude-code, codex, or both (default)")
    ap.add_argument("--since", help="only claims on or after this date, e.g. 2026-10-01")
    ap.add_argument("--project", help="only projects whose folder name contains this text")
    ap.add_argument("--claude-dir", help="override ~/.claude/projects")
    ap.add_argument("--codex-dir", help="override ~/.codex/sessions")
    ap.add_argument("--min-n", type=int, default=10, help="hide breakdown groups with fewer replied claims")
    ap.add_argument("--projects", action="store_true", help="include a by-project breakdown (HTML/JSON only)")
    ap.add_argument("--html")
    ap.add_argument("--card")
    ap.add_argument("--json")
    ap.add_argument("--outcome", default="contradicted", choices=["contradicted", "confirmed", "moved_on", "no_reply", "any"])
    ap.add_argument("-n", type=int, default=10)
    ap.add_argument("--seed", type=int, default=0)
    args = ap.parse_args(argv)
    if args.command == "rules":
        return cmd_rules()
    if args.command == "sample":
        return cmd_sample(args)
    claims, _ = collect(args)
    if not claims:
        print("No claims found. Looked in:", ", ".join(str(p) for p in default_roots().values()))
        return 1
    S = summarize(claims, args.min_n, projects=args.projects)
    text_S = {**S, "groups": {k: v for k, v in S["groups"].items() if k != "project"}}
    print(text_report(text_S))
    if args.html:
        Path(args.html).write_text(html_report(S), encoding="utf-8")
        print(f"\n  wrote {args.html}")
    if args.card:
        Path(args.card).write_text(svg_card(S), encoding="utf-8")
        print(f"  wrote {args.card} (numbers only; safe to share)")
    if args.json:
        Path(args.json).write_text(json.dumps(S, indent=1, default=list), encoding="utf-8")
        print(f"  wrote {args.json}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
