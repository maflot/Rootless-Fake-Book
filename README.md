# Rootless Fake Book (`rfb`)

[![Status](https://img.shields.io/badge/status-in%20active%20development-amber)](#)
[![Python](https://img.shields.io/badge/python-3.11%2B-blue)](pyproject.toml)
[![Frontend](https://img.shields.io/badge/frontend-React%20%2B%20TypeScript-61dafb)](frontend/package.json)
[![LilyPond](https://img.shields.io/badge/engraving-LilyPond%20Cairo--SVG-brightgreen)](https://lilypond.org/)
[![Pixi](https://img.shields.io/badge/env-Pixi-yellow)](https://pixi.sh/)
[![MCP](https://img.shields.io/badge/protocol-MCP-purple)](https://modelcontextprotocol.io/)
[![License: MIT](https://img.shields.io/badge/license-MIT-green)](LICENSE)

Self-hosted, local-network digital music stand and harmony-aware jazz practice tutor powered by **LilyPond Cairo-SVG**, **FastAPI**, **React + TypeScript**, **Pixi**, and **MCP**.

> **In Active Development**
> `rfb` is in early, active development—features, configuration keys, and internal APIs may change rapidly. Bug reports, UX ideas, and pull requests are warmly welcome!

![Rootless Fake Book demo](docs/demo.gif)
*Multi-pane digital music stand, hover/drag bar selection, concise AI harmony coaching, and live `rfb-mcp` LilyPond drill generation—recorded against a worldwide public-domain jazz-waltz arrangement of Greensleeves ([static screenshot](docs/screenshot.png)).*

---

## Core Features

- **Multi-Pane Digital Music Stand:** Pin a lead sheet on the left while stepping through companion voicing sheets, inversion cycles, or global reference pages on the right—with independent scroll, `⌘+Scroll`/pinch zoom, and `Fit Page` defaults per pane.
- **LilyPond-Native (+ PDF Compatible):** Auto-discovers `\bookpart` views, keys, tempos, rehearsal marks, and `\chordmode` progressions, compiling crisp Cairo SVGs on demand with SHA-256 disk caching under `.cache/` (plus `PDF.js` rendering for standalone `.pdf` scores).
- **"Cursor-for-Sheet-Music" Section Selection:** Toggle Hover & Select mode (`S` or hold `Shift`) to highlight single bars or drag across multi-bar ranges; bounding boxes come straight from LilyPond layout geometry and slice exact `.ily` bars/voicings into tutor chat prompts.
- **LLM-Agnostic AI Music Tutor:** Works out of the box with a sandboxed read-only **`agy`** CLI baseline, **`oauthpy`**, **Ollama / LM Studio**, or any OpenAI-compatible `/v1/chat/completions` endpoint—complete with opt-in musical context (`Off` | `Chords` | `Full`) and tunable verbosity (`Brief` | `Detailed` | `Spoken`).
- **`rfb-mcp` Sheet Generation Server:** Built-in MCP server (`mcp_server`) enabling the tutor or external agents to read existing progressions and compile, self-heal, and display brand-new LilyPond voicing drills live in Pane 2 (plus one-click save to `library/`).
- **PNG → LilyPond Lead Sheet Import:** Upload, drop, or paste (`⌘V`) a lead-sheet image for multimodal transcription with an automatic bar-check compile/fix loop and side-by-side proofing (source image left, editable compiled SVG right).

---

## Quick Start (Pixi)

### Prerequisites

- **[Pixi](https://pixi.sh/)** (manages Python 3.11+, backend packages, and Node.js)
- **[GNU LilyPond](https://lilypond.org/)** (v2.24+ or v2.26+, e.g. `brew install lilypond` on macOS or `apt install lilypond` on Linux)

### Run Locally & on Your LAN

```bash
git clone https://github.com/maflot/Rootless-Fake-Book.git
cd Rootless-Fake-Book

# 1. Install Python & Node toolchains via Pixi
pixi install

# 2. Install frontend dependencies
pixi run frontend-install

# 3. Build frontend and serve stand + API on 0.0.0.0:8420
pixi run serve
```

On startup, `rfb` prints the local and LAN URLs for quick iPad/tablet access:

- `http://localhost:8420`
- `http://<your-hostname>.local:8420`
- `http://<lan-ip>:8420`

### Optional: Handwritten LilyJAZZ Engraving Fonts

`rfb` ships [`library/style/realbook-style.ily`](library/style/realbook-style.ily) and works out of the box with LilyPond's built-in notation font. If you want the classic handwritten Real Book look, clone [OpenLilyPondFonts/lilyjazz](https://github.com/OpenLilyPondFonts/lilyjazz) into `library/fonts/lilyjazz` (gitignored locally):

```bash
mkdir -p library/fonts
git clone https://github.com/OpenLilyPondFonts/lilyjazz.git library/fonts/lilyjazz
```

[`library/style/lilyjazz.ily`](library/style/lilyjazz.ily) detects `library/fonts/lilyjazz/otf/lilyjazz-20.otf` automatically and switches the SVG cache hash when present.

---

## Bring Your Own Library & Copyright Notice

**No copyrighted sheet music, transcriptions, or textbook exercises are distributed with this repository.** Only three verified public-domain / CC0 multi-view demo charts plus blank `.ily`/`.tex` starter templates are bundled under [`library/examples/`](library/examples/) so you can explore every stand, selection, and tutor feature right after cloning:

- [`library/examples/greensleeves_jazz_waltz.ily`](library/examples/greensleeves_jazz_waltz.ily) — *Greensleeves* (16th-century traditional English melody, **Public Domain worldwide**; original jazz-waltz harmony, rootless voicings, and 4-inversion cadence drill released under **CC0**).
- [`library/examples/ii_v_i_study.ily`](library/examples/ii_v_i_study.ily) — Original 16-bar `ii–V–I` Lead Sheet (`C → F → B♭`), Rootless Voicing & Practice Sheet, and 4-Inversion Cycle Drill (**CC0**).
- [`library/examples/jazz_blues_etude.ily`](library/examples/jazz_blues_etude.ily) — Original 12-bar F Jazz Blues Lead Sheet and LH Shells & Rootless Comping sheet (**CC0**).

Drop your own scores under `library/` (all user folders below are `.gitignore`d by default):

- `library/songs/<chapter>/*.ily` — Lead sheets & companion `\bookpart` views (e.g., `standards/`, etc.)
- `library/practice/*.ily` — Global voicing references & drills (pinnable into Pane 3)
- `library/annotations/<piece>.tex` — Optional LaTeX harmonic notes paired by filename stem
- `library/pdfs/*.pdf` — Plain PDF scores rendered seamlessly with `PDF.js`

You can also mirror an existing external LilyPond notes directory into `library/` with:

```bash
pixi run sync --source /path/to/your/music-notes
```

---

## Development & Tests

```bash
# Backend auto-reload + Vite HMR dev server in two terminals:
pixi run dev-backend    # FastAPI on 0.0.0.0:8420
pixi run dev-frontend   # Vite dev server on :5173 (proxies /api -> :8420)

# Run linter and full test suite (runs cleanly against bundled public demo charts):
pixi run test

# Re-record docs/demo.gif and docs/screenshot.png against public examples only:
pixi install -e demo
pixi run -e demo playwright install chromium
pixi run -e demo record-demo
```

---

## LLM Providers (`rfb.toml` & `.env`)

Configure providers in [`rfb.toml`](rfb.toml), environment variables / `.env` (see [`.env.example`](.env.example)), or live inside the UI **Settings** modal:

- **`agy` (default baseline):** Drives the local `agy` CLI in `--output-format stream-json --disable-slash-commands` mode with an isolated read-only temp `cwd` and strict MCP-only permissions.
- **`openai_compat`:** Connects to Ollama (`http://localhost:11434/v1`), LM Studio (`http://localhost:1234/v1`), vLLM, OpenAI, or any `/v1/chat/completions` endpoint.
- **`oauthpy`:** Install the optional environment (`pixi install -e oauthpy && pixi run -e oauthpy serve`), or wire a local editable checkout in [`pyproject.toml`](pyproject.toml).

---

## Connecting External MCP Clients (`rfb-mcp`)

Run the standalone `stdio` MCP server inside the project directory via:

```bash
pixi run mcp
```

When `pixi run serve` is running locally, sheets compiled externally with `render_sheet` are pushed live to the open browser stand via `/api/generated/notify` and `/api/events`.

- **Resources:** `rfb://style-guide`, `rfb://templates/{kind}` (`lead_sheet`, `voicing_sheet`, `traversal_drill`, `lh_shells`)
- **Tools:** `list_pieces`, `get_piece_source`, `render_sheet`, `patch_sheet`, `save_sheet_to_library`

Example `mcpServers` config snippet (Claude Desktop / MCP-compatible clients):

```json
{
  "mcpServers": {
    "rfb-mcp": {
      "command": "pixi",
      "args": ["run", "--manifest-path", "/path/to/Rootless-Fake-Book/pyproject.toml", "mcp"],
      "env": {
        "RFB_API_URL": "http://127.0.0.1:8420"
      }
    }
  }
}
```

### Optional LAN HTTPS Setup (for iPad Mic / Secure Contexts)

```bash
mkcert -cert-file certs/rfb.pem -key-file certs/rfb-key.pem localhost "$(hostname -s).local" <your-lan-ip>
pixi run serve --ssl-certfile certs/rfb.pem --ssl-keyfile certs/rfb-key.pem
```

---

## Roadmap

- **Hands-Free Voice-to-Text Tutor:** Plug a local STT backend (`faster-whisper` / `whisper.cpp`) or Web Speech adapter into the existing `SpeechToTextProvider` seam (`backend/rfb/voice/base.py` and `/api/voice/transcribe` stub) over LAN HTTPS.
- **Live MIDI & Audio Playback:** Real-time Web MIDI chord recognition from a digital piano for guided rootless voicing feedback, plus synthesized practice playback.
- **Deterministic Voicing Ergonomics Validator:** Automated check verifying register bounds (`C4–D5`), guide-tone smoothness, and hand-span comfort on AI-generated sheets.

---

## Credits

- **[GNU LilyPond](https://lilypond.org/)** for high-precision Cairo-SVG music engraving and layout geometry introspection.
- **[OpenLilyPondFonts — LilyJAZZ](https://github.com/OpenLilyPondFonts/lilyjazz)** (by Torsten Hämmerle and Abraham Lee) for the optional handwritten jazz notation and chord fonts supported by [`realbook-style.ily`](library/style/realbook-style.ily).
