# GenAI prompt logs

Issue #36 requires the report appendix to record the prompts that were actually used, not a
summary written after the fact. Every member uses their own agent, so every member owns one log
file here.

## Why one file per member

A single shared file causes merge conflicts when several people append at the same time. One file
per member also makes it clear who is responsible for the exact wording of each prompt.

## What to record

Record a prompt when it materially directed project work: code, tests, report text, diagrams,
experiments, review comments, or design decisions. For a multi-turn session, record the user
turns that changed the direction of the work.

Each entry needs:

- date;
- issue or PR;
- tool and model, if known;
- purpose;
- files touched;
- verification command or result;
- the **exact prompt text**;
- what was kept, changed, or rejected.

## Rules

1. Append the entry when you use the agent, not at the end of the project.
2. Copy the prompt verbatim. Do not paraphrase, translate, or "clean it up".
3. If a prompt contains a secret, token, or private URL, redact only that fragment and say what was
   redacted.
4. Do not invent example prompts. An empty log is better than a fictional one.
5. If a prompt produced no useful result, still record it; the appendix is about actual use, not
   only successful use.

## Entry template

```markdown
## YYYY-MM-DD - Issue/PR - short task

- Tool/model:
- Purpose:
- Files touched:
- Verification:
- Exact prompt:

~~~text
<paste the exact prompt here>
~~~

- Outcome:
```

## Files

- `24120010.md` - Tran Van Tan Khoi
- `24120135.md` - Nguyen Duc Duy Tan
- `24120036.md` - Le Van Thanh Dat
- `24120035.md` - Le Thanh Dat
- `24120070.md` - Vuong Huu Khang

The final LaTeX appendix lives in `Report/sections/07-references-genai.tex`. Before submission,
copy the exact prompt blocks from these logs into that appendix; the appendix must not replace them
with a summary.
