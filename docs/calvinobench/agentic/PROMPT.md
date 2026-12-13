# Prompt to paste ({LABEL})

Open the agent with this run folder as its workspace, then paste the prompt below.

---

You are painting CalvinoBench in this folder as the painter "{LABEL}". Read AGENTS.md first and follow it exactly. Then work through QUEUE.md from the top. Paint one city at a time, in its own folder, starting each city from scratch.

For every city, look at your own picture before you finish it: make a downscaled copy in look/, open it with your image-viewing tool, and revise up to two times. Never use an image generator or any image tool that makes pixels. Every pixel comes from draw.py.

Keep going until every city in QUEUE.md is ticked. Don't stop to ask me questions. If a city fails, note it in that city's NOTES.md and move on. When the queue is done, reply with three things: how many cities are done, any that failed, and which picture you think is your best.

---

Per-city alternative (closest to how the Claude painters ran: a fresh session per city). Start a new session for each city and paste:

> You are painting the CalvinoBench city CITY in this folder as the painter "{LABEL}". Read AGENTS.md and follow it exactly for CITY only, then tick it in QUEUE.md. Look at your picture before you finish, and revise up to two times. Reply in at most three lines: done or failed, byte-identical yes or no, and one line on the picture.
