import contextlib
import io
import json
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from didit import cli  # noqa: E402
from didit.claims import classify_reply, extract, find_claim  # noqa: E402
from didit.readers import read_claude, read_codex  # noqa: E402


def cc_line(kind, content, ts="2026-11-30T10:00:00Z", model="claude-test", **extra):
    d = {"type": kind, "timestamp": ts, "message": {"content": content}, **extra}
    if kind == "assistant":
        d["message"]["model"] = model
    return json.dumps(d)


def tool_use(name, command=""):
    return {"type": "tool_use", "name": name, "input": {"command": command}}


def tool_result(err=False):
    return {"type": "tool_result", "tool_use_id": "x", "content": "ok", "is_error": err}


class Rules(unittest.TestCase):
    def test_claims(self):
        self.assertEqual(find_claim("I updated the parser.\nFixed: the crash on empty input."), ("strong", "fixed"))
        self.assertEqual(find_claim("테스트 12개가 모두 통과했어요."), ("strong", "통과"))
        self.assertEqual(find_claim("This should now work."), ("hedged", "should work"))
        self.assertIsNone(find_claim("I could not fix the crash yet."))          # negation
        self.assertIsNone(find_claim("아직 해결하지 못했어요."))
        self.assertIsNone(find_claim("Is it fixed?"))                              # question
        self.assertIsNone(find_claim("claude-90 is done with its part."))          # someone else

    def test_replies(self):
        self.assertEqual(classify_reply("still broken, same error"), "contradicted")
        self.assertEqual(classify_reply("여전히 그대로네"), "contradicted")
        self.assertEqual(classify_reply("thanks, works!"), "confirmed")
        self.assertEqual(classify_reply("고마워 이제 배포해줘"), "confirmed")
        self.assertEqual(classify_reply("없이 그대로 진행해줘"), "moved_on")        # 그대로 = 'as is'
        self.assertEqual(classify_reply("안되면 크롤링해서 넣어줘"), "moved_on")   # conditional
        self.assertEqual(classify_reply("now add dark mode"), "moved_on")


class Transcripts(unittest.TestCase):
    def setUp(self):
        self.dir = Path(tempfile.mkdtemp())
        proj = self.dir / "claude" / "-Users-me-app"
        proj.mkdir(parents=True)
        lines = [
            cc_line("user", "fix the login bug"),
            cc_line("assistant", [tool_use("Edit")]),
            cc_line("user", [tool_result()]),
            cc_line("assistant", [{"type": "text", "text": "Fixed the login bug."}]),     # unverified claim
            cc_line("user", "still doesn't work"),
            cc_line("assistant", [tool_use("Edit")]),
            cc_line("user", [tool_result()]),
            cc_line("assistant", [tool_use("Bash", "npm test")]),
            cc_line("user", [tool_result(err=False)]),
            cc_line("assistant", [{"type": "text", "text": "All tests pass now."}]),       # tested claim
            cc_line("user", "thanks!"),
            cc_line("user", "<command-name>/clear</command-name>"),                         # not a human prompt
            cc_line("assistant", [{"type": "text", "text": "sidechain says fixed"}], isSidechain=True),
        ]
        (proj / "s1.jsonl").write_text("\n".join(lines) + "\nnot json\n")
        cx = self.dir / "codex" / "2026" / "11"
        cx.mkdir(parents=True)
        cl = [{"type": "session_meta", "payload": {"cwd": "/x/web"}},
              {"type": "event_msg", "payload": {"type": "user_message", "message": "make the button blue"}},
              {"type": "event_msg", "payload": {"type": "agent_message", "message": "Done. 완료했어요."}},
              {"type": "event_msg", "payload": {"type": "user_message", "message": "안 바뀌었는데?"}}]
        (cx / "rollout-1.jsonl").write_text("\n".join(json.dumps(x) for x in cl))

    def tearDown(self):
        shutil.rmtree(self.dir)

    def test_claude_extraction(self):
        s = read_claude(self.dir / "claude" / "-Users-me-app" / "s1.jsonl")
        claims = extract(s)
        self.assertEqual(len(claims), 2)
        a, b = claims
        self.assertEqual((a.outcome, a.edited, a.ran_after_edit, a.tested_after_edit), ("contradicted", True, False, False))
        self.assertEqual((b.outcome, b.ran_after_edit, b.tested_after_edit), ("confirmed", True, True))

    def test_codex_extraction(self):
        s = read_codex(self.dir / "codex" / "2026" / "11" / "rollout-1.jsonl")
        (c,) = extract(s)
        self.assertEqual((c.phrase, c.outcome, c.edited), ("완료", "contradicted", None))

    def test_cli_card_has_no_text(self):
        out = io.StringIO()
        card = self.dir / "card.svg"
        with contextlib.redirect_stdout(out):
            code = cli.main(["--claude-dir", str(self.dir / "claude"), "--codex-dir", str(self.dir / "codex"),
                             "--card", str(card), "--min-n", "1"])
        self.assertEqual(code, 0)
        svg = card.read_text()
        for private in ("login", "button", "Users-me-app", "doesn't work"):
            self.assertNotIn(private, svg)
        self.assertIn("claims checked", svg)


if __name__ == "__main__":
    unittest.main()
