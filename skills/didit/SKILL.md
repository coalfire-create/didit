---
name: didit
description: Audit how often this coding agent's "done / fixed / works" claims held up, from the local transcripts on this machine. Use when the user asks "how reliable are you", "how often are you wrong", "audit my agent", "didit", or wants a shareable card of their agent's track record.
---

# didit

Run `didit` (install: `pip install git+https://github.com/coalfire-create/didit`, or `uvx --from git+https://github.com/coalfire-create/didit didit`).

1. Run `didit` and show the user the terminal summary as printed. Do not round or soften it.
2. If they want something to share, run `didit --card card.svg` and say the card holds numbers only.
3. For a deeper look, `didit --html report.html` and open it.
4. Before anyone relies on the headline rate, run `didit sample -n 10` (local only; it prints their own
   text) and say how many of the flagged contradictions look right to you.
5. Be candid about yourself: if the report shows claims made without running anything after the last
   edit, say that, and run checks before claiming success for the rest of the session.
