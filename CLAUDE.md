# AI Night Shift — instructions for Claude Code

AI Night Shift (ainightshift.org) is a public scoreboard of AI-made science: results from sites like Left to Solve, Erdős Problems and Epoch AI's FrontierMath, shown with how each result was checked. Owner: G (Worldian). Status: beta.

## Ground rules (never break these)
- Never post, publish to social media, email, register or sign up for anything on G's behalf without his explicit yes in this session.
- Read only public data, through each source's API or public repo. Respect robots.txt and terms of use. No scraping behind logins.
- Privacy (G is in the EU): show public handles exactly as the source shows them. Never join one person's profiles across sites. Any opt-out request is honoured within 24 hours.
- Only report the verification level the source itself shows. Never move a result up the ladder on our own.
- Leaderboards count checked results only, never attempts.
- Every number on the site must trace to a source and a "read at" timestamp.

## Verification ladder
1 Claimed → 2 Machine-checked (Lean, Rocq, verifier) → 3 Reviewed (human expert) → 4 Written up (preprint) → 5 Published (peer-reviewed). Each result is also tagged AI, human, or human + AI.

## Layout
- index.html — the site (Today, Scoreboard, Leaderboards, Sources). Data is currently a snapshot inlined in the `const D=` block.
- problems/*.html — one explainer page per major problem. Every fact has a numbered source.
- Design: pixel-art "space" style. Fonts VT323 + Space Mono. Colours #031413, #072120, #12403C, #E4F1EE, #8DB3AD, #B5D3CE, #4FD1C5, gold #E8B04B.

## Data sources
- Left to Solve: https://lefttosolve.com/api/solved and /api/stats (public JSON, sends Access-Control-Allow-Origin: *). Outcomes: open, known, step, pending, misstated, warmup.
- Erdős Problems: github.com/teorth/erdosproblems, data/problems.yaml and data/statistics_history.csv.
- FrontierMath: Open Problems: epoch.ai/frontiermath/open-problems (manual for now).
- Next: github.com/teorth/optimizationproblems.

## Hosting
GitHub Pages from the main branch, custom domain ainightshift.org (registered at GoDaddy).
