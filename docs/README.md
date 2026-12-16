# Media & Demo Recording (`docs/`)

- [`demo.gif`](demo.gif) — Reproducible walkthrough (`1120×665`, 10 fps) of the 3-pane stand, bar selection, AI tutor, and live `rfb-mcp` sheet generation using the public-domain *Greensleeves* showcase chart.
- [`screenshot.png`](screenshot.png) — High-resolution final frame from the walkthrough.

To regenerate both files cleanly against **only** [`library/examples/`](../library/examples/):

```bash
pixi run frontend-build
pixi install -e demo
pixi run -e demo playwright install chromium
pixi run -e demo record-demo
```
