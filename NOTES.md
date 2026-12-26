# Notes: what broke, how I fixed it, and where AI helped

## What broke and how I fixed it

| Problem | Why it happened | How I fixed it |
|---|---|---|
| `git` was not recognised | Git was not installed on my laptop | Installed Git and reopened VS Code |
| Commands like `.\venv\Scripts\python` failed | I was in the wrong folder, the venv lives inside `backend` | Ran `cd backend` first |
| `{"balls": []}` and `failed to resolve host` | My database password contained `@`, which breaks a connection string. The error was hidden because it happened inside a background task | Ran a small database test to see the real error, then reset the password to letters and numbers |
| `ImportError: cannot import name 'router'` | A file was only partly pasted | Pasted the complete file again |
| `ModuleNotFoundError: No module named 'backend'` | Wrong import, the files are in the same folder | Changed it to `import hub` |
| The simulator stopped making balls | `UnboundLocalError`: I used a variable before it was created | Fixed the order of the code, and added a `supervise()` function that prints the error and restarts a crashed background task |
| `401 Invalid token` on predictions | I pasted the stored password hash instead of the login token | Logged in again and used the token from the response |
| Chat WebSocket would not connect | The path is `/api/ws/chat` because the router has an `/api` prefix | Used the right path |
| Groq login failed in my browser | A browser or sign-in problem | Used Gemini instead, through its OpenAI-compatible URL. The code only reads the URL, model and key from settings, so any provider works |
| Gemini sometimes gave 503 or timed out | Free tier under load | Short timeouts, template commentary as a fallback, and moderation falls back to the local blocklist |
| `git push` was rejected | GitHub had a commit my laptop did not have | `git pull --rebase`, then push |

## Design choices that came from problems I expected

- **Neon to Supabase:** the simulator never stops, so a database that charges by active hours would run out in about two weeks.
- **UptimeRobot:** the free Render instance sleeps after 15 minutes without traffic, which would stop the simulator.

## Decisions

- **Subscribe to the hub before replaying missed balls**, so no ball can fall into the gap.
- **Ask the match computes every number in Python.** The LLM can only choose a category.
- **Commentary has a template line for every ball**, so the LLM can fail without affecting the feed.
- **Rate limit before moderation**, so spam cannot use up LLM quota.
- **Only the latest 5,000 balls are stored**, because of the free database limit.

## Where AI helped

I built this with AI assistants (Claude and ChatGPT) as pair programmers: they suggested the architecture and wrote first drafts of most files, and explained errors. I ran every step on my machine and then checked the result myself:

- I compared the scoreboard with the raw balls from `/balls` by adding up runs, wickets and legal balls by hand.
- I tested reconnect replay in the browser console by closing a WebSocket, waiting, and reconnecting with the last `seq` to confirm no gaps.
- I tried predictions, abusive chat and "Ask the match" questions (including "Who will win?" and a prompt injection) in Swagger.
- I wrote unit and contract tests and ran them locally and against the live server.

Where I did not use AI output as it was: Where I checked the AI's work myself: I added up runs, wickets and legal balls from `/balls` by hand and compared them with the scoreboard. I tested reconnect in the browser console by closing the WebSocket, waiting, and reconnecting with my last `seq`. I also found that my database password contained `@`, which broke the connection, and fixed it by resetting the password.