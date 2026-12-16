"""Record a reproducible public-domain walkthrough GIF (``docs/demo.gif``) of ``rfb``."""

from __future__ import annotations

import argparse
import asyncio
import json
import os
import shutil
import socket
import subprocess
import sys
import tempfile
import threading
import time
from collections.abc import AsyncIterator
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import httpx
import uvicorn

from rfb.app import create_app
from rfb.config import load_config
from rfb.mcp_server.sheets import render_generated_sheet
from rfb.models import ProviderEntry, ProviderHealth, ProvidersResponse
from rfb.parser.lilypond import parse_lilypond_file
from rfb.renderer.lilypond_svg import LilyPondRenderer

TARGET_PIECE_ID = "examples__greensleeves_jazz_waltz"

DEMO_DRILL_TITLE = "Greensleeves — Bars 13–16 LH Shell Drill"
DEMO_DRILL_SUBTITLE = "Bud Powell 1–3 / 1–7 Shells + RH Guide-Tone Voicings"
DEMO_DRILL_LILYPOND = r"""\bookpart {
  \paper {
    system-system-spacing.basic-distance = #14
    score-markup-spacing.basic-distance = #8
  }

  \score {
    <<
      \new ChordNames \chordmode {
        a2.:m9 | b2.:9 | e2.:m9 | e2.:m6.9 |
      }

      \new PianoStaff <<
        \new Staff {
          \clef treble
          \key e \minor
          \time 3/4

          \rbMark "Bars 13–16"
          <c' e' g' b'>2.^\markup \italic "Am9 (3-5-7-9)" |
          <cis' dis' fis' a'>2.^\markup \italic "B9: smooth ↓/↑" |
          <d' fis' g' b'>2.^\markup \italic "Em9 (7-9-3-5)" |
          <cis' fis' g' b'>2.^\markup \italic "Em6/9 (D→C♯)" \bar "|."
        }

        \new Staff {
          \clef bass
          \key e \minor
          \time 3/4

          <a, g>2._\markup \italic "1–♭7" |
          <b, dis>2._\markup \italic "1–3" |
          <e, d>2._\markup \italic "1–♭7 (D♯→D)" |
          <e, cis>2._\markup \italic "1–6 (D→C♯)" \bar "|."
        }
      >>
    >>

    \layout {
      #(layout-set-staff-size 19)
      \context {
        \PianoStaff
        \override StaffGrouper.staff-staff-spacing.basic-distance = #9
        \override StaffGrouper.staff-staff-spacing.minimum-distance = #7
      }
      \context {
        \Voice
        \override TextScript.font-size = #-2
        \override TextScript.padding = #1.1
      }
    }
  }

  \markup \column {
    \vspace #0.6
    \bold "Practice Focus (Bars 13–16):"
    \fontsize #-1.1 \wordwrap-string #"• Hear the descending chromatic guide-tone line in the top voice of the LH shells: D♯3 → D3 → C♯3."
    \fontsize #-1.1 \wordwrap-string #"• Keep RH rootless voicings centered around C4–B4 with beat-1 bass roots and beat-2/3 comping."
  }
}
"""

DEMO_TUTOR_RESPONSE = (
    "**Cadence (Bars 13–16 · `Am9 → B9 → Em9 → Em6/9`)**\n\n"
    "- **Function:** `iv9 → V9 → i9 → i6/9` minor turnaround in **E minor**.\n"
    "- **Voice leading:** Move **Am9** (`C–E–G–B`) into **B9** (`C♯–D♯–F♯–A`), settle to **Em9** (`D–F♯–G–B`), then lower `D → C♯` for **Em6/9**.\n"
    "- **Shell drill:** Rendered a 1-page LH shell drill in **Pane 2** highlighting the chromatic `D♯3 → D3 → C♯3` top line."
)

CURSOR_INIT_SCRIPT = r"""
(() => {
  if (window.__rfbDemoCursorInstalled) return;
  window.__rfbDemoCursorInstalled = true;

  const install = () => {
    if (document.getElementById("rfb-demo-cursor")) return;

    const style = document.createElement("style");
    style.textContent = `
      #rfb-demo-cursor {
        position: fixed;
        top: 0;
        left: 0;
        width: 24px;
        height: 24px;
        pointer-events: none;
        z-index: 999999;
        transform: translate3d(-100px, -100px, 0);
        transition: opacity 0.15s ease;
      }
      #rfb-demo-cursor .rfb-ring {
        position: absolute;
        left: -13px;
        top: -13px;
        width: 28px;
        height: 28px;
        border-radius: 9999px;
        border: 2px solid rgba(245, 158, 11, 0.85);
        background: rgba(245, 158, 11, 0.14);
        box-shadow: 0 0 12px rgba(245, 158, 11, 0.45);
        transition: transform 0.14s ease, background 0.14s ease;
      }
      #rfb-demo-cursor.clicking .rfb-ring {
        transform: scale(0.72);
        background: rgba(245, 158, 11, 0.35);
      }
      #rfb-demo-cursor svg {
        position: absolute;
        left: -2px;
        top: -2px;
        width: 22px;
        height: 22px;
        filter: drop-shadow(0 2px 4px rgba(0, 0, 0, 0.75));
      }
    `;
    document.head.appendChild(style);

    const el = document.createElement("div");
    el.id = "rfb-demo-cursor";
    el.innerHTML = `
      <div class="rfb-ring"></div>
      <svg viewBox="0 0 24 24" fill="none" xmlns="http://www.w3.org/2000/svg">
        <path d="M4 3L11.2 20.5L13.9 13.6L20.8 10.9L4 3Z"
              fill="#f8fafc" stroke="#0f172a" stroke-width="1.8" stroke-linejoin="round"/>
      </svg>
    `;
    document.body.appendChild(el);

    const move = (x, y) => {
      el.style.transform = `translate3d(${x}px, ${y}px, 0)`;
    };
    window.addEventListener("mousemove", (e) => move(e.clientX, e.clientY), { passive: true });
    window.addEventListener("pointermove", (e) => move(e.clientX, e.clientY), { passive: true });
    window.addEventListener("mousedown", () => el.classList.add("clicking"), { passive: true });
    window.addEventListener("mouseup", () => el.classList.remove("clicking"), { passive: true });
  };

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", install, { once: true });
  } else {
    install();
  }
})();
"""


def _find_free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.bind(("127.0.0.1", 0))
        return int(sock.getsockname()[1])


def _resolve_ffmpeg() -> str:
    env_bin = Path(sys.executable).with_name("ffmpeg")
    if env_bin.is_file():
        return str(env_bin)
    found = shutil.which("ffmpeg")
    if found:
        return found
    raise RuntimeError("ffmpeg binary not found; install demo dependencies (`pixi install -e demo`).")


def _stage_public_library(rfb_root: Path, dest_lib: Path) -> None:
    """Copy ONLY public example charts, styles, templates, and optional LilyJAZZ fonts."""
    src_lib = rfb_root / "library"
    shutil.copytree(src_lib / "examples", dest_lib / "examples")
    shutil.copytree(src_lib / "style", dest_lib / "style")

    (dest_lib / "songs").mkdir(parents=True, exist_ok=True)
    for tmpl in ("_template.ily", "_voicing_page_template.ily"):
        src = src_lib / "songs" / tmpl
        if src.is_file():
            shutil.copy2(src, dest_lib / "songs" / tmpl)

    (dest_lib / "annotations").mkdir(parents=True, exist_ok=True)
    ann_tmpl = src_lib / "annotations" / "_template.tex"
    if ann_tmpl.is_file():
        shutil.copy2(ann_tmpl, dest_lib / "annotations" / "_template.tex")

    lilyjazz_src = src_lib / "fonts" / "lilyjazz"
    if lilyjazz_src.is_dir():
        (dest_lib / "fonts").mkdir(parents=True, exist_ok=True)
        os.symlink(lilyjazz_src, dest_lib / "fonts" / "lilyjazz")


def _prepare_replay_drill(cfg: Any, staging_root: Path) -> tuple[str, Path, dict[str, Any]]:
    """Pre-compile the real LilyPond Cairo-SVG drill so replay has zero dead wait time."""
    staging_cfg = cfg.model_copy(deep=True)
    staging_cfg.rfb_root = staging_root
    res = render_generated_sheet(
        staging_cfg,
        title=DEMO_DRILL_TITLE,
        subtitle=DEMO_DRILL_SUBTITLE,
        lilypond_body=DEMO_DRILL_LILYPOND,
        base_piece_id=TARGET_PIECE_ID,
        open_in_pane=2,
        chapter="practice",
        publish_event=False,
    )
    if not res.get("ok"):
        raise RuntimeError(f"Pre-compiling demo LilyPond drill failed: {res.get('errors')}")
    sheet_id = str(res["sheet_id"])
    sheet_dir = staging_cfg.generated_dir / sheet_id
    return sheet_id, sheet_dir, dict(res["sheet"])


def _install_demo_replay(
    app: Any,
    cfg: Any,
    drill_id: str,
    drill_dir: Path,
    drill_payload: dict[str, Any],
) -> None:
    """Wrap ProviderRouter so chat replays smoothly while firing real SSE + EventBus events."""
    router = app.state.provider_router
    event_bus = app.state.event_bus
    orig_status = router.get_providers_status

    async def fake_status() -> ProvidersResponse:
        real = await orig_status()
        entries: list[ProviderEntry] = []
        for entry in real.providers:
            if entry.id == "agy":
                entries.append(
                    entry.model_copy(
                        update={
                            "health": ProviderHealth(
                                available=True,
                                status="ready",
                                detail="agy CLI ready",
                            )
                        }
                    )
                )
            else:
                entries.append(entry)
        return ProvidersResponse(active_provider="agy", providers=entries)

    def fake_stream_chat(**kwargs: Any) -> tuple[str, str, AsyncIterator[str]]:
        async def _stream() -> AsyncIterator[str]:
            words = DEMO_TUTOR_RESPONSE.split(" ")
            mid = max(1, len(words) // 2)
            published = False
            for idx, word in enumerate(words):
                prefix = "" if idx == 0 else " "
                yield prefix + word
                await asyncio.sleep(0.032)
                if not published and idx >= mid:
                    published = True
                    target_dir = cfg.generated_dir / drill_id
                    cfg.generated_dir.mkdir(parents=True, exist_ok=True)
                    if target_dir.exists():
                        shutil.rmtree(target_dir)
                    shutil.copytree(drill_dir, target_dir)
                    payload = dict(drill_payload)
                    payload["created_at"] = datetime.now(UTC).isoformat()
                    (target_dir / "meta.json").write_text(
                        json.dumps(payload, indent=2), encoding="utf-8"
                    )
                    event_bus.publish("sheet_rendered", payload)

        return "agy", "demo-tutor", _stream()

    router.get_providers_status = fake_status  # type: ignore[method-assign]
    router.stream_chat = fake_stream_chat  # type: ignore[method-assign]


async def _prerender_showcase(cfg: Any) -> None:
    ily = cfg.library_dir / "examples" / "greensleeves_jazz_waltz.ily"
    parsed = parse_lilypond_file(ily, is_song=True)
    renderer = LilyPondRenderer(cfg)
    await renderer.render_piece(TARGET_PIECE_ID, ily, parsed.views)


def _start_server(app: Any, port: int) -> tuple[uvicorn.Server, threading.Thread]:
    config = uvicorn.Config(app, host="127.0.0.1", port=port, log_level="warning")
    server = uvicorn.Server(config)
    thread = threading.Thread(target=server.run, daemon=True)
    thread.start()

    deadline = time.monotonic() + 15.0
    while time.monotonic() < deadline:
        try:
            r = httpx.get(f"http://127.0.0.1:{port}/api/catalog", timeout=1.0)
            if r.status_code == 200:
                return server, thread
        except Exception:
            pass
        time.sleep(0.1)
    raise RuntimeError("Demo server did not become ready within 15 seconds.")


def _smooth_move(page: Any, cur: list[float], tx: float, ty: float, duration_s: float = 0.35) -> None:
    steps = max(8, int(duration_s / 0.018))
    sx, sy = cur[0], cur[1]
    for i in range(1, steps + 1):
        t = i / steps
        eased = t * t * (3.0 - 2.0 * t)
        nx = sx + (tx - sx) * eased
        ny = sy + (ty - sy) * eased
        page.mouse.move(nx, ny)
        time.sleep(duration_s / steps)
    cur[0], cur[1] = tx, ty


def _click_locator(page: Any, cur: list[float], locator: Any, duration_s: float = 0.35) -> None:
    box = locator.bounding_box()
    if box is None:
        raise RuntimeError(f"Target locator has no bounding box: {locator}")
    tx = box["x"] + box["width"] * 0.5
    ty = box["y"] + box["height"] * 0.5
    _smooth_move(page, cur, tx, ty, duration_s=duration_s)
    page.mouse.down()
    time.sleep(0.08)
    page.mouse.up()


def _encode_gif(
    ffmpeg_bin: str,
    video_path: Path,
    out_gif: Path,
    *,
    trim_start: float,
    fps: int,
    width: int,
    tmp_dir: Path,
    max_mb: float = 4.5,
) -> None:
    out_gif.parent.mkdir(parents=True, exist_ok=True)
    attempts = [
        (fps, width, 256),
        (max(9, fps - 2), min(width, 1120), 192),
        (8, 1040, 128),
    ]
    for idx, (cur_fps, cur_w, max_colors) in enumerate(attempts):
        palette = tmp_dir / f"palette_{idx}.png"
        ss_args = ["-ss", f"{trim_start:.3f}"] if trim_start > 0.05 else []
        subprocess.run(
            [
                ffmpeg_bin,
                "-y",
                *ss_args,
                "-i",
                str(video_path),
                "-vf",
                f"fps={cur_fps},scale={cur_w}:-1:flags=lanczos,palettegen=max_colors={max_colors}:stats_mode=diff",
                str(palette),
            ],
            check=True,
            capture_output=True,
            text=True,
        )
        subprocess.run(
            [
                ffmpeg_bin,
                "-y",
                *ss_args,
                "-i",
                str(video_path),
                "-i",
                str(palette),
                "-lavfi",
                f"fps={cur_fps},scale={cur_w}:-1:flags=lanczos [x]; [x][1:v] paletteuse=dither=bayer:bayer_scale=4:diff_mode=rectangle",
                str(out_gif),
            ],
            check=True,
            capture_output=True,
            text=True,
        )
        size_mb = out_gif.stat().st_size / (1024 * 1024)
        print(
            f"Encoded GIF ({cur_fps} fps, {cur_w}px, {max_colors} colors): {size_mb:.2f} MB -> {out_gif}"
        )
        if size_mb <= max_mb:
            return


def record_demo(
    rfb_root: Path,
    out_gif: Path,
    out_screenshot: Path,
    *,
    demo_replay: bool = True,
    fps: int = 12,
    width: int = 1200,
    keep_video: bool = False,
) -> None:
    """Launch an isolated public-library RFB stand, record the storyboard, and encode the GIF."""
    from playwright.sync_api import sync_playwright

    ffmpeg_bin = _resolve_ffmpeg()
    dist_index = rfb_root / "frontend" / "dist" / "index.html"
    if not dist_index.is_file():
        raise RuntimeError(
            "frontend/dist/index.html missing; run `pixi run frontend-build` first."
        )

    with tempfile.TemporaryDirectory(prefix="rfb-demo-") as td:
        tmp_root = Path(td)
        pub_lib = tmp_root / "library"
        _stage_public_library(rfb_root, pub_lib)
        os.symlink(rfb_root / "frontend", tmp_root / "frontend")

        cfg = load_config(rfb_root).model_copy(deep=True)
        cfg.rfb_root = tmp_root
        cfg.library.root = str(pub_lib)
        cfg.library.cache_dir = str(tmp_root / "cache")
        cfg.llm.response_style = "brief"

        asyncio.run(_prerender_showcase(cfg))
        drill_staging: tuple[str, Path, dict[str, Any]] | None = None
        if demo_replay:
            drill_staging = _prepare_replay_drill(cfg, tmp_root / "staging")

        app = create_app(cfg)
        if demo_replay and drill_staging is not None:
            _install_demo_replay(app, cfg, *drill_staging)

        port = _find_free_port()
        server, thread = _start_server(app, port)
        base_url = f"http://127.0.0.1:{port}"

        regions_resp = httpx.get(f"{base_url}/api/pieces/{TARGET_PIECE_ID}/regions", timeout=5.0)
        regions_resp.raise_for_status()
        p1_bars = [
            b
            for s in regions_resp.json()["pages"][0]["systems"]
            for b in s["bars"]
        ]
        bar_by_num = {int(b["bar"]): b for b in p1_bars}

        video_dir = tmp_root / "video"
        video_dir.mkdir()
        raw_video_path: Path | None = None

        try:
            with sync_playwright() as p:
                browser = p.chromium.launch(headless=True)
                context = browser.new_context(
                    viewport={"width": 1280, "height": 760},
                    device_scale_factor=1,
                    record_video_dir=str(video_dir),
                    record_video_size={"width": 1280, "height": 760},
                )
                context.add_init_script(CURSOR_INIT_SCRIPT)
                page = context.new_page()
                video_t0 = time.monotonic()

                page.goto(base_url, wait_until="networkidle")
                # Wait until both Pane 1 and Pane 2 LilyPond SVGs finish loading & fitting
                page.wait_for_function(
                    """() => {
                      const imgs = Array.from(document.querySelectorAll('img[alt="LilyPond musical score"]'));
                      return imgs.length >= 2 && imgs.every(img => img.complete && img.naturalWidth > 0);
                    }""",
                    timeout=20000,
                )
                time.sleep(0.45)
                trim_start = max(0.0, time.monotonic() - video_t0 - 0.15)

                cur = [640.0, 380.0]
                page.mouse.move(cur[0], cur[1])

                # Step 1 — Hold initial 3-pane split, then flip Pane 2 -> 4-Inversion Drill -> back
                time.sleep(0.85)
                next_pane2 = page.locator('[data-panel-id="pane-2"] button[title="Next view / page"]')
                prev_pane2 = page.locator('[data-panel-id="pane-2"] button[title="Previous view / page"]')
                _click_locator(page, cur, next_pane2, duration_s=0.38)
                time.sleep(1.05)
                _click_locator(page, cur, prev_pane2, duration_s=0.32)
                time.sleep(0.45)

                # Step 2 — Toggle Select mode (Crosshair), hover Bars 13 & 14, drag Bars 13 -> 16
                select_btn = page.locator('button[title*="Select bars/sections"]')
                _click_locator(page, cur, select_btn, duration_s=0.36)
                time.sleep(0.25)

                overlay1 = page.locator('[data-panel-id="pane-1"] .rfb-select-overlay')
                o_box = overlay1.bounding_box()
                if o_box is None:
                    raise RuntimeError("Pane 1 selection overlay missing.")

                def bar_center(bnum: int) -> tuple[float, float]:
                    bx, by, bw, bh = bar_by_num[bnum]["bbox"]
                    return (
                        o_box["x"] + (bx + bw * 0.5) * o_box["width"],
                        o_box["y"] + (by + bh * 0.5) * o_box["height"],
                    )

                b13x, b13y = bar_center(13)
                b14x, b14y = bar_center(14)
                b16x, b16y = bar_center(16)

                _smooth_move(page, cur, b13x, b13y, duration_s=0.40)
                time.sleep(0.55)
                _smooth_move(page, cur, b14x, b14y, duration_s=0.32)
                time.sleep(0.55)
                _smooth_move(page, cur, b13x, b13y, duration_s=0.25)

                # Drag cleanly across Bars 13..16
                page.mouse.down()
                time.sleep(0.06)
                _smooth_move(page, cur, b16x, b16y, duration_s=0.48)
                page.mouse.up()
                page.locator("div.rfb-selection-pill").wait_for(state="visible", timeout=5000)
                time.sleep(0.65)

                # Step 3 — Click "+ Chat", type concise prompt, send & watch stream + live drill in Pane 2
                plus_chat = page.locator("div.rfb-selection-pill button", has_text="+ Chat")
                _click_locator(page, cur, plus_chat, duration_s=0.32)
                time.sleep(0.25)

                chat_input = page.locator('textarea[placeholder*="Ask or generate"]')
                _click_locator(page, cur, chat_input, duration_s=0.28)
                prompt_text = "Explain this cadence & make a 1-page LH shell drill"
                page.keyboard.type(prompt_text, delay=22)
                time.sleep(0.20)

                send_btn = page.locator('button[title="Send"]')
                _click_locator(page, cur, send_btn, duration_s=0.25)

                # Wait for generated sheet to load in Pane 2 AND streaming to finish
                page.wait_for_function(
                    """() => {
                      const stop = document.querySelector('button[title="Stop"]');
                      const pane2 = document.querySelector('[data-panel-id="pane-2"]');
                      const imgs = pane2 ? Array.from(pane2.querySelectorAll('img[alt="LilyPond musical score"]')) : [];
                      const hasGen = imgs.some(i => i.complete && i.naturalWidth > 0 && i.getAttribute('src')?.includes('/api/generated/'));
                      return !stop && hasGen;
                    }""",
                    timeout=15000,
                )

                # Move cursor gently to neutral spot & save crisp hero screenshot + hold
                _smooth_move(page, cur, 1080.0, 620.0, duration_s=0.30)
                time.sleep(0.35)
                out_screenshot.parent.mkdir(parents=True, exist_ok=True)
                page.screenshot(path=str(out_screenshot))
                time.sleep(2.1)

                video = page.video
                context.close()
                browser.close()
                if video is not None:
                    raw_video_path = Path(video.path())
        finally:
            server.should_exit = True
            thread.join(timeout=5.0)

        if raw_video_path is None or not raw_video_path.is_file():
            raise RuntimeError("Playwright failed to emit a recorded WebM video.")

        if keep_video:
            shutil.copy2(raw_video_path, out_gif.with_suffix(".webm"))

        _encode_gif(
            ffmpeg_bin,
            raw_video_path,
            out_gif,
            trim_start=trim_start,
            fps=fps,
            width=width,
            tmp_dir=tmp_root,
        )


def main() -> int:
    rfb_root = Path(__file__).resolve().parents[1]
    parser = argparse.ArgumentParser(
        description="Record an automated demo GIF and screenshot for Rootless Fake Book (rfb)."
    )
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument(
        "--demo-replay",
        action="store_true",
        default=True,
        help="Deterministic fast replay using real pre-compiled LilyPond rfb-mcp output (default).",
    )
    mode.add_argument(
        "--live",
        action="store_true",
        help="Run against the live configured LLM provider instead of deterministic replay.",
    )
    parser.add_argument("--out-gif", type=Path, default=rfb_root / "docs" / "demo.gif")
    parser.add_argument("--out-screenshot", type=Path, default=rfb_root / "docs" / "screenshot.png")
    parser.add_argument("--fps", type=int, default=12)
    parser.add_argument("--width", type=int, default=1200)
    parser.add_argument("--keep-video", action="store_true")
    args = parser.parse_args()

    out_gif = args.out_gif if args.out_gif.is_absolute() else (rfb_root / args.out_gif).resolve()
    out_shot = (
        args.out_screenshot
        if args.out_screenshot.is_absolute()
        else (rfb_root / args.out_screenshot).resolve()
    )

    record_demo(
        rfb_root,
        out_gif,
        out_shot,
        demo_replay=not args.live,
        fps=args.fps,
        width=args.width,
        keep_video=args.keep_video,
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
