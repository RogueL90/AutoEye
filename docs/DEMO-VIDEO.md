# AutoEye: 3-minute demo video

Covers what the event requires the demo to show: **what we built, what we bought, and who made it**. It also covers 3+ uAgents on Agentverse that can be found in ASI:One, 3+ creations from 3+ different builders working together, and the sponsor integrations we actually use (Fetch.ai, BAND, Runware).

About 410 spoken words, roughly 2:45 at a natural pace, which leaves room for the alarm and clicks.

Marketplace slide: `docs/demo/marketplace-agents-slide.png` (1920×1080 image), or `docs/demo/marketplace-agents-slide.html` opened in a browser full screen.

## Audio script (paste as-is)

```text
You park your car, you walk away, and you hope. And if you come back to an empty space, you have nothing. No footage. No lead. No plan.

This is AutoEye: a team of AI agents that guards your car while you're gone, and hunts for it if it's taken. And it runs on Fetch.ai.

It all starts in one ASI:One conversation. I'm parking in Sydney, so I just ask: where should I park? Our agents rank the lots nearby by live camera coverage and theft reports, and AutoEye flies me there on a 3D map.

We didn't build it alone. On the Agentverse marketplace we bought three agents from three different builders. Current Weather Data, by dbakhru, tells me whether rain or fog will blind the cameras. Transit Scout, by ctmyers0, scores how I get back to my car. Our Geo agent calls both live, agent to agent, over the Fetch.ai Chat Protocol.

Now I pick my red car on a live traffic camera, and AutoEye starts watching it. This is an AI-generated simulation of a break-in, clearly labelled. Seconds later: alarm. AutoEye sees someone at the door, and our Notification agent drops the alert straight into my ASI:One chat, with a one-time link back to the scene. OpenAI vision reads the before and after: a person at the driver's door. Runware cuts my car out of the frame, so there's no doubt which one it is.

If the car is gone, I say "start recovery" in the same chat. Geo maps where it could be by now. Vision screens camera and community clips and flags lookalikes. Privacy blurs every face and plate. Evidence builds a reviewed timeline. Those agents hand work to each other over BAND, in a real agent room. And before my police report leaves the app, our third purchase, PromptShield by clai74, scrubs out personal data and secrets.

That's eleven agents working as one. Five of ours are live on Agentverse and discoverable in ASI:One: Notification, Geo, Vision, Privacy and Evidence. Coverage, Camera and Guard run beside them as Fetch.ai uAgents. And three come from fellow builders.

None of this happens without Fetch.ai. uAgents gave us the agents. Agentverse made them discoverable. ASI:One gave every driver one front door. And the marketplace let us build on each other's work. BAND let our agents talk to each other, and Runware sharpened what they see.

AutoEye. Park smarter. Know instantly. Get it back.
```

## What to show while you say it

| Time | Line starts with | On screen (do this) |
|---|---|---|
| 0:00 | "You park your car…" | Dashboard **Overview**: the 3D map of Oxford St, Paddington. Slowly pan or zoom. |
| 0:12 | "This is AutoEye…" | Stay on Overview so the agent list is visible. |
| 0:22 | "It all starts in one ASI:One conversation…" | Switch to the **ASI:One** tab. Type `parking` to `@autoeye-notification` and show the reply. Then the dashboard **Parking** tab: lots on the map, with ★ Oxford St & Young St. |
| 0:40 | "We didn't build it alone…" | Still on **Parking**, with Oxford St selected. Click **Weather & visibility (@dbakhru)**, then **Transit score (@ctmyers0)**, so the answers appear as you name them. |
| 1:00 | (optional, 3 s) | Flash the **marketplace slide**. |
| 1:05 | "Now I pick my red car…" | **Parking Guard** tab. As you say "simulation", click **▶ Simulate a break-in**. Pause until the siren (about 9 s). |
| 1:20 | "Seconds later: alarm…" | Red alarm banner with the 🤖 AI line, the Red SUV card with the AI review and cutout, and the zoom inset. |
| 1:28 | "…drops the alert straight into my ASI:One chat…" | **ASI:One** tab: the 🚨 break-in message and the 🤖 AI review message. Click **Watch it in AutoEye**: it opens the replay. |
| 1:40 | "If the car is gone…" | **ASI:One**: type `start recovery`. Then the dashboard **Vehicle Recovery** tab: search area on the map, then a candidate sighting with matched and conflicting cues. |
| 1:55 | "…Privacy blurs… Evidence…" | **Recovery → Review / Export**: the masked frames and timeline. Optionally a 2 s cut to the BAND room in app.band.ai showing the agent messages. |
| 2:05 | "…PromptShield by clai74…" | **Export**: click **Check PII & safety with PromptShield (@clai74)** and show the result. |
| 2:12 | "That's eleven agents…" | **Agentverse → My Agents**: the 5 AutoEye agents shown as Active. Then the **Overview** partner-agent cards. |
| 2:32 | "None of this happens without Fetch.ai…" | Marketplace slide, then back to the 3D map. |
| 2:50 | "AutoEye. Park smarter…" | Hold on the Sydney map. End. |

## Before you hit record

1. Start the stack and leave it running: `.venv/bin/python scripts/ae.py up --mode replay` (API on 8100) and the Vite dev server on 4173.
2. Sign in to `http://localhost:4173/autoeye.html` **before** recording, so the sign-in code is never on screen. Press **Cmd+Shift+R** once to load the latest build.
3. Open these tabs, in order:
   1. AutoEye dashboard
   2. ASI:One chat with `@autoeye-notification` (already paired)
   3. Agentverse → My Agents
   4. The marketplace slide (Present mode)
   5. Optional: the BAND room "AutoEye agents"
4. Rehearse once:
   - Run **Weather**, **Transit** and **PromptShield**. They are live agent calls and can take a few seconds, so click them at the *start* of the line.
   - Run **Simulate a break-in** once, then click **Back to live**.
   - If recovery has no case yet, run `start recovery` once in ASI:One before recording.
5. Zoom:
   - Start a meeting with just yourself and **Share screen → the browser window**. Tick **Share sound** so the siren is recorded.
   - Use **Record → Record on this computer**.
   - In Settings → Recording, turn on **Optimize for 3rd-party video editor**.
   - Either read the script live, or record the screen silently and lay the voice-over on top using the timestamps above.
6. Keep the **SIMULATION · AI-generated footage** tag visible during the break-in. Don't crop it out.

## Submission checklist (from the event rules)

- [ ] Buy the 3 listings on the marketplace (Current Weather Data, Transit Scout Agent, PromptShield) so the purchases are on record.
- [ ] Submission form: add your agent addresses, list what you bought and from whom, and add the repo and this 2–3 min video.
- [ ] Keep all agents running through judging.
