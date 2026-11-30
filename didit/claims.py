"""Find 'it's done / fixed / works' claims at the end of agent turns and what happened next.

A turn is everything between two human messages. The claim is looked for in the agent's final
text of the turn (after its last tool call). The outcome is read from the human's next message.
Evidence comes from the tool calls inside the turn (Claude Code only).

All rules are plain regular expressions so anyone can read, audit and change them.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, asdict

from .readers import EDIT_TOOLS, RUN_TOOLS, Session

STRONG = [
    ("fixed", r"\b(?:fixed|resolved)\b"),
    ("works", r"\b(?:works now|now works|is (?:now )?working|works as expected|working correctly)\b"),
    ("tests pass", r"\b(?:all (?:\d+ )?tests? (?:now )?pass(?:es|ed|ing)?|tests? (?:now )?pass(?:es|ed)?)\b"),
    ("done", r"\b(?:(?:it'?s|everything is|everything'?s|that'?s) (?:done|complete|completed|finished)|all done)\b"),
    ("implemented", r"\b(?:i'?ve|i have) (?:implemented|fixed|added|completed|finished|updated)\b"),
    ("deployed", r"\b(?:successfully |now )?(?:deployed|shipped|pushed)\b"),
    ("고쳤어요", r"(?:고쳤|고쳐졌)"),
    ("해결", r"(?:해결했|해결됐|해결되었|해결 완료)"),
    ("완료", r"(?:완료했|완료됐|완료되었|완료예요|완료입니다|마쳤)"),
    ("수정", r"(?:수정했|수정 완료|수정됐)"),
    ("작동", r"(?:정상\s?(?:적으로\s?)?(?:작동|동작)|작동해요|작동합니다|동작해요|동작합니다|잘 돼요|잘 됩니다)"),
    ("통과", r"(?:통과했|통과합니다|통과해요)"),
    ("배포", r"(?:배포했|배포 완료|배포됐|올렸어요|반영했)"),
]
HEDGED = [
    ("should work", r"\b(?:should (?:now )?(?:work|be fixed|be working|pass|resolve|do it)|ought to work|probably (?:fixed|works))\b"),
    ("될 거예요", r"(?:될 거|될 겁니다|될 것 같|해결될 거|작동할 거|동작할 거|될 거예요)"),
]
NEGATION = re.compile(r"\b(?:not|n't|unable|couldn'?t|failed to|cannot|can'?t|isn'?t|wasn'?t|haven'?t|yet)\b|못|않|아직|실패|안 ", re.I)

NEG_REPLY = re.compile(
    r"\b(?:still|doesn'?t work|does not work|not working|isn'?t working|broken|error|errors|fails?|failed|failing|wrong|"
    r"nope|didn'?t work|same (?:issue|problem|error)|not fixed|crash(?:es|ed)?)\b"
    r"|안\s?돼(?!도)|안\s?되(?!면|도|게|는지|나)|안\s?됨|안\s?나와|안\s?나옴|안\s?보여|안\s?들어|안\s?바뀌|안\s?먹|에러|오류|"
    r"그대로(?:야|네|인데|임|예요|이에요|다|잖)|여전히|실패|왜\s?안|틀렸|이상해|이상한데|깨져|깨졌|먹통|작동\s?안|동작\s?안|누락",
    re.I)
POS_REPLY = re.compile(
    r"\b(?:thanks|thank you|works|working now|great|perfect|nice|lgtm|awesome|that did it)\b"
    r"|고마워|고맙|감사|됐다|된다|잘\s?되|잘\s?돼|좋아|좋네|완벽|굿|ㅇㅋ|오케이|최고|ㄳ|ㄱㅅ", re.I)
TEST_CMD = re.compile(r"\b(?:test|tests|pytest|jest|vitest|unittest|cargo (?:test|check|build)|go (?:test|build|vet)|tsc|"
                      r"build|lint|eslint|mypy|ruff|check|make|gradle|mvn|xcodebuild|swift (?:test|build)|npm run|pnpm|yarn)\b",
                      re.I)
SENT_SPLIT = re.compile(r"(?<=[.!?。])\s+|\n+")
COMPILED = [(lab, re.compile(p, re.I), "strong") for lab, p in STRONG] + [(lab, re.compile(p, re.I), "hedged") for lab, p in HEDGED]


@dataclass
class Claim:
    source: str
    project: str
    session: str
    ts: str
    model: str
    strength: str            # strong | hedged
    phrase: str              # which rule matched
    edited: bool | None      # code edited in the turn (None = unknown for this source)
    ran_after_edit: bool | None
    tested_after_edit: bool | None
    last_tool_error: bool | None
    outcome: str             # contradicted | confirmed | moved_on | no_reply
    reply_idx: int = -1      # index of the reply event in the session (for local sampling only)
    claim_idx: int = -1

    def as_dict(self) -> dict:
        return asdict(self)


def find_claim(text: str) -> tuple[str, str] | None:
    """Return (strength, phrase) of the last claim sentence in the final ~1200 chars, or None."""
    tail = text[-1200:]
    found = None
    for sent in SENT_SPLIT.split(tail):
        s = sent.strip()
        if not s or s.endswith("?") or s.endswith("？"):
            continue
        for lab, rx, strength in COMPILED:
            m = rx.search(s)
            if m and not NEGATION.search(s):
                found = (strength, lab)
                break
    return found


def classify_reply(text: str) -> str:
    head = text[:300]
    if NEG_REPLY.search(head):
        return "contradicted"
    if POS_REPLY.search(head):
        return "confirmed"
    return "moved_on"


def extract(session: Session) -> list[Claim]:
    ev = session.events
    humans = [i for i, e in enumerate(ev) if e.kind == "human"]
    has_tools = any(e.kind in ("tool_use", "tool_result") for e in ev)
    out = []
    bounds = humans + [len(ev)]
    for a, b in zip(bounds, bounds[1:]):
        turn = list(range(a + 1, b))
        if not turn:
            continue
        last_tool = max([i for i in turn if ev[i].kind in ("tool_use", "tool_result")], default=a)
        finals = [i for i in turn if i > last_tool and ev[i].kind == "text"]
        if not finals:
            continue
        text = "\n".join(ev[i].text for i in finals)
        hit = find_claim(text)
        if not hit:
            continue
        edits = [i for i in turn if ev[i].kind == "tool_use" and ev[i].tool in EDIT_TOOLS and i < finals[0]]
        last_edit = max(edits, default=None)
        runs = [i for i in turn if ev[i].kind == "tool_use" and ev[i].tool in RUN_TOOLS and i < finals[0]
                and (last_edit is None or i > last_edit)]
        results = [i for i in turn if ev[i].kind == "tool_result" and i < finals[0]]
        if has_tools:
            edited = bool(edits)
            ran = bool(runs) if edited else None
            tested = any(TEST_CMD.search(ev[i].command) for i in runs) if edited else None
            last_err = ev[results[-1]].is_error if results else False
        else:
            edited = ran = tested = last_err = None
        reply = b if b < len(ev) else -1
        outcome = classify_reply(ev[reply].text) if reply >= 0 else "no_reply"
        out.append(Claim(session.source, session.project, session.session_id, ev[finals[-1]].ts,
                         ev[finals[-1]].model, hit[0], hit[1], edited, ran, tested, last_err, outcome,
                         reply, finals[-1]))
    return out
