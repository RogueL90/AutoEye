# ASI:One delayed-delivery results

uagents 0.27.0 / uagents-core 0.4.13. ASI:One web chat on macOS. Sender routed via the ASI:One relay `api.asi1.ai/v1/asi/agentverse/messages/submit`.

| Test | Session used | Agent log | Shown in chat | Notes |
|---|---|---|---|---|
| delay 60 s, tab open | new (interval context) | sent | **no** | ASI:One did not attach it to the chat |
| delay 60 s, second try | new | sent | not checked | |
| delay 10 s, tab open | **original chat session** | `DELIVERED via HTTP` | **yes** | fix: reply through the original session |
| delay 60 s, tab open | original | not logged | reported yes | no matching send in the log, so the 10 s message was probably the one seen. **Unverified.** |

**Decision:** outbound alerts are sent with the binding's most recent ASI:One session id, stored on every inbound turn. Live delivery is enabled with the session-pinning approach. Because >60 s delivery and phone banners are unverified, every alert also stays pending for `latest alerts`, and arming tells the driver they can ask for latest alerts at any time.
