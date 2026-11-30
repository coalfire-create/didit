# didit

[![tests](https://github.com/coalfire-create/didit/actions/workflows/test.yml/badge.svg)](https://github.com/coalfire-create/didit/actions/workflows/test.yml) ![python](https://img.shields.io/badge/python-3.10%2B-blue) ![deps](https://img.shields.io/badge/dependencies-0-brightgreen) ![local only](https://img.shields.io/badge/data-stays%20local-informational) ![license](https://img.shields.io/badge/license-MIT-lightgrey)

**Your coding agent says "Fixed!" How often was it?**

`didit` reads the transcripts your coding agent already keeps on your machine (Claude Code, Codex),
finds every "done / fixed / works / tests pass" claim, and checks it against what happened next:
did your next message say it still didn't work? Did the agent run anything after its last edit
before claiming success?

One command, no setup, no API key, nothing leaves your computer.

![didit demo](docs/demo.gif)

*The author's own numbers: 202 claims from Claude Code and Codex sessions since July 2026.*

## Install

```bash
uvx --from git+https://github.com/coalfire-create/didit didit --card card.svg
# or: pip install git+https://github.com/coalfire-create/didit && didit
```

As a Claude Code plugin (adds a `/didit` command and a skill, so you can just ask "how reliable have you been?"):

```
/plugin install didit --marketplace coalfire-create/didit
```

<img src="docs/card.png" width="520" alt="didit card: 1 in 40 claims contradicted">

## What you get

```
  'done / fixed / works' claims found     225
  ...that you replied to                  202
  ...and your reply said it wasn't so     5  (2.5%, 95% CI 1.1%-5.7%; 1 in 40)
  ...you said thanks / it works           1
  ...you just moved on to the next thing  196

  claims right after editing code         80
    nothing run after the last edit       2  (2.5%)
    no test/build/lint after last edit    28  (35.0%)

  by model:
    claude-opus-5-5                1.5% contradicted  (n=132)
    claude-sonnet-5-5              0.0% contradicted  (n=25)
    codex                         12.5% contradicted  (n=24)
```

- `didit --card card.svg` makes a shareable card. It contains counts and rates only: no message text,
  no file names, no project names (a test checks this).
- `didit --html report.html` writes a full local report with breakdowns by model, claim phrase, time of
  day, month and source, each with a 95% interval.
- `didit sample` prints a few claims next to your replies so you can check the rules on your own data
  (local only).
- `didit rules` prints every rule. They are plain regular expressions in English and Korean.

## How it decides

1. **A turn** is everything between two of your messages. The claim is looked for in the agent's final
   text of the turn, after its last tool call. Sentences with a negation ("couldn't fix", "아직 못")
   or a question mark are skipped.
2. **Contradicted** means your next message, in its first 300 characters, says it did not work
   ("still broken", "same error", "안 돼", "여전히 그대로" ...). **Confirmed** means thanks or "works".
   Everything else is **moved on**. Moving on is not proof that it worked; most people just ask for the
   next thing.
3. **Evidence** (Claude Code only): did the agent edit code in that turn, and did it run anything (or
   something test-, build- or lint-like) after its last edit before claiming success? Was the last tool
   call before the claim a failure?

## How accurate is it?

Keyword rules make mistakes, so the author checked them by hand on their own sessions, and the numbers
above are after one round of fixes:

| check | sample | result |
|---|---|---|
| detected claims that are real completion claims | 25 random | about 20 of 25 (misses: other agents finishing, research hypotheses "passing") |
| replies flagged as contradicting | all 5 | 4 clear, 1 borderline |
| replies not flagged | 30 random | at most 1 possible miss |

The first version flagged 10.5% of replies as contradictions; most were false alarms ("그대로 진행해줘" means
"go ahead as is"). Run `didit sample` on your own data before you trust the headline number, and open an
issue with any rule that misfires.

## What it cannot tell you

- Whether the code is correct. It measures whether you said it wasn't, right after.
- Silent failures you found days later, or in another session.
- Anything about agents other than Claude Code and Codex (yet). Codex transcripts give claims and replies
  only, no tool evidence.

## Privacy

Everything runs locally on files that are already on your disk (`~/.claude/projects`,
`~/.codex/sessions`). The card and the JSON contain aggregates only. `didit sample` prints your own text
to your own terminal and says so.

## Ideas welcome

- More languages for the claim and reply rules
- Readers for Cursor, Gemini CLI, Aider, OpenCode
- An optional local LLM judge for the "moved on" replies

## Related

[honest-autoresearch](https://github.com/coalfire-create/honest-autoresearch): the same question for
research agents. When an agent reports that an experiment improved something, was it seed noise?

[isitnoise](https://github.com/coalfire-create/isitnoise): the same question for model launches. Is that benchmark lead real, or one question of luck?

## 한국어 요약

AI 코딩 도구가 "고쳤어요", "완료했어요"라고 한 말이 실제로 맞았는지, 내 컴퓨터에 이미 쌓인 대화
기록으로 채점해요. 바로 다음 메시지에서 "안 돼", "여전히 그대로"라고 했는지, 코드를 고친 뒤 테스트를
돌려 보고 완료라고 했는지를 세요. 공유 카드에는 숫자만 들어가고 대화 내용은 들어가지 않아요.

## License

MIT. Author: Jeonghan Lee ([ORCID 0009-0002-3455-4776](https://orcid.org/0009-0002-3455-4776)).
