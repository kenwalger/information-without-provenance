# Information Without Provenance Is Just Gossip

Everything for the talk at **Global AI Seattle, Tuesday, February 23, 2027**: the speaker script, the slide deck, the live demo, and the Certificate of Attendance handout.

| Folder | What's in it |
|---|---|
| `talk/` | The speaker script: timings, every demo beat, Q&A preparation, cuts, and recovery plans |
| `slides/` | The eight-slide deck as PowerPoint (with speaker notes) and as a PDF backup with fonts built in |
| `demo/` | The live demo: a Python project, four scenes plus a Q&A bonus, 17 tests |
| `certificate/` | The 6 x 4 in handout: ready-made PDFs, plus a generator for numbered cards with a real QR code |
| `fonts/` | Libre Caslon Text and IBM Plex Mono, both under the SIL Open Font License |

## Quick start (Windows, PowerShell)

Requires Python 3.12 or later and [uv](https://docs.astral.sh/uv/).

**1. Fonts.** Right-click each `.ttf` in `fonts/` and choose Install. The deck uses them; without them PowerPoint substitutes other fonts. The PDF backup doesn't need them.

**2. Demo.**

```powershell
cd demo
uv sync
uv run pytest
uv run vernholt-demo all          # press Enter to advance each beat
```

**3. Certificates.**

```powershell
cd certificate
uv sync
uv run make-certificates --count 60 --url https://github.com/YOU/YOUR-REPO --bleed --out print/certificates.pdf
```
