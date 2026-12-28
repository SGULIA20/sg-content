# Session writer: Claude writes the scripts on the founder's plan

Founder, 15 Dec 2026: "Set up option 1, you write the scripts." The engine's paid API credit ran out; a Claude session on his plan
costs nothing extra. The engine still researches (Google), voices, paints and uploads; only the writing moves here.

How the engine takes it: `inbox/scripts/<piece id>.json` = `{"script": {...}, "facts": [...]}` (`"topic"` too if the piece has none).
`engine/pipeline.py _session_script` uses it first, runs the same checks as any draft, and tries one file once (a changed file is tried again).

## Each run

1. `cd ~/sg-content && git pull --ff-only` (stop and tell the founder if it fails or there is unsaved work). Read CLAUDE.md and docs/decisions.md.
2. `python scripts/session_writer.py list`: the videos of the next 3 days that still need a script. None: stop, say nothing.
3. For each, `python scripts/session_writer.py prompt <id>`: the exact brief the API would get (house rules, playbook, facts, topic).
   Write the script it asks for, as the JSON object it describes, using only the piece's facts for any number. Keep the founder's
   locked topic. His clip prompts for that video (if any) tell you what pictures he is filming: write lines his clips can cover.
4. Save it as `inbox/scripts/<id>.json` with the piece's facts, then `python scripts/session_writer.py check <id>` until it says PASS.
5. Commit ("scripts: <ids> written in a session") and push: this is a content push under the standing yes (one push an hour at most).
6. If a video is due today or tomorrow, start its build: `gh api -X POST repos/sgulia20/sg-content/actions/workflows/produce.yml/dispatches
   -f ref=main -f "inputs[only]=<channel>:<kind>" -f "inputs[max]=1"` (never while another produce run is in progress).
7. Tell the founder one short line only if something needs him.

Learning with SG Shorts from 1 Jan 2027 (founder, 28 Dec 2026: 'B'): a money or job question in Hinglish (gold, FD, SIP, loan, EMI,
tax, insurance, salary, jobs), researched on credible pages, never an everyday science "why" question. Each must pass the repeat check.

Never change engine code, budgets, ads or account settings in these runs.
