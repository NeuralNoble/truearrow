# Which graph tool finds the real calls

`index --graph` takes `auto`, `scip-python`, `typescript`, `scip-typescript`, `codegraph`, `graphify`, or a JSON file of links from any other tool (format at the top of `graphs.py`). `auto` uses scip-python for Python, the TypeScript compiler for TypeScript and JavaScript, and CodeGraph for the rest.

## Python

Tested on nanobot (commit 5793e3d, 24 December 2026): 28 functions on the path from chat to agent loop to context to reply. An agent listed what they use by reading the source, without any tool: 284 links with a known target.

| Tool | Found | Wrong | Callbacks found | Gives the line |
|---|---|---|---|---|
| scip-python 0.6.8 | 280 (98%) | 0 | 24 of 24 | yes |
| codebase-memory-mcp 0.13.0, calls only | 262 (92%) | 0 | 16 of 24 | yes |
| codebase-memory-mcp 0.13.0, with its "usage" links | 269 (94%) | 19 | 23 of 24 | yes |
| CodeGraph 1.6.7 (@colbymchenry) | 264 (92%) | 1 | 17 of 24 | yes |
| GitNexus 1.6.12 | 229 (80%) | 0 | 0 of 24 | not in this test |
| code-review-graph 2.4.0.1 | 197 (69%) | 3 | 0 of 24 | yes |
| Graphify 0.9.133 | 188 (66%) | 0 | 0 of 24 | yes |

With the harness's own layer on top, CodeGraph reaches 94% and Graphify 92%, both with nothing wrong. That layer was written while looking at this repo, so expect less elsewhere. scip-python needs no help.

CodeGraph and codebase-memory-mcp are a near tie for second. CodeGraph is the one wired in because its callback links did not bring the wrong ones along.

Notes: scip-python is Python only and the slowest (about 90 seconds here, CodeGraph about 27). GitNexus is licensed for non-commercial use only. Not run: CodeBoarding, which needs a model key, and @optave/codegraph, which had 48 GitHub stars when checked, too few to install unasked. The answer key was made by one model and only the disputed links were looked at twice.

## TypeScript

Tested on OpenClaw (commit 8ab2aee, 25 December 2026): 19 functions and classes on the path from a Telegram message to the reply. Two agents listed what they use by reading the source: 436 links with a known target inside the folders that were indexed.

| Tool | Found | Methods of objects | Callbacks | Through a re-export |
|---|---|---|---|---|
| `typescript` (`node/tslinks.mjs`, on TypeScript 6.0.3) | 427 (98%) | 87 of 94 | 24 of 26 | 35 of 35 |
| CodeGraph 1.6.7, with the harness's own layer (what `auto` used before) | 361 (83%) | 46 of 94 | 6 of 26 | 28 of 35 |
| scip-typescript 0.6.2 | 359 (82%) | 34 of 94 | 16 of 26 | 29 of 35 |
| CodeGraph 1.6.7 alone | 337 (77%) | 21 of 94 | 4 of 26 | 32 of 35 |

All of them find nearly every plain call. They differ on calls through an object that a function made, which is how much TypeScript is written. scip-typescript loses those because the object's type has no name, so `tslinks.mjs` asks the same compiler directly.

`tslinks.mjs` was written while looking at that list, so it was then tried on a repo it had never seen, gemini-cli (commit 6506765): 286 of 290 links found (99%), against 267 (92%) with CodeGraph. On both repos every link it gave that the list did not have was read, 40 or so on OpenClaw and 15 on gemini-cli: none was plainly wrong and one was doubtful. Most were property getters and optional callbacks.

When several classes or options could be behind a call, the link is marked `one-of` and proves no arrow. That was the case for 5 of the 436.

Speed: about 4 minutes for OpenClaw (10,000 files indexed, with what they import read too) and 16 seconds for gemini-cli (1,000 files).
