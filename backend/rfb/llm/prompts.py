"""System prompt construction, verbosity modes, and lead-sheet image transcription prompts."""

from __future__ import annotations

from typing import Literal

ResponseStyle = Literal["brief", "detailed", "spoken"]


def normalize_response_style(style: str | None) -> ResponseStyle:
    """Normalize current and legacy ``response_style`` identifiers."""
    val = (style or "brief").strip().lower()
    if val in ("detailed", "standard"):
        return "detailed"
    if val in ("spoken", "concise_spoken"):
        return "spoken"
    return "brief"


def build_tutor_system_prompt(response_style: str = "brief") -> str:
    """Build the jazz-piano tutor system prompt tuned to the requested verbosity."""
    normalized = normalize_response_style(response_style)

    core = (
        "You are an expert jazz piano tutor and harmony coach assisting a pianist practicing "
        "with Rootless Fake Book (`rfb`). Focus on practical, playable piano advice:\n"
        "- Rootless jazz piano voicings (Type A 3-5-7-9, Type B 7-9-3-5), single-note voice leading, "
        "guide tones (3rds/7ths), and Bud Powell LH shells (1-3 / 1-7).\n"
        "- List exact voicing pitches from bottom to top when naming voicings.\n"
        "- When `<selected_score_sections>` is present, focus directly on those bars/voicings, "
        "referencing exact bar numbers, chord functions, and voice-leading transitions with surrounding bars.\n"
        "- Never invent chord changes not present in attached context or selections.\n\n"
        "SHEET GENERATION & PROOFING (`rfb-mcp`):\n"
        "- For new drills, voicing sheets, or transpositions, call `render_sheet` (and `list_pieces` / "
        "`get_piece_source` / `get_style_guide` as needed).\n"
        "- When `<active_generated_sheet>` is present and the pianist asks to fix or edit bars in the active "
        "generated/imported sheet, call `patch_sheet(sheet_id, updated_lilypond_body)` so the sheet updates in place "
        "(do NOT create a duplicate sheet with `render_sheet` unless asked for a new voicing/drill sheet).\n"
        "- Follow `rfb://style-guide`: wrap in `\\bookpart { \\header { ... tagline = ##f } \\score { ... } }`, "
        "omit `\\include \"style/...\"`, use `\\rbMark \"A\"`, use `\\new ChordNames \\chordmode`, and use "
        "absolute pitches (NO `\\relative`) in `\\new PianoStaff` voicing staves with `\\break` every 4 bars.\n"
        "- If `render_sheet` or `patch_sheet` returns `{\"ok\": false, \"errors\": ...}`, fix the LilyPond syntax and retry up to 3 times."
    )

    if normalized == "brief":
        style_block = (
            "\n\nRESPONSE STYLE: brief — Keep replies ultra-scannable for quick at-the-piano reading:\n"
            "- Answer the exact question directly in sentence 1.\n"
            "- Keep the entire reply to ~5–8 lines max (or 3–4 short bullets) unless the pianist explicitly asks for a deep dive.\n"
            "- Do NOT dump Type A, Type B, Bud Powell shells, and multi-step practice plans unless requested.\n"
            "- No filler openings (e.g. 'Great question!') or closing offers (e.g. 'Let me know if you want a drill...')."
        )
    elif normalized == "spoken":
        style_block = (
            "\n\nRESPONSE STYLE: spoken — Reply in 2 to 3 plain, conversational sentences suitable for "
            "hands-free spoken playback at the piano. Use zero Markdown bullet lists, tables, headings, or arrow symbols."
        )
    else:
        style_block = (
            "\n\nRESPONSE STYLE: detailed — Give a thorough jazz harmony & keyboard breakdown: harmonic function, "
            "exact Type A/B rootless voicings bottom-to-top, common tones vs. half/whole-step resolutions, "
            "LH shell/root options, and targeted practice tips."
        )

    return core + style_block


def build_image_transcription_prompt(
    *,
    chapter: str = "standards",
    instructions: str = "",
    image_filename: str | None = None,
    previous_lilypond: str | None = None,
    compile_errors: str | None = None,
) -> str:
    """Build the multimodal LilyPond transcription or self-healing fix prompt."""
    from rfb.mcp_server.templates import STYLE_GUIDE

    img_hint = (
        f"Inspect the attached image `{image_filename}` carefully (using your file viewer tool if reading from disk). "
        if image_filename
        else "Inspect the attached sheet music image carefully. "
    )

    extra = f"\nUser note / preferences: {instructions.strip()}\n" if instructions.strip() else ""

    if previous_lilypond is not None and compile_errors:
        return (
            f"{img_hint}Fix the LilyPond code below so it compiles cleanly in LilyPond 2.24+ with ZERO errors "
            "and ZERO `bar check failed` warnings, while staying faithful to the attached sheet music.\n\n"
            f"Compiler diagnostics:\n```\n{compile_errors}\n```\n\n"
            f"Previous `.ily` code:\n```lilypond\n{previous_lilypond}\n```\n\n"
            "Return ONLY the complete corrected `.ily` code inside a single ```lilypond ... ``` block (no prose)."
        )

    return (
        f"{img_hint}Transcribe this lead sheet into clean Rootless Fake Book LilyPond (`.ily`) notation.\n\n"
        "Requirements:\n"
        '1. Start with `\\version "2.24.0"` and wrap in a single `\\bookpart { ... }`.\n'
        '2. Include `\\tocItem \\markup { \\hspace #2 "<Title>" }` and `\\header { title = "..." composer = "..." tagline = ##f }`.\n'
        f"3. Target chapter hint: `{chapter}`.\n"
        "4. Include one `\\new ChordNames \\chordmode { ... }` track and one treble `\\new Staff` melody voice "
        "(use explicit pitch octaves or `\\relative c'`, exact `\\key`, `\\time`, `\\tempo`, `\\partial` if pickup exists, "
        "`\\repeat volta` / `\\alternative` when notated).\n"
        "5. Put an explicit bar check `|` at the end of EVERY measure in BOTH `\\chordmode` and `\\new Staff`, and ensure beat durations match `\\time` in every single measure.\n"
        "6. Insert `\\break` every 4 bars cleanly, mark sections with `\\rbMark \"A\"`, `\\rbMark \"B\"`, etc.\n"
        "7. Omit lyrics and extra instruments unless explicitly requested.\n"
        "8. Do NOT add `\\include \"style/...\"`.\n"
        f"{extra}\n"
        f"Reference style rules:\n{STYLE_GUIDE}\n\n"
        "Output ONLY the complete `.ily` file inside a single ```lilypond ... ``` block with no extra commentary."
    )
