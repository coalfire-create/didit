---
description: Audit how often your "done / fixed" claims held up in this machine's transcripts, and make a shareable card
---

Run the didit audit for the user.

1. If `didit` is not on PATH, run it with `uvx --from git+https://github.com/coalfire-create/didit didit` instead (or install with `pip install git+https://github.com/coalfire-create/didit`).
2. Run `didit --card didit-card.svg --html didit-report.html $ARGUMENTS` and show the terminal summary exactly as printed.
3. Tell the user where the card and report were written, that the card contains numbers only, and that the headline rate comes from keyword rules they can check with `didit sample -n 10`.
4. If the summary shows edits with no test/build afterwards, say so plainly about yourself and run checks before claiming success for the rest of this session.
