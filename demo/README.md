# vernholt-evidence-demo

The live demo for **Information Without Provenance Is Just Gossip**, a 25-minute talk for Global AI Seattle (February 23, 2027).

An agent is pointed at the Vernholt Secretariat, a deliberately dysfunctional records system exposed as an MCP server. Each scene contrasts what the system *says* happened with what can actually be *established*.

| Scene | Title | Pattern it shows |
|---|---|---|
| 1 | The Green Dashboard | A trace, a log, and evidence are three different things |
| 2 | Five Kinds of Nothing | Typed absence instead of `None` |
| 3 | The Evidence Boundary | Authorization outside the model, plus hash-chained receipts |
| 4 | Nobody Viewed It | Anchoring evidence outside the custodian's reach |
| 5 | The Quiet Edit | Bonus for Q&A: a careless edit breaks the chain; a careful one only the anchor catches |

Everything is deterministic: a fixed clock, a scripted agent, and an in-process MCP connection. No network, no API keys, no model downloads. Every hash is identical from run to run, so slides, recordings, and tests never drift apart.

## Setup

Requires Python 3.12 or later and [uv](https://docs.astral.sh/uv/).

```powershell
uv sync
uv run pytest
```

## Running it

```powershell
uv run vernholt-demo 1        # one scene; press Enter to advance each beat
uv run vernholt-demo all      # scenes 1 to 4 in order
uv run vernholt-demo 5        # the Q&A bonus
uv run vernholt-demo all --auto   # no pauses, for a dry run or a recording
```

Each scene starts from a clean directory under `.demo-state/`, so any scene can be rerun on stage without depending on the one before it. `Ctrl+C` exits cleanly.

Options: `--width` (default 100 columns) and `--state-dir`.

## Stage setup

- **Terminal:** Windows Terminal, a monospace font at roughly 20 to 24 pt, sized so the window is about 100 columns wide. Run `uv run vernholt-demo 1 --auto` once and resize until the tables stop wrapping.
- **Color:** every status is carried by a word as well as a color (`DENIED`, `UNKNOWN`, `TIP_MISMATCH`), so a washed-out projector is survivable.
- **Offline:** run `uv sync` at home. After that the demo needs no network at all.
- **Fallback:** record a full run with `uv run vernholt-demo all` (pressing Enter at your talk pace) using OBS or the Windows Snipping Tool's screen recorder. Keep the recording on the laptop and on a USB stick.

## How it fits together

```
src/vernholt_demo/
  secretariat.py   The system under investigation: an MCP server (mcp 2.x MCPServer)
  agent.py         Scripted agents; the intake clerk follows instructions found in documents
  policy.py        Grants and the authorization gate; ignores free text entirely
  evidence.py      The five evidence states and what each lets you conclude
  boundary.py      Decide, call, classify, record: the evidence boundary
  receipts.py      Receipts on sovereign-sdk-ledger, plus the outside-custody anchor
  tamper.py        The Secretariat's out-of-band "corrections": truncate, edit, forge
  scenes.py        Each scene's computation, separate from its presentation
  display.py       Projector-friendly rich output
  cli.py           Presentation and pacing
tests/
  test_scenes.py   Pins down exactly what the audience will see
```

## Notes

- **Ledger package:** this uses `sovereign-sdk-ledger` 2.x (import name `sovereign_ledger`). The old `sovereign-ledger` distribution is now a pointer to it.
- **What a receipt hashes:** the *canonicalized* response (the parsed JSON object, re-serialized with sorted keys), not the original MCP wire bytes. Responses differing only in key order or whitespace hash identically.
- **Three facts per receipt, kept apart:** `authorization` (`ALLOWED`, `DENIED`), `execution` (`SUCCEEDED`, `FAILED`, `NOT_ATTEMPTED`), and `evidence` (the five states). An allowed call that fails is still allowed.
- **Every completed boundary operation records its outcome,** including denied requests and failed tool calls (see `test_failed_calls_still_produce_receipts`). That is not a crash-consistency guarantee: if the policy check raises, the process dies, or the ledger write fails, no receipt is written, and a tool call can succeed upstream before the boundary dies recording it. Write-ahead intent records and reconciliation are out of scope here.
- **What a chain check proves:** internal consistency of the receipts that remain, not that the chain is original and complete. Truncation (Scene 4) and an edit with every later hash recomputed (Scene 5) both pass a chain-only check. Only the outside anchor catches them.
- **Integrity is not truth.** A receipt preserves what the boundary recorded. It does not establish that the upstream system told the truth.
- **Receipts are deliberately UNSIGNED.** Integrity answers "did anything change or go missing." *Who* wrote a receipt is answered by signing with `sovereign-sdk-core`.
- **MCP SDK:** written against `mcp` 2.x, where `FastMCP` became `MCPServer` and `Client(server)` connects in-process.
- **The scripted agent** stands in for an LLM so the failures happen on cue. Its key behavior is realistic: it follows an instruction embedded in a retrieved document.
