# Agent Incident Forensics — 2-minute demo video (shooting script)

**Product:** Agent Incident Forensics · **Engine:** TrueAsOf
**Target runtime:** ~1:50 (leaves headroom under 2:00)
**Voiceover:** verbatim below — do not paraphrase on camera.
**Recording surface:** the live demo (`demo.html`). Open it full-width so the
timeline and forensic readout sit side by side. Use the **Stale address** preset as the default.

---

## Beat sheet

| # | Time | Voiceover (say this) | On screen (do this) |
|---|------|----------------------|---------------------|
| 1 | 0:00–0:05 | "AI agents do not only fail because they reason badly." | Landing hero: headline **"Stop AI agents from acting on stale state."** Hold still. |
| 2 | 0:05–0:11 | "They often fail because they act on stale state." | Slow push-in on the hero **proof card** (Dallas struck → Austin → verdict). |
| 3 | 0:11–0:18 | "Here, the customer used to live in Dallas." | Cut to the demo app, **Stale address** preset loaded. Cursor highlights the **Jan 5 · address = Dallas** fact row. |
| 4 | 0:18–0:24 | "Then the address changed to Austin." | Highlight the **Feb 10 · address = Austin** fact row. |
| 5 | 0:24–0:30 | "But the agent still created a shipment to Dallas." | Pan to the **Agent tool calls** JSON; underline `"ship_to": "Dallas"`. |
| 6 | 0:30–0:35 | "Normal logs show what happened." | Keep the raw tool-call JSON on screen (this *is* the log). |
| 7 | 0:35–0:41 | "They do not explain what became invalid." | Linger on the JSON; let it feel insufficient. Then move cursor to **Run investigation**. |
| 8 | 0:41–0:48 | "Agent Incident Forensics reconstructs the timeline," | **Click Run investigation.** Verdict + timeline render. Scroll so the timeline is visible. |
| 9 | 0:48–0:54 | "detects that Dallas expired on February 10," | Point at the struck **Dallas** card — its **stale @ use** badge and **valid → Feb 10, 2026**. Trace the amber **fault thread**. |
| 10 | 0:54–0:59 | "shows the valid state was Austin," | Point at the green **Austin · current** card, then the verdict's **valid value: Austin**. |
| 11 | 0:59–1:09 | "and generates a copyable incident report." | Click **Copy incident report**; cut to a paste into Notes/Slack showing the **SUMMARY** block. |
| 12 | 1:09–1:16 | "The engine behind it is TrueAsOf: a zero-token temporal fact ledger." | Show the **"Powered by TrueAsOf — zero-token temporal logic"** badge / the "It's a ledger, not a model" band. |
| 13 | 1:16–1:19 | "No LLM call." | Highlight the **No LLM call** pill. |
| 14 | 1:19–1:22 | "No graph database." | Highlight the **No graph database** pill. |
| 15 | 1:22–1:26 | "Just deterministic temporal logic." | Highlight **Deterministic / Reproducible** pills. |
| 16 | 1:26–1:38 | "Use it when your agent works with structured state: CRM data, support tickets, accounts, plans, addresses, workflow status." | Quickly click through presets **Closed account → Scheduled downgrade → Conflicting owner**; let each verdict flash for ~1.5s to show breadth. |
| 17 | 1:38–1:44 | "Find why the agent failed." | Return to the **verdict card** (large, human line in view). |
| 18 | 1:44–1:50 | "Before the next failure repeats." | End card: landing hero with CTA **"Try the live demo →"** and the waitlist. Hold 2s. |

---

## Production notes

- **Pacing:** trigger each click ~0.5s *after* its line, not on the word — the eye should land before the action.
- **One narrative thread:** run the whole core story on a single preset (Stale address). Only fan out to other presets at beat 16.
- **Cursor:** move slowly and deliberately; pause on the element being named. Consider a subtle cursor highlight.
- **Verdict is the hero shot:** give beats 8–10 room to breathe; this is the "aha."
- **Audio:** calm, low VO; optional sparse ambient pad. Let silence sit under the verdict reveal.
- **Captions:** burn in the VO as captions — most autoplay views are muted.
- **Lower-thirds (optional):** beat 8 "Reconstructed timeline", beat 11 "Copyable incident report", beat 12 "Engine: TrueAsOf".
- **End frame:** product name + one-line CTA + URL. Keep TrueAsOf as the *engine* credit, not the product name.

## If you need a 60-second cut
Keep beats 2, 3–5 (compressed), 8–11, 17–18. Drop 6–7, 12–16. That preserves problem → demo → report → CTA.
