---
name: truearrow
description: Draw how a codebase works (a pipeline, an agent loop, a request path) as a set of small, checked pictures. Use when someone asks for a diagram, map or walkthrough of a repo.
---

# Drawing a codebase with truearrow

You choose what to show and how to word it. The harness decides whether the arrows are true and where everything goes on the page. You never write coordinates. It rejects anything the code does not support or that would look messy, and says why. The words are yours, and they matter as much as the arrows: read "Words" below before you write the first block.

Run it as `truearrow <command>` (or `python -m truearrow ...`), in the Python environment it was installed in. It keeps its work and the pictures in `truearrow-work/` in the current folder; `truearrow -w OTHER <command>` uses another one. If the repo is under git and that folder would get in the way, ask before you touch its `.gitignore`.

## Steps

1. `index REPO --include src/` once. Tests are left out for you. In a large repo, name the folders the question is about; what they import is still read, so types stay known.
2. Find the flow. `find WORD` searches names, `show NAME` lists what a function uses and what uses it (`-s` adds its source), `trace A B` prints the shortest real chain of calls (which may be a side route, so read it). Read the source of every function you draw. A function inside another is written `outer.inner`. `show` also lists the calls it can't follow, where a function is looked up in a table or handed in: read those lines, they are often the heart of the flow. `services` lists the outside services that the code sets up (S3, DynamoDB, SQS, Redis and so on). The ones this flow uses belong in the pictures.
3. `plan plan.json`. Choose 4 to 8 boards, or up to 15 when every branch has to be shown, in the order a newcomer should read them. Each answers one question ("How is the context built?").
   `{"title", "about", "says", "entries": ["file.py:Class.method"], "plan": [{"id", "title"}], "path": {"from": "entry.you", "to": "reply.you"}, "repo_url": "https://github.com/x/y"}`
   `about` is one sentence, up to 110 characters, on what the program is and who uses it. It stands above every picture, because a picture gets passed on without the others. Take it from the README, not from memory.
   The first board sums up the whole trip; it needs no links to the others. (The map `0-overview` is a separate file that the harness makes. It doesn't count as one of your boards and leaves the first one out.) `path` names the first input and the final output on the other boards; the `main` arrows between them must form one unbroken line, and the harness numbers its steps. The main path is one request from its start to its end. If the question begins with the start of a program ("from the command to the answer"), the steps of starting up come first. A library or a server answers many: take the most usual one, end the path where its caller gets the result, and give each other request a board that starts with its own caller ("Your code calls search()"), without `main`. Never join two separate requests to keep the line going.
   Entries are where the outside world comes in. An entry the graph cannot reach from another (a queue reader, a scheduled job, an event handler) needs its own line. A whole file counts as one entry, and `@name` stands for every function with that decorator: `"entries": ["server.py:Handler.do_POST", "@tool", "@on_event"]`. `find @tool` lists them.
4. Collect the repo's own words while you read: names it gives to its parts and ideas, such as "session" or "workspace". Read the code that defines each one, then explain it once: `terms terms.json` with `{"workspace": "the folder of files that one agent works in"}`. Each picture that uses the word shows the explanation at the top. See "Words".
5. Draw one board at a time with `put board.json`. Start with the main path, then add branches. If it is rejected, fix that board and try again. Nothing changes until it passes. A list of boards goes in all at once, which is how a block moves from one to another.
6. After each board run `gaps`. It looks one call beyond the code you have drawn, so the list can grow with each board. For every item: draw it, add it to a block's `covers`, or `skip CODE "reason"`. Big items first. `covers` and `skip` also take a whole file or folder; use that only when the reason is true of all of it. Open the code before you skip it, and never skip by file name: the harness can't tell a true reason from a false one, and a wrong skip hides a step. Readers see every skip.
7. Show every branch that changes the path. `gaps --board ID` lists the ones still open. See "Branches" below.
   When a decision is labelled "yes" and "no", `put` prints which answer runs when the test in the code is true. Compare the two with your question, because it can't tell a swapped pair.
8. `render`, then look at every PNG. Every file has the repo's name in front, like `my-repo-1-trip.png` and `my-repo-diagram.html`. `my-repo-0-overview.png` is made for you, one block per board, from the arrows between them. If a board stands there with no arrow leading to it, add that arrow. Change a board only for a fault you can name (a wrong or unclear word, a missing step, a confusing order). Boards you finished early may have gained signposts since, so look at all of them. Do not restyle a board that already reads well: `put` reverts edits that make it worse. Rewording always passes. If a change fixes a mistake but is reverted, use `--force "reason"`.
9. Have the pictures read by others, because you can no longer see what is wrong or unclear in them. `words` lists what the harness finds by itself; fix that first. Then `review` writes four briefs. Give each to a fresh helper (a subagent) of its own that knows nothing of your work, and tell it only "follow this file": a **reader** who sees the pictures and not the code, a **checker** who compares every text and every note with the code, and two **critics** who look for what is wrong, one at the arrows and their order, one at what is missing. `review reader.json checker.json arrows.json missing.json` takes their answers and lists what to reword, block by block: everything the checker calls loose or false, and what the reader gave 3 or less. Remarks at 4 are listed as minor: they need no answer, so change one only if the new words are plainly better. `review --list` prints the list again. For each one open the code again. If the reader took a block to mean something else than the code does, the words are at fault, even if they look right to you. If the two disagree, the code decides. An exact sentence can still be short: say what usually happens ("usually", "by default") and move the exception to a sentence of `tell`. A box that takes in one more exception each round becomes true and unreadable. A suggestion of the reader is a guess about the code, so check it like your own. Reword with `put` and run `review` again: it renders the pictures and asks only about what changed. A finding leaves the list when the words change, whether or not the new ones are better, so the next answers matter. The findings of the critics come with a number and a cited line. Read that line first: about one finding in ten is wrong or a matter of taste. Then change the board, or leave it, and say which: `review --settle 3,7 "drew the read that comes before the write"`. The next critics see what was settled and why. If a block was wrong, look at the sentences under it too: they often repeat the mistake. The `boards` in `truearrow-work/spec.json` are what stands now, and `put` takes them as they are; start from there, because an old board file of yours also puts back its old `forks` sentences. Two rounds are usually enough. The critics know no measure: a picture that answers every one of their findings is crowded. Draw or say what a developer would act on, put a detail in a sentence of `tell`, and settle the rest with "left out: ..." and the reason. To keep a wording that you can defend: `words --keep BOARD.BLOCK "reason"`.
10. `finish` runs the last gate: every board drawn, no loose arrows, an unbroken main path, every path branch shown, at most 5% of the flow missing, no fault left in the wording, every block read by both helpers at least once (blocks reworded since then are only mentioned), and no "high" or "medium" finding of a critic left open. If you can't start helpers, use `--unread` and tell the user that nobody else has checked the words. Both `render` and `finish` take two flags. `--landscape` also writes every picture from left to right, in `out/landscape/`. `--canvas` also writes `out/my-repo-board.html`, one board with all pictures joined, to drag and zoom; with both flags its pictures run left to right. Use them when the user asks for wide pictures, a zoomable or scrollable board, or a map of everything. After the code changes, `index` again and run `recheck`: it lists every arrow that is no longer true and every sentence whose line now reads differently.

## A board

    {"id": "loop", "title": "The agent loop", "says": "One sentence, up to 120 characters",
     "blocks": [{"id": "ask", "title": "Send the messages to the model", "text": "Streams the response. A failed request is retried up to 3 times",
                 "kind": "step", "code": ["agent/runner.py:Runner._request_model"], "covers": ["agent/runner.py:Runner._invoke_model"]}],
     "arrows": [{"from": "ask", "to": "tools", "kind": "next", "at": "agent/runner.py:636", "to_at": "agent/runner.py:667", "main": true}]}

List blocks in reading order, the starting point first; the layout uses that order. At most 12 blocks (6 to 9 reads best) and about two side by side. Titles up to 34 characters, block text up to 110, arrow labels up to 30, `ends` up to 40, sentences of `tell` up to 90.

Block kinds, each with its own shape or icon:

- `step`, `tool`, `timer` (runs on a clock), `group` (a whole file, folder or family of similar things)
- `decision`, which needs `"lines": [first, last]` around the branch, and an arrow for each answer. If both answers lead to the same block, it is a `step`: the title says what is done, the text says when
- `queue`, `file`, `database`, `storage` (buckets, blobs), `secrets`, and `store` for kept data that is none of these
- `function` (a cloud function), `server` (or container), `api` (where requests come in), `login`
- outside the program, so no `code`: `person`, `model` (an AI model), `service`, `external`

`function`, `server`, `api`, `login`, `secrets`, `storage`, `database`, `queue` and `timer` can also stand outside the code. Then leave out `code` and give the service its real name, up to 40 characters: `{"id": "s3", "title": "New photos", "kind": "storage", "name": "S3: uploads"}`. Arrows to it are `outside`, and `at` is the line that talks to it. The name before the colon must be one the code speaks of; what comes after it is yours, so take it from the code too. Use plain `service` for one whose kind you can't tell. Never write a password, key or secret value into a title, text or name.

For a block with `code`, that code, or the decorator above it, must show the kind, or the harness refuses it. `step`, `decision`, `group` and `store` need no such proof. For a `timer` that is a schedule, a timeout, an interval or a sleep in the code, not merely something that takes time. An arrow to or from a `model` must cite a line near where the code speaks of one; an agent that runs the program from outside is `external`. Pick what the code shows, not what the name suggests: a history kept in a text file is a `file`.

`lines` also narrows any block to part of a function. Arrows from it and to it are then proven from those lines only, so the line with the call must be among them, and a decorator above the function no longer counts. `covers` lists helpers folded into the block; their branches are listed for readers as code, without words from you.

To point at a block on another board use `"to": "context.build"`. It may be drawn later; it shows as a small signpost on both boards. Write such an arrow on one of the two boards, not both. Three or more plain signposts to one block are drawn as one, which names the pictures they come from. Signposts take room all the same: a picture may be 760 wide, or 960 if it has three or more of them. Never drop a true arrow to make a board fit. Shorten its labels, or give that board its own copy of the block.

Add `"start": true` to a block where work begins by itself, with nothing leading to it. When something does start it, a tool list for example, draw that arrow instead.

## Words

The reader is a developer who knows how to program but has never opened this repo. They read a block once and should know what happens there. Two things make that work, in this order: the words are **exact**, and the English is **simple**. Simple English doesn't mean simple content. Never leave out the technical term or replace it with a homely one.

**Title: the operation, as verb and object.** Name what is worked on, not your own idea of it. No riddles, no figures of speech, no "it". A block that is a thing and not a step (a queue, a file, a group, an outside service) gets a noun: "Inbound message queue". A decision gets a question that its arrows answer. Two steps never share a title, but the first board may repeat the title of the step it sums up.

**Text: what the title leaves open.** What goes in, what comes out or changes, when it happens, what limits it. One or two short sentences. Don't repeat the title, and don't explain what every developer knows.

**Label: the condition or the data.** "3 retries failed", "tool results". After a question, "yes" and "no".

| Not this | Why | This |
|---|---|---|
| Shorten the list | which list? | Summarize older messages |
| Does it want tools? | who is "it"? | Did the model call a tool? |
| Check it and tidy it up | names nothing | Drop duplicates, merge bursts |
| Turn the error into advice | a figure of speech | Return the error to the model |
| Make it fit, once | your own shorthand | Compact the chat, retry once |
| Dream | only the repo's authors know | Update long-term memory (Dream) |
| Put the order in a safe place | talks down, and hides the fact | Save the order to Postgres |
| Wake the workers up | could mean start, notify or resume | Resume paused workers |
| Handles the result | says nothing | Adds the result to the message list |
| `_drain_pending` empties pending | repeats the name of the function | Reads the messages that arrived during the run |

**Standard terms stay:** request, queue, retry, timeout, exception, cache, token, tool call, arguments. "Waiting list" for a queue is longer and less exact.

**The repo's own words stay too,** because the reader will meet them in the code. Use exactly the word that the code uses, never one that you made up, and explain it once with `terms`: what it is, in 8 to 90 characters, with no other unexplained word in it. A common word needs this as well when the repo gives it a meaning of its own ("turn", "goal", "skill"). If the word is what any developer would expect, give it an empty text, and it counts as ordinary. At most 5 of them fit on one picture: write a plain phrase for one that the reader won't meet again. `{"workspace": null}` takes a word off the list. The explanation shows only on pictures where the word itself stands: a command like "/goal" doesn't count.

**One word for one thing.** If it is a "result" in one block, it isn't an "answer" in the next.

**Be exact about conditions.** "Returns an error" and "raises an exception" are different facts. So are "always", "by default" and "only if". Give the number when there is one. Say who acts when it isn't the program itself: the model, the user, the server. In a library the reader's own code is "your code"; in an app, a person is "the user".

**Test every strong word.** Before you write "always", "never", "only", "every", "until" or "the one", look for one case in the code where it isn't so: another method, another mode, another class behind the same interface. If there is one, say what is true ("by default", "usually", "in this mode") or name the case.

**The same rules hold for everything a reader sees:** the sentences of `tell` and `forks`, the `why` of an inferred arrow, the reason of a `skip`, and `ends` (up to 40 characters). When you replace a word, replace it there too.

**Simple English:** short, whole sentences with common verbs, one fact in each, in the present tense. Short means fewer facts, not missing words: "Save the result and mark the job finished", not "Save the result, status finished". No idioms, no jokes, no "just" or "simply", no rare words. Avoid "No, unless" and sentences with two conditions. Someone whose second language is English should not need a second look.

The harness checks what can be checked without understanding: words of the repo that nobody explained, short forms, titles and labels with an "it" that points nowhere, vague words, long sentences, questions with one answer, two blocks with one title, vague notes. `put` prints these under "wording", `words` lists them all, and `finish` waits until they are settled. It can't tell whether a sentence is true, exact or easy to follow. That is what `review` is for.

## Branches

The harness finds every `if`, `case`, `except`, loop and early exit in the drawn code and sorts them:

- **path:** the answer changes which block comes next, reaches something outside, or ends the trip early. Every one must be shown.
- **inside:** it only changes which helper runs. Counted.
- **small:** it only changes a value. Counted.

There are three ways to show a path branch:

1. **Draw it** when a reader following one request would end up somewhere else: another block, a failure they'd notice, a retry, a stop. Give the arrow `when` and `when_at` (one FILE:LINE, or a list when several checks lead the same way). A path that stops uses `{"from": "check", "to": "end", "kind": "end", "at": "file.py:263", "ends": "ignored", "when": "not allowed", "when_at": "file.py:255"}`, where `at` is the `return`, `raise` or `break`.
2. **Tell it** when it is a smaller guard inside a block. `tell notes.json` with `{"board.block": [{"says": "Stops if you cancelled while it waited", "at": ["file.py:88", "file.py:120"]}]}`. One sentence of 8 to 90 characters may cover several checks that mean the same. To move a sentence to a better line, also give the old line `"says": ""`. Any line of the block will do for `at`, also one that starts no branch, such as the line that calls something which can fail. Readers see it on the page, under the picture and when they tap the block. It is not in the PNG, so what nobody may miss belongs in the block. The same list can stand in the board itself, as `"forks"` of the block. A later `put` keeps earlier words, except for lines it has new words for; a sentence that it repeats stands only at the lines it gives now. `"says": ""` takes the words about a line away.
3. **Leave it out** with `skip FILE:LINE[,FILE:LINE] "reason"` when it isn't about this flow, or changes nothing for it: a cache, a log line, a case that no caller can reach.

The harness can't see a branch that only sets a flag or picks a return value that other code acts on later (`return "retry" if x else "stop"`). Look for those yourself while you read, and draw or tell them the same way.

Read the code around each branch first, and word it as "Words" says: the exact condition and what then happens. If a picture gets crowded, move its trouble cases to a board of their own ("When the model fails") and link the two.

## Arrow kinds

| kind | means | you give | how it is checked |
|---|---|---|---|
| `call` | A uses B | optional `at`, `hops`, `through` | a chain of real calls or callbacks from A to B, with up to 3 functions in between. `hops` raises that to 6 at most |
| `return` | what B gets back from A, which it called | same | the same chain, the other way |
| `next` | B happens after A | `at`, `to_at` | both lines are in one function, each really runs that block, in that order, or a loop holds both. Two arms of one `if` or `switch` are refused. If both are on one line, check yourself which runs first |
| `shares` | A writes something B later reads | `via`, `at`, `to_at` | both lines name it. Which one writes isn't checked, so read them. A decorator above B counts as B's: `queue.push("order_tick")` and `@on_event("order_tick")` |
| `registry` | A looks B up in a table (handlers, tools, plug-ins) and runs it | `via` (the table), `at`, `to_at` | `at` in A reads the table; `to_at` puts B in it, by a decorator above B, a call that names B, or an entry of the table |
| `outside` | data enters or leaves the program | `at` | the line is inside the code end |
| `end` | the path stops here | `at`, `ends` | the line is inside A and leaves the function, or is the last one of it |
| `inferred` | the code alone cannot show it | `at`, `why` | drawn dotted, with your reason. `at` is a line inside A or B (their `code`, not `covers`). Refused if the graph can prove it, or knows that this line runs something else |

Add `"when": "tool calls"` with `"when_at": "file.py:667"` for a condition; it must cite the line where the `if`, `while` or `except` starts. Use `"label"` for a plain note (an arrow shows its `when` or its `label`, not both) and `"main": true` on the one path a normal request takes.

In a `call` of several steps, `at` is the first line, the one inside A. When A and B lie far apart, list the functions in between, `"through": ["file.ts:step"]`, and each stretch is proven on its own. Read the chain that `put` prints: the shortest one is sometimes a side route. Code in `covers` is used to prove an arrow only when the block's own `code` cannot, and `put` says so.

When calls sit inside each other, go back out one level at a time: a `return` arrow must land on a block whose lines hold the call, and a `next` goes on from there.

Prefer `next` for the order of steps. A `call` arrow says "uses", not "then".

**Code that is handed over runs later.** `save(change)` doesn't run `change`: some line inside `save` does. So a function written inside another one, a callback or a handler never follows in a `next` arrow. Draw it where it runs. In `show`, `[runs-handed]` marks the line that runs it, and a `call` arrow from there is proven. Give the function a block of its own and don't mix it with the line that hands it over. If the line that runs it is on a board that many share, draw a `call` arrow from the block that hands it over instead, and say when it runs: "runs during the save". A `return` arrow leads from it to the block that goes on after it.

**A board that several others lead to** (saving, sending, reading a file) belongs to none of them. End it with `"ends": "back to the caller"`, and add a `return` arrow only for the main path. The callers show for themselves what they do next.

**Work that runs side by side** (threads, goroutines, async tasks): the main path follows one request or one item from one worker to the next, over the queue or channel between them (`shares`, from the line that puts to the line that takes). Say in the text of the block that starts a worker what goes on at the same time.

**A failure that nothing catches** goes straight to the caller. If a developer has to know it, draw an `end` from the step that raises it, at the last line of its function, or say it in the text.

**When arrows list the ways on** (methods, kinds, cases), draw all of them or let one say "other methods". A list that leaves one out says that it doesn't exist.

**An `except` or `catch` takes a failure of every line in its `try`,** not only of the last step. Draw it from the step that fails most often and say so in the label ("the read, the change or the write failed").

In `show`, `[one-of]` marks a call through an interface or option that several functions fill in. It proves no arrow by itself: find where this flow sets it, draw from there, or use `inferred`.

If the harness refuses an arrow you believe in, read the cited lines again before reaching for `inferred`. It is usually the arrow that is wrong.

If `finish` says that much was skipped, have someone who didn't draw it read through the skips and look for steps that no block mentions.
