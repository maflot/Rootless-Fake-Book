# Rootless Fake Book (`rfb`)

[![Status](https://img.shields.io/badge/status-in%20active%20development-amber)](#)
[![Python](https://img.shields.io/badge/python-3.11%2B-blue)](pyproject.toml)
[![Frontend](https://img.shields.io/badge/frontend-React%20%2B%20TypeScript-61dafb)](frontend/package.json)
[![LilyPond](https://img.shields.io/badge/engraving-LilyPond%20Cairo--SVG-brightgreen)](https://lilypond.org/)
[![Pixi](https://img.shields.io/badge/env-Pixi-yellow)](https://pixi.sh/)
[![MCP](https://img.shields.io/badge/protocol-MCP-purple)](https://modelcontextprotocol.io/)
[![License: PolyForm Noncommercial 1.0.0](https://img.shields.io/badge/license-PolyForm%20Noncommercial%201.0.0-orange)](LICENSE)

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

## Setting Up an AI Tutor Backend

> **Zero-LLM Mode (Works Out of the Box):** The multi-pane music stand, LilyPond Cairo-SVG rendering, PDF.js viewer, and bar-hover selection work **100% locally without any AI backend configured**. Only configure a backend below if you want the AI Harmony Tutor, live `rfb-mcp` sheet generation, or PNG → LilyPond import.

### Quick Provider Comparison

| Setup | Cost & Privacy | Setup Effort | Model Capabilities Supported |
| :--- | :--- | :--- | :--- |
| **Ollama / LM Studio** (`openai_compat`) | 100% local & free, zero API keys | Install Ollama, pull model | **Chat:** Any model<br>**Sheet gen (`rfb-mcp`):** Tool-calling models (e.g., Qwen 2.5)<br>**PNG import:** Vision models (e.g., `qwen2.5vl`, `llama3.2-vision`) |
| **Cloud API via `openai_compat`** (OpenAI, OpenRouter, Gemini) | Pay-per-use API key | Fastest (paste key in `.env` or Settings) | **Chat + Sheet gen (`rfb-mcp`) + PNG import:** Strongest accuracy with frontier models (GPT-4o, Gemini, Claude) |
| **`agy` CLI** (default baseline) | Local CLI + subscription | Zero config if `agy` is on `PATH` | **Chat + Sheet gen (`rfb-mcp`) + PNG import** (auto-detected via local `agy` install) |
| **`oauthpy`** (OAuth Coding Agents) | Uses existing agent CLI auth (`claude`, `codex`, `gemini`, `agy`) | Optional `pixi install -e oauthpy` | **Chat + Sheet gen + PNG import** routed through `oauthpy.Client` |

---

### Option A — Local Models with Ollama (Recommended Free Local Setup)

1. Install [Ollama](https://ollama.com/) and pull a model (for live `rfb-mcp` drill generation, pick a tool-calling model like `qwen2.5:14b`; for PNG → LilyPond import, also pull a vision-capable model like `qwen2.5vl` or `llama3.2-vision`):

   ```bash
   ollama pull qwen2.5:14b
   # Verify Ollama's OpenAI-compatible endpoint is up:
   curl http://localhost:11434/v1/models
   ```

2. Point `rfb` at Ollama via `.env` (`cp .env.example .env`) or directly in [`rfb.toml`](rfb.toml):

   ```ini
   # .env
   RFB_ACTIVE_PROVIDER=openai_compat
   RFB_OPENAI_BASE_URL=http://localhost:11434/v1
   RFB_OPENAI_API_KEY=
   RFB_OPENAI_MODEL=qwen2.5:14b
   ```

   Or in `rfb.toml`:

   ```toml
   [llm]
   active_provider = "openai_compat"

   [llm.openai_compat]
   base_url = "http://localhost:11434/v1"
   api_key = ""
   model = "qwen2.5:14b"
   ```

   *Using **LM Studio** instead?* Enable its local server on port `1234` and change `base_url` / `RFB_OPENAI_BASE_URL` to `http://localhost:1234/v1` (leave `RFB_OPENAI_MODEL=` empty to auto-pick the currently loaded model).

---

### Option B — Cloud API (`openai_compat`: OpenAI / OpenRouter / Gemini)

1. Copy the template environment file (`.env` is `.gitignored` and never committed):

   ```bash
   cp .env.example .env
   ```

2. Uncomment or set `RFB_ACTIVE_PROVIDER=openai_compat`, `RFB_OPENAI_BASE_URL`, `RFB_OPENAI_API_KEY`, and `RFB_OPENAI_MODEL` in `.env`:

   ```ini
   # OpenAI example
   RFB_ACTIVE_PROVIDER=openai_compat
   RFB_OPENAI_BASE_URL=https://api.openai.com/v1
   RFB_OPENAI_API_KEY=your-api-key-here
   RFB_OPENAI_MODEL=gpt-4o
   ```

   Common compatible endpoints:
   - **OpenRouter:** `RFB_OPENAI_BASE_URL=https://openrouter.ai/api/v1` (e.g., `RFB_OPENAI_MODEL=anthropic/claude-sonnet-4`)
   - **Gemini (OpenAI endpoint):** `RFB_OPENAI_BASE_URL=https://generativelanguage.googleapis.com/v1beta/openai` (e.g., `RFB_OPENAI_MODEL=gemini-2.5-flash`)

   You can also switch providers, edit the base URL / API key, and pick models live in the **Settings** modal by clicking the top-right status pill (Settings saves non-secret fields to `rfb.toml`).

---

### Option C — `agy` CLI (Built-in Default)

- **Prerequisites:** `agy` installed on your `PATH` (or `~/.local/bin/agy`) and signed in locally. Verify with:

  ```bash
  agy --version
  ```

- **Zero Config:** `rfb.toml` ships with `active_provider = "agy"` and empty `model = ""` / `effort = ""` (`RFB_AGY_MODEL`, `RFB_AGY_EFFORT`), so `rfb` invokes `agy` using its own active default model unless you choose another model in Settings. (Override the binary path if needed with `RFB_AGY_BINARY` or `[llm.agy].binary`.)
- **Safety Sandbox:** `rfb` runs headless `agy --output-format stream-json --disable-slash-commands` inside an isolated read-only temp directory, strictly denies shell/file edits (`command(*)`, `write_file(*)`, `edit_file(*)`), only allows `rfb-mcp` tools (`list_pieces`, `get_piece_source`, `render_sheet`, `patch_sheet`), and never passes `--dangerously-skip-permissions` or `--yolo`.

---

### Option D — `oauthpy` (OAuth Coding Agents)

Install and start the optional `oauthpy` Pixi environment:

```bash
pixi install -e oauthpy
pixi run -e oauthpy serve
```

Then select `oauthpy` in Settings or set it in `.env` / `rfb.toml`:

```ini
RFB_ACTIVE_PROVIDER=oauthpy
RFB_OAUTHPY_AGENT=agy          # supported agents include claude, codex, gemini, agy (depending on oauthpy version)
RFB_OAUTHPY_AUTH_SOURCE=auto
RFB_OAUTHPY_MODEL=
```

*(Developing an unreleased `oauthpy` fork locally? Wire it cleanly with `pixi add --pypi "oauthpy@file:///absolute/path/to/oauthpy" --editable --feature oauthpy-local` and run `pixi run -e oauthpy-local serve`.)*

---

### Verifying Your Backend (3-Step Check)

1. Start the stand: `pixi run serve`
2. Open the UI and check the **top-right provider pill** (`● agy` / `● openai_compat` / `● oauthpy`): a **green dot** confirms the backend is reachable; click it to open **Settings** and change provider, model, or tutor verbosity (`Brief` / `Detailed` / `Spoken`).
3. Optionally inspect live provider health and discovered models from the terminal:

   ```bash
   curl http://localhost:8420/api/providers
   ```

**Troubleshooting:**
- **`Cannot reach http://localhost:11434/v1/models`:** Start Ollama (`ollama serve`) or check that `RFB_OPENAI_BASE_URL` matches your server's port (e.g., `:1234/v1` for LM Studio).
- **PNG → LilyPond import fails with an image/multimodal error:** The selected model does not accept image inputs—switch to a vision-capable model (e.g., `gpt-4o`, `gemini-2.5-flash`, `qwen2.5vl`, or `agy`) in Settings.
- **`agy CLI binary not found`:** Add `agy` to your `PATH`, place it at `~/.local/bin/agy`, set `RFB_AGY_BINARY=/path/to/agy`, or switch `active_provider` to `openai_compat` (Option A/B).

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

---

## License & Commercial Use

`rfb` is source-available under the **[PolyForm Noncommercial License 1.0.0](LICENSE)** (`PolyForm-Noncommercial-1.0.0`):

- **Free for Non-Commercial Use:** You may use, study, modify, and share this software for personal practice, research, education, non-profit organizations, and other non-commercial purposes in accordance with the [`LICENSE`](LICENSE).
- **Commercial Use:** Commercial deployments (including hosted services, paid products, or commercial studio/institutional use) require prior written permission or a separate commercial license. If you are interested in a commercial license, please reach out to `@maflot` on GitHub or open an issue on the repository.
- **Bundled Charts & Third-Party Assets:** Sample scores under [`library/examples/`](library/examples/) are Public Domain / CC0. Third-party tools and optional fonts retain their own licenses (for example, LilyJAZZ chord/text fonts under SIL OFL 1.1 and GNU LilyPond under the GPL).
