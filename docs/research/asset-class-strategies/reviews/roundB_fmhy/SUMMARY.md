# roundB_fmhy SUMMARY (2026-12-13)

Sites chosen from https://fmhy.net/ai: those explicitly marked No Sign-Up (Google AI Mode, Ai2 Playground, Solar, NVIDIA NIM, AI Assistant, Apertus 8B). Model labels are what the site displayed, not provenance. Correct worked-example value: z about 3.41, per-trial alpha 0.000649.

| Site | Reachable | Prompt | Answer len (chars) | Worked example | 5-part structure | Verdict |
|---|---|---|---|---|---|---|
| Ai2 Playground | yes | full | 10341 (about 1761 words) | alpha 0.000649 right, **z = 3.11 WRONG** | all 5, exceeds 900-word cap | PARTIAL: engaged with the briefing (quotes claim 1 and [MR] numbers correctly) but wrong z |
| Solar Chat (shows Solar Mini 4.5) | yes | full | 6104 (about 1026 words) | 0.000649 and **z = 3.41 correct** | all 5, slightly over 900 words | USABLE |
| Google AI Mode | yes | short (full rejected: "message is too long") | 6424 (about 1159 words, inflated by glyph-per-line math) | 0.0006493 and **z = 3.41 correct** (math rendered as split glyphs) | all 5 | USABLE (answered the 7.4 KB short prompt only) |
| AI Assistant (aiassistantbot.pages.dev) | yes | full, tried twice | 0 | none | none | FAILED: both sends returned "Check your internet / Disable any proxy/VPN [CORS modified]" |
| Apertus (publicai.co/chat) | yes | full, then short | 0 | none | none | FAILED: text inserted, Enter and Send button did nothing, page shows "LOG IN", no reply |
| NVIDIA NIM (build.nvidia.com/models) | yes | none sent | 0 | none | none | FAILED: model catalogue page, no chat composer, "Login" shown; not pursued |

USABLE: 2 (Solar, Google AI Mode). PARTIAL: 1 (Ai2). FAILED: 3.

Notes
- No sign-up, login or CAPTCHA was attempted. Login controls were only observed on Apertus and NVIDIA NIM (not clicked).
- Solar: the prompt was sent 3 times (runs 2 and 3 stayed on a "thinking" state with no answer text after 60 s; the answer was read from the first run's saved chat). Three Solar chats now exist.
- Google AI Mode puts the prompt in the URL (q=); first attempt with the 31 KB prompt was refused, second with promptB_short.txt succeeded.
- Only 6 sites carried an explicit No Sign-Up mark in the chat section with a working target; fewer than 8 as the cap allowed.
- Raw captures: _raw_*.json/txt; helpers run.py, build.py.
