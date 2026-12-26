# openclaw

How OpenClaw answers a chat message, in 10 pictures. Start with `openclaw-1-trip.png`. `openclaw-diagram.html` holds them all, with the code behind each block and arrow.

122 arrows are proven and 5 inferred. The drawn code splits in 12,452 places, and 1,622 of them change the path: 69 are drawn, 1,137 are told in a sentence under the picture, 388 sit in helpers and are listed as code, and 28 are left out with a reason. 36% of the code the flow uses was left out on purpose, and the reasons are on the page.

Drawn from https://github.com/openclaw/openclaw at commit `8ab2aee912fa3af4c8d08918b6c3f5c0099a5164`. The code quoted in `openclaw-diagram.html` is copyright (c) 2026 OpenClaw Foundation, under the MIT licence in `LICENSE`.

`landscape/` has the same pictures from left to right. `openclaw-board.html` is one board with all of them joined: drag to move, scroll or pinch to zoom.

`boards/` holds the pictures as the agent wrote them, the plan and the explained words.
