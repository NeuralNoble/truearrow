# truearrow

A command-line harness that lets a coding agent draw how a codebase works, as small linked pictures whose arrows are checked against the code.

It has no agent and no model of its own. A coding agent such as Claude Code drives it through a skill: the agent decides what to show and writes the words. The harness holds the code graph, tests every arrow, places every block, and has the last say on whether a picture gets in.

<img src="examples/openclaw/openclaw-6-loop.png" width="420" alt="The agent loop of OpenClaw: ask the model, run the tools it wants, ask again until it is done, with the ways it can end early">

One of ten pictures of [OpenClaw](https://github.com/openclaw/openclaw), a TypeScript project of about 3 million lines.

The numbers follow one message from the first input to the final answer, across all the pictures. A small key on each picture says what the lines, colours and shapes mean.

Ask a coding agent for a diagram of a big repo in one go and you tend to get a wide, tangled picture that you can't trust. truearrow refuses a picture that the code doesn't back or that would look messy, and says why, so the agent can fix it.

You get a PNG and an SVG for each picture, and one page, `my-repo-diagram.html`, where a tap on a block or an arrow shows the file and line behind it. Pages open light, with a button for dark. Every file starts with the name of the repo. Two flags add more:

- **`--landscape`** also draws every picture from left to right, for wide screens and slides.
- **`--canvas`** also writes `my-repo-board.html`, one board with all the pictures side by side and lines that join them. Drag to move, scroll or pinch to zoom, tap a block for its code, and use the arrows at the bottom to walk the main path step by step.

The same agent loop in landscape:

<img src="examples/openclaw/landscape/openclaw-6-loop.png" alt="The same agent loop in landscape, from left to right">

All ten pictures on the zoomable board, seen from far away:

<img src="docs/canvas.png" alt="The zoomable board of OpenClaw: ten pictures side by side, joined by lines, with a menu, zoom buttons and buttons to follow the path">

This screenshot is from version 2.1, so some titles read differently now.

## New in version 2.2

- **Clearer words.** The skill now tells the agent how to word a block for a developer who is new to the repo: titles that name the real operation, the exact technical terms, and simple English.
- **The repo's own words are explained once.** truearrow spots words that only this repo uses, like "goal" or "workspace", and asks for a short explanation. Each picture shows the ones it uses at the top.
- **Every picture can be read on its own.** It opens with what the program is, a title and one line on what it shows.
- **Two fresh readers.** `review` writes a brief for a helper that sees only the pictures and one for a helper that compares every block, and every sentence under a picture, with the code. `finish` waits until their findings are settled.
- **Two fresh critics.** `review` also writes a brief for a helper that looks for arrows which mislead and one for a helper that looks for what is missing. Each finding cites a line of the code. The agent changes the picture or says why not (`review --settle`), and `finish` waits for all but the small ones.
- **Code that is handed over runs later.** truearrow knows which line runs a function that was passed in, and refuses an arrow that shows its work too early. It also refuses a "next" between two arms of one `if` or `switch`, and prints which answer runs when a test is true, so a swapped yes and no stands out.
- **Better links.** Go methods of another package, functions of one name, `@overload` stubs, constructors, a base class with several children, TypeScript functions with a cast, functions that always end the program. A name that only one function has proves nothing any more: `header.Set()` may belong to a library.
- **Old sentences are noticed.** After the code changed, `recheck` also names every sentence whose cited line now reads differently.
- **Fixed:** the share of the flow that is drawn, grouped, left out or missing could differ by a few percent from run to run. After the code had moved, corrected boards could be refused because of old sentences.

## New in version 2.1

- **An icon for each kind of service**, with its real name under it, like "S3: uploads": cloud functions, servers, file storage, databases, queues, API gateways, schedulers, logins and secrets. [What the pictures show](#what-the-pictures-show)
- **Every file carries the name of the repo**, like `my-repo-diagram.html`. In version 2 they were all called `diagram.html`.
- **Tables of handlers or tools can be proven.** An arrow can say "A looks B up here", and `show` lists the calls it can't follow.
- **Passwords and keys written into the code are hidden** in the lines that the pages quote.

## New in version 2

- **Branches.** Every place truearrow finds where the path splits must be drawn, told in words or left out with a reason. [Which branches are shown](#which-branches-are-shown)
- **One path from start to end.** The main path is numbered from the first input to the final output, and it may not break off.
- **Icons, shapes and a key** for databases, files, queues, tools, people, AI models and outside services.
- **Landscape pictures** with `--landscape`, and **a board you can drag and zoom** with `--canvas`.
- **Light pages**, with a button for dark that remembers your choice.

A diagram made with an older version needs some work before it passes `finish`: run `index` again, add `about` and `path` to the plan, then see what `gaps` and `words` list.

## How it works

truearrow drew this picture of itself. Your repo goes in at the top, the coding agent draws one picture at a time, and each check can send it back with reasons.

<img src="docs/truearrow-1-trip.png" width="560" alt="How truearrow works: it reads the code into a graph, the coding agent draws one picture, truearrow checks it against the code, places the blocks, lists what no picture shows, writes briefs for four fresh helpers, collects their answers, then tests that nothing is left open and writes the finished pictures">

Closer up: [reading the code](docs/truearrow-2-read.png), [checking a picture](docs/truearrow-3-check.png), [placing the blocks](docs/truearrow-4-place.png), [places where the code splits](docs/truearrow-5-splits.png), [checking the words](docs/truearrow-6-words.png), [settling what the critics found](docs/truearrow-7-critics.png).

### What each step does

1. **Read.** A graph tool finds the calls. truearrow adds branches, loops, callbacks and the lines each function covers.
2. **Prove.** Each arrow needs a real chain of calls, two lines in the right order in one function, a queue or file that both sides name, or a table that one side fills and the other looks up. A chain longer than seven calls must name the steps between. What the code can't show is marked as inferred, with a reason, and is drawn dotted.
3. **Place.** Fourteen layouts are tried for each picture and the cleanest is kept. The agent never sets a position.
4. **Measure.** Overlaps, spilled text, lines through blocks, crossings and width are computed. A picture over the limits is refused.
5. **Check the words.** Words that only this repo uses, titles with an "it" that points nowhere, vague words, long sentences and questions with one answer are listed until they are settled. A fresh reader, a checker and two critics then judge what a rule can't.
6. **Look for gaps.** Functions of 12 lines or more that the flow uses are listed until each one is drawn, folded into a block or left out with a reason. So is every place in the drawn code where the path splits, and every block that leads nowhere.

### Which branches are shown

Code asks thousands of small questions, so truearrow sorts them by what the answer changes:

| Group | The answer changes | What happens |
|---|---|---|
| Path | where the request goes next, or whether it stops, fails or goes round again | must be drawn as an arrow, told in a sentence under the picture, or left out with a reason |
| Helper | only which helper runs, inside the same block | counted |
| Value | only a value | counted |

Path branches in helpers that are folded into a block are listed as code when you tap the block. The page gives the count for each group.

### What the pictures show

| On the picture | Meaning |
|---|---|
| Thick dark line | the main path, the usual case. Numbered from the first input to the final output |
| Thin grey line | another path: a branch, a side step, something that comes back |
| Dotted orange line | inferred: the code alone can't show it |
| Yellow, cut corners | a decision, with an arrow for each answer |
| Blue | something that keeps data: a cylinder is a database, a folded corner is a file, three small boxes are a queue |
| Black | outside the program: a person, an AI model, a service. A service that truearrow can name shows its real name |
| White | a step, with a small icon if it is a tool, runs on a clock, or is one of the kinds below |
| Green | a group of similar parts in one block |
| Grey pill | the path ends here |
| Dashed grey box | continues in another picture |

Each kind of service has its own icon. They are plain signs drawn for this project, not company logos:

<img src="docs/icons.png" alt="Twelve blocks with their icons: cloud function, server or container, file storage, database, queue, entry for requests, runs on a clock, login, secrets, person, AI model and outside service">

The same icon on a white or blue block means that the repo's own code does that job. On a black block it is a service that the code talks to.

A block gets one of these looks only if the code shows it, and a service gets a name only if the code speaks of it. For a service that truearrow knows, like S3, a tap on the arrow also shows the line that sets it up. `truearrow services` lists them. Anything else stays a plain outside service. The key on each picture lists only what is on that picture.

## Does it need an API key?

No. truearrow never calls a model. It reads your code on your own machine, and it needs the network only for the install.

The thinking is done by your coding agent. The steps below use Claude Code, which has its own sign-in. Any agent that can read a file and run commands can follow `skill/SKILL.md`.

## Install

You need Python 3.12 or newer and Node 20 or newer.

    git clone https://github.com/NeuralNoble/truearrow
    cd truearrow
    python -m venv .venv
    source .venv/bin/activate
    pip install -e .
    truearrow setup

`setup` fetches the layout engine, the font and the graph tools from npm. To check that all is well:

    python -m unittest discover tests

## Use it with Claude Code

1. Copy the skill into the repo you want to draw:

       mkdir -p /path/to/your-repo/.claude/skills/truearrow
       cp skill/SKILL.md /path/to/your-repo/.claude/skills/truearrow/

2. Start Claude Code in that repo, from the same terminal, so that it finds the `truearrow` command:

       cd /path/to/your-repo
       claude

3. Say what you want to understand. The more exact the question, the better the pictures:

   > Use truearrow to draw how a chat message gets in, how the agent loop works and how the context is built.

4. It reads the code, plans the pictures and draws them one at a time. Ask for "every branch" to get the full story, which takes more pictures. A refused picture comes back with reasons and is drawn again.
5. Open `truearrow-work/out/my-repo-diagram.html`, with your repo's name in place of `my-repo`, or look at the PNGs beside it. Ask for "landscape" or "a board I can zoom" to get those as well. The board is `truearrow-work/out/my-repo-board.html`.

The results and the copy of the skill are new files in your repo. If you don't want them in git, add `truearrow-work/` and `.claude/skills/truearrow/` to `.gitignore`.

When the code changes, ask it to run `index` and `recheck`: that lists every arrow that is no longer true.

## The commands

The agent runs these, but you can too. Everything goes into `truearrow-work/` in the folder you are in. To use another one, put `-w OTHER` right after `truearrow`.

| Command | What it does |
|---|---|
| `truearrow index REPO` | reads the repo into a code graph; `--include src/` limits it |
| `truearrow find WORD` | searches functions and classes by name; `find @tool` lists all with that decorator |
| `truearrow show NAME` | what a function uses, what uses it and which calls can't be followed; `-s` adds its source |
| `truearrow services` | outside services that the code sets up, such as S3 or Redis, with the lines that do it |
| `truearrow trace A B` | the chain of calls from A to B |
| `truearrow plan plan.json` | saves the title and the list of pictures |
| `truearrow terms terms.json` | explains the repo's own words, once for all pictures |
| `truearrow put board.json` | adds a picture, if it passes |
| `truearrow words` | wording that stands out, with a way to fix it |
| `truearrow review` | briefs for a fresh reader, a checker and two critics; with their answers, what to reword and to settle; `--list` shows it again, `--settle N "how"` closes a finding of the critics |
| `truearrow gaps` | code and branches that no picture shows, and blocks that lead nowhere; `--board ID` for one picture |
| `truearrow tell words.json` | adds sentences about smaller branches inside blocks |
| `truearrow skip CODE "reason"` | leaves code, or one branch (`file.py:12`), out, with a reason that readers see |
| `truearrow recheck` | after the code changed: tests every arrow again, and names sentences whose lines now read differently |
| `truearrow render` | writes the pictures; `--landscape` and `--canvas` add the wide ones and the board you can zoom |
| `truearrow finish` | the last check, then writes the pictures; takes the same two flags |

To try it with no agent, let it read its own code:

    truearrow index .
    truearrow show put
    truearrow trace put measure

`skill/SKILL.md` has the format of a picture and the rules for its words.

## Which languages

| Language | Graph tool | Tested |
|---|---|---|
| Python | scip-python | drawn end to end on [nanobot](examples/nanobot), TinyDB, Uvicorn, RQ and truearrow itself. The tool found 280 of 284 hand-listed links |
| TypeScript, JavaScript | the TypeScript compiler | drawn end to end on [OpenClaw](examples/openclaw) and ofetch. 427 of 436 hand-listed links found there, and 286 of 290 on a second repo. Plain JavaScript was not tried |
| Go | CodeGraph | drawn end to end on hey, a small command-line program |
| Rust, Java, Ruby, PHP, C#, Kotlin, Swift, Scala, C, C++, Lua, Elixir | CodeGraph | wired in, not tested |

How the tools compared is in [docs/graph-tools.md](docs/graph-tools.md). `index --graph` takes another tool or a JSON file of links.

## How well it does

For version 2.2, fresh agents that knew only this README and the skill drew four repos from scratch. Other agents then compared every box and every sentence with the code (the checker) or looked for misleading arrows and missing steps (the critics). Each finding was checked against the code before anything was changed.

| Repo | Pictures | Boxes | Arrows | First check of boxes and sentences | Critics |
|---|---|---|---|---|---|
| [TinyDB](https://github.com/msiemens/tinydb), a small Python database | 15 | 104 | 135 proven, 28 inferred | 118 of 124 true, 6 inexact | 47 findings, none high |
| [ofetch](https://github.com/unjs/ofetch), a TypeScript library | 7 | 60 | 82 proven | 65 of 69 true, 4 inexact | 31 findings, none high |
| [hey](https://github.com/rakyll/hey), a Go command | 5 | 39 | 52 proven | 47 of 47 true | 29 findings, 1 high |
| [Uvicorn](https://github.com/Kludex/uvicorn), a Python web server | 8 | 60 | 77 proven, 7 inferred | 70 of 77 true, 7 inexact | 35 findings, none high |

A finding is "high" if a developer would believe something false about the program. Almost every finding was right, and most were about something missing or an order that misled in a detail. They were corrected, told in a sentence or, for 6 of the 142, left out with a reason. So expect a first drawing to be mostly right and worth one round with the critics. "First check" counts boxes together with sentences around them, so it can be more than the number of boxes.

## What it can't do

- **It reads code, not cloud setup files.** Terraform, CloudFormation or Docker files are not read. What only they say, such as which function a queue starts, isn't known.
- **It can't judge the words by itself.** Its rules find a vague word or an unexplained one, not a sentence that is untrue or hard to follow. That is left to two fresh helpers, which are AI models too and can miss a fault. No person has tested the new words yet.
- **The helpers don't settle everything.** On [RQ](https://github.com/rq/rq), drawn from scratch, a reader still had to guess at 2 of 41 blocks after three rounds. A checker found none of the 41 wrong. On the examples and the four repos above, the last few rewordings were compared with the code by the agent alone.
- **An arrow can be proven and still mislead.** In earlier versions readers compared the examples with the source: 2 of 86 arrows on nanobot misled, 1 of 86 on OpenClaw, and 1 of the 86 added later. All were fixed. In version 2.2 two critics went over nanobot again and found 28 more points, none that would make a reader believe something false about the program as a whole, such as `/new` that also starts a new history. OpenClaw was not criticised again. So look at the pictures yourself.
- **On OpenClaw, the sentences under the pictures were not read by the helpers.** There are 1,137 of them, most written before the checker's brief held such sentences. Some are less plain than the words in the blocks. The four repos above and nanobot had all of theirs checked.
- **It doesn't check the reasons for leaving code out.** In an early version of the OpenClaw pictures 42% of the flow was left out, and truearrow said that nothing was missing. Readers then found 8 real steps hidden there. They were added, and `finish` now warns when much is left out. In a big repo, have someone else read that list.
- **It can't tell a swapped yes and no by itself.** It prints which answer runs when the test in the code is true, and leaves the comparison to the agent and the critics.
- **The sentences are not in the PNG.** They stand on the page, under each picture.
- **It doesn't find every branch.** A reader listed the path branches of 25 functions from the source alone, and 88 of 117 were on truearrow's list: 55 of 63 on nanobot, 33 of 54 on OpenClaw. It misses a branch that only sets a flag or picks a value which other code acts on later. Those that mattered were added by hand.
- **On the zoomable board, lines between pictures cross each other** in the gaps, 85 times on OpenClaw. No line runs through a picture it doesn't belong to, and nothing overlaps.
- **Not every branch is an arrow.** OpenClaw has 1,622 path branches. Drawn as arrows they would be unreadable, so 69 are. 1,137 are told in words under the pictures, 388 are listed as code when you tap a block, and 28 are left out with a reason.
- **Some links exist only while the program runs:** handlers inside a library, functions handed over from outside the repo, messages between threads. Those are inferred at best. A table of handlers or tools can be proven if the lines that fill it and read it are in the repo.
- A very large repo takes a while to read: about 4 minutes for 10,000 files of OpenClaw, 16 seconds for 1,000 files of another repo.

## The examples

The pages quote short lines of the projects they draw. Both projects are under the MIT licence, and a copy is in each folder.

| Example | Drawn from |
|---|---|
| [examples/nanobot](examples/nanobot) | [HKUDS/nanobot](https://github.com/HKUDS/nanobot) at `5793e3d` |
| [examples/openclaw](examples/openclaw) | [openclaw/openclaw](https://github.com/openclaw/openclaw) at `8ab2aee` |

OpenClaw also has its [landscape pictures](examples/openclaw/landscape) and its zoomable board, `openclaw-board.html`.

GitHub shows the source of these HTML files, not the page. Download it and open it in a browser.

## Licence

MIT, see [LICENSE](LICENSE). The two example projects keep their own copyright.
