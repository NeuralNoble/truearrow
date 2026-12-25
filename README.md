# truearrow

A command-line harness that lets a coding agent draw how a codebase works, as small linked pictures whose arrows are checked against the code.

It has no agent and no model of its own. A coding agent such as Claude Code drives it through a skill: the agent decides what to show and writes the words. The harness holds the code graph, tests every arrow, places every block, and has the last say on whether a picture gets in.

<img src="examples/openclaw/5-loop.png" width="420" alt="The agent loop of OpenClaw: ask the model, run the tools it wants, ask again until it is done">

One of eight pictures of [OpenClaw](https://github.com/openclaw/openclaw), a TypeScript project of about 3 million lines.

Ask a coding agent for a diagram of a big repo in one go and you tend to get a wide, tangled picture that you can't trust. truearrow refuses a picture that the code doesn't back or that would look messy, and says why, so the agent can fix it.

You get a PNG and an SVG for each picture, and one page, `diagram.html`, where a tap on a block or an arrow shows the file and line behind it.

## How it works

truearrow drew this picture of itself. Your repo goes in at the top, the coding agent draws one picture at a time, and three checks can send it back.

<img src="docs/1-trip.png" width="560" alt="How truearrow works: it reads the code into a graph, the coding agent draws one picture, truearrow checks it against the code, places it, checks that it is tidy and that an edit is worth keeping, lists what is still missing, then writes the finished pictures">

Closer up: [reading the code](docs/2-read.png), [checking one arrow](docs/3-check.png), [placing a picture](docs/4-place.png).

### What each step does

1. **Read.** A graph tool finds the calls. truearrow adds branches, loops, callbacks and the lines each function covers.
2. **Prove.** Each arrow needs a real chain of calls, two lines in the right order in one function, or a queue or file that both sides name. A chain longer than six calls must name the steps between. What the code can't show is marked as inferred, with a reason, and is drawn dotted.
3. **Place.** Fourteen layouts are tried for each picture and the cleanest is kept. The agent never sets a position.
4. **Measure.** Overlaps, spilled text, lines through blocks, crossings and width are computed. A picture over the limits is refused.
5. **Look for gaps.** Functions of 12 lines or more that the flow uses are listed until each one is drawn, folded into a block or left out with a reason.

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

4. It reads the code, plans 4 to 8 pictures and draws them one at a time. A refused picture comes back with reasons and is drawn again.
5. Open `truearrow-work/out/diagram.html`, or look at the PNGs beside it.

When the code changes, ask it to run `index` and `recheck`: that lists every arrow that is no longer true.

## The commands

The agent runs these, but you can too. `-w` names the folder for the results.

| Command | What it does |
|---|---|
| `truearrow -w work index REPO` | reads the repo into a code graph; `--include src/` limits it |
| `truearrow -w work find WORD` | searches functions and classes by name |
| `truearrow -w work show NAME` | what a function uses and what uses it; `-s` adds its source |
| `truearrow -w work trace A B` | the chain of calls from A to B |
| `truearrow -w work plan plan.json` | saves the title and the list of pictures |
| `truearrow -w work put board.json` | adds a picture, if it passes |
| `truearrow -w work gaps` | code that the flow uses and no picture shows |
| `truearrow -w work skip CODE "reason"` | leaves code out, with a reason that readers see |
| `truearrow -w work recheck` | tests every arrow again |
| `truearrow -w work finish` | the last check, then writes the pictures |

To try it with no agent, let it read its own code:

    truearrow -w work index .
    truearrow -w work show cmd_put
    truearrow -w work trace cmd_put measure

`skill/SKILL.md` has the format of a picture.

## Which languages

| Language | Graph tool | Tested |
|---|---|---|
| Python | scip-python | drawn end to end on [nanobot](examples/nanobot) and on truearrow itself. The tool found 280 of 284 hand-listed links |
| TypeScript, JavaScript | the TypeScript compiler | drawn end to end on [OpenClaw](examples/openclaw). 427 of 436 hand-listed links found there, and 286 of 290 on a second repo. Plain JavaScript was not tried |
| Go, Rust, Java, Ruby, PHP, C#, Kotlin, Swift, Scala, C, C++, Lua, Elixir | CodeGraph | wired in, not tested |

How the tools compared is in [docs/graph-tools.md](docs/graph-tools.md). `index --graph` takes another tool or a JSON file of links.

## What it can't do

- **It doesn't check the words.** Readers who had not drawn the pictures checked the examples against the source. On nanobot, 1 of 64 block texts and 2 of 86 arrows misled. On OpenClaw, 5 of 66 block texts and 1 of 86 arrows did. All were fixed.
- **It doesn't check the reasons for leaving code out.** On OpenClaw 42% of the flow was left out, and truearrow said that nothing was missing. Readers then found 8 real steps hidden there. They were added, and `finish` now warns when much is left out. In a big repo, have someone else read that list.
- **It counts functions, not branches.** A function that is drawn can hold an `if` that no picture shows.
- **Some links exist only while the program runs:** plug-ins, event listeners, messages between threads, handlers inside a library. Those are inferred at best.
- An arrow can rest on a real call and still give the wrong idea, so look at the pictures yourself.
- A very large repo takes a while to read: about 4 minutes for 10,000 files of OpenClaw, 16 seconds for 1,000 files of another repo.

## The examples

The pages quote short lines of the projects they draw. Both projects are under the MIT licence, and a copy is in each folder.

| Example | Drawn from |
|---|---|
| [examples/nanobot](examples/nanobot) | [HKUDS/nanobot](https://github.com/HKUDS/nanobot) at `5793e3d` |
| [examples/openclaw](examples/openclaw) | [openclaw/openclaw](https://github.com/openclaw/openclaw) at `8ab2aee` |

GitHub shows the source of a `diagram.html`, not the page. Download it and open it in a browser.

## Licence

MIT, see [LICENSE](LICENSE). The two example projects keep their own copyright.
