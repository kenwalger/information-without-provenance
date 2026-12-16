# vernholt-certificate

Print-ready Vernholt Secretariat **Certificates of Attendance**: a 6 x 4 in card. The front is the joke (attendance SELF-REPORTED, verification UNKNOWN). The back is the reference card people keep: the five evidence states, the three patterns, and a QR code to the demo repository.

Requires Python 3.12 or later and [uv](https://docs.astral.sh/uv/). The fonts (Libre Caslon Text and IBM Plex Mono, both under the SIL Open Font License) are bundled, so the PDFs look the same on any machine.

## Ready-made PDFs

In `print/`:

| File | What it is |
|---|---|
| `certificate-proof.pdf` | One card, front and back, trimmed size, QR placeholder. For checking the design. |
| `certificates-hand-numbered-bleed.pdf` | One design with a blank reference number for a pen, with 0.125 in bleed, QR placeholder. |

Both still show `[DEMO REPO URL]` and a dashed QR placeholder. Generate the real set once the repository is public.

## Generating the real set

```powershell
uv sync
uv run make-certificates --count 60 --url https://github.com/YOU/YOUR-REPO --bleed --out print/certificates.pdf
```

| Option | Effect |
|---|---|
| `--count N` | N cards, numbered VS/2027/0223-001, -002, and so on |
| `--start N` | First serial number (default 1) |
| `--hand-numbered` | One design with `VS/2027/0223-____` for a pen. More Secretariat. |
| `--url URL` | Draws a real QR code and prints the address under it. Long addresses wrap to two lines. |
| `--bleed` | Adds 0.125 in of paper color on every edge. Most print shops want this. |
| `--out FILE` | Output path (default `certificates.pdf`) |

Pages alternate front, back, front, back: the order a duplex printer or print shop expects. Ask the shop to trim to 6 x 4 in.

Check the QR code with your phone before ordering.

## Tests

```powershell
uv run pytest
```
