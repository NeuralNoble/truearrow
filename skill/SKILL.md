---
name: truearrow
description: Draw how a codebase works (a pipeline, an agent loop, a request path) as a set of small, checked pictures. Use when someone asks for a diagram, map or walkthrough of a repo.
---

# Drawing a codebase with truearrow

You choose what to show and how to word it. The harness decides whether it is true and where it goes on the page. You never write coordinates. It rejects anything the code does not support or that would look messy, and says why.

Run it as `truearrow -w WORK <command>` (or `python -m truearrow ...`), in the Python environment it was installed in.

## Steps

1. `index REPO --include src/` once. Tests are left out for you. In a large repo, name the folders the question is about; what they import is still read, so types stay known.
2. Find the flow. `find WORD` searches names, `show NAME` lists what a function uses and what uses it (`-s` adds its source), `trace A B` prints the shortest real chain of calls (which may be a side route, so read it). Read the source of every function you draw.
3. `plan plan.json`. Choose 4 to 8 boards in the order a newcomer should read them. Each answers one question ("How is the context built?").
   `{"title", "says", "entries": ["file.py:Class.method"], "plan": [{"id", "title"}], "repo_url": "https://github.com/x/y"}`
   Entries are where the outside world comes in. An entry the graph cannot reach from another (a queue reader, a scheduled job, an event handler) needs its own line.
4. Draw one board at a time with `put board.json`. Start with the main path, then add branches. If it is rejected, fix that board and try again. Nothing changes until it passes.
5. After each board run `gaps`. For every item: draw it, add it to a block's `covers`, or `skip CODE "reason"`. Big items first. `covers` and `skip` also take a whole file or folder; use that only when the reason is true of all of it. Open the code before you skip it, and never skip by file name: the harness can't tell a true reason from a false one, and a wrong skip hides a step. Readers see every skip.
6. `render`, then look at every PNG. Change a board only for a fault you can name (a wrong word, a missing step, a confusing order). Boards you finished early may have gained signposts since, so look at all of them. Do not restyle a board that already reads well: `put` reverts edits that make it worse. Rewording always passes. If a change fixes a mistake but is reverted, use `--force "reason"`.
7. `finish` runs the last gate: every board drawn, no loose arrows, at most 5% of the flow missing. After the code changes, `index` again and run `recheck`: it lists every arrow that is no longer true.

## A board

    {"id": "loop", "title": "The agent loop", "says": "One sentence, up to 120 characters",
     "blocks": [{"id": "ask", "title": "Ask the model", "text": "Streams the reply, retries on failure",
                 "kind": "step", "code": ["agent/runner.py:Runner._request_model"], "covers": ["agent/runner.py:Runner._invoke_model"]}],
     "arrows": [{"from": "ask", "to": "tools", "kind": "next", "at": "agent/runner.py:636", "to_at": "agent/runner.py:667", "main": true}]}

List blocks in reading order, the starting point first; the layout uses that order. At most 12 blocks (6 to 9 reads best) and about two side by side. Titles up to 34 characters, block text up to 110, arrow labels up to 30. Write for someone who has never opened the repo: say what a step does, not what the function is called.

Block kinds: `step`; `decision` (needs `"lines": [first, last]` around the branch); `store` (queue, file, database); `external` (a person or outside service, no `code`); `group` (a whole file, folder or family of similar things). `lines` also narrows any block to part of a function. `covers` lists helpers folded into the block.

To point at a block on another board use `"to": "context.build"`. It may be drawn later; it shows as a small signpost on both boards. Write such an arrow on one of the two boards, not both.

## Arrow kinds

| kind | means | you give | how it is checked |
|---|---|---|---|
| `call` | A uses B | optional `at`, `hops`, `through` | a chain of real calls or callbacks from A to B, 4 steps by default, 6 at most |
| `return` | what B gets back from A, which it called | same | the same chain, the other way |
| `next` | B happens after A | `at`, `to_at` | both lines are in one function, each really runs that block, in that order, or a loop holds both |
| `shares` | A writes something B later reads | `via`, `at`, `to_at` | both lines name it |
| `outside` | data enters or leaves the program | `at` | the line is inside the code end |
| `inferred` | the code alone cannot show it | `at`, `why` | drawn dotted, with your reason. Refused if the graph can prove it |

Add `"when": "tool calls"` with `"when_at": "file.py:667"` for a condition; it must cite the line where the `if`, `while` or `except` starts. Use `"label"` for a plain note and `"main": true` on the one path a normal request takes.

In a `call` of several steps, `at` is the first line, the one inside A. When A and B lie far apart, list the functions in between, `"through": ["file.ts:step"]`, and each stretch is proven on its own. Read the chain that `put` prints: the shortest one is sometimes a side route. Code in `covers` is used to prove an arrow only when the block's own `code` cannot, and `put` says so.

Prefer `next` for the order of steps. A `call` arrow says "uses", not "then".

In `show`, `[one-of]` marks a call through an interface or option that several functions fill in. It proves no arrow by itself: find where this flow sets it, draw from there, or use `inferred`.

If the harness refuses an arrow you believe in, read the cited lines again before reaching for `inferred`. It is usually the arrow that is wrong.

If `finish` says that much was skipped, have someone who didn't draw it read through the skips and look for steps that no block mentions.

The harness cannot check your wording. After `finish`, read each block's text against its source once more.
