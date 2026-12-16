"""Comment-aware parser for LilyPond ``.ily`` charts and ``.tex`` practice notes."""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from rfb.models import ChordTrack, ViewInfo, VoicingMeasure

_NOTE_MAP = {
    "c": "C",
    "cis": "C♯",
    "ces": "C♭",
    "d": "D",
    "dis": "D♯",
    "des": "D♭",
    "e": "E",
    "eis": "E♯",
    "ees": "E♭",
    "es": "E♭",
    "f": "F",
    "fis": "F♯",
    "fes": "F♭",
    "g": "G",
    "gis": "G♯",
    "ges": "G♭",
    "a": "A",
    "ais": "A♯",
    "aes": "A♭",
    "as": "A♭",
    "b": "B",
    "bis": "B♯",
    "bes": "B♭",
}

_EXT_MAP = {
    "9-": "♭9",
    "9+": "♯9",
    "5-": "♭5",
    "5+": "♯5",
    "11+": "♯11",
    "13-": "♭13",
}


@dataclass
class ParsedPiece:
    """Structured result of parsing a LilyPond ``.ily`` file."""

    title: str
    subtitle: str = ""
    composer: str = ""
    key: str = ""
    time_signature: str = ""
    tempo: str = ""
    views: list[ViewInfo] = field(default_factory=list)


def _strip_comments(text: str) -> str:
    """Remove LilyPond ``%`` line comments and ``%{ ... %}`` block comments outside strings."""
    out: list[str] = []
    i = 0
    n = len(text)
    in_string = False
    while i < n:
        ch = text[i]
        if in_string:
            out.append(ch)
            if ch == "\\" and i + 1 < n:
                out.append(text[i + 1])
                i += 2
                continue
            if ch == '"':
                in_string = False
            i += 1
            continue

        if ch == '"':
            in_string = True
            out.append(ch)
            i += 1
            continue

        if text.startswith("%{", i):
            end = text.find("%}", i + 2)
            if end == -1:
                break
            newlines = text[i : end + 2].count("\n")
            out.append("\n" * newlines)
            i = end + 2
            continue

        if ch == "%":
            end = text.find("\n", i)
            if end == -1:
                break
            out.append("\n")
            i = end + 1
            continue

        out.append(ch)
        i += 1
    return "".join(out)


def _find_matching_brace(text: str, open_idx: int) -> int:
    """Return index of the ``}`` matching ``{`` at ``open_idx``, ignoring strings/comments."""
    depth = 0
    i = open_idx
    n = len(text)
    in_string = False
    while i < n:
        ch = text[i]
        if in_string:
            if ch == "\\" and i + 1 < n:
                i += 2
                continue
            if ch == '"':
                in_string = False
            i += 1
            continue

        if ch == '"':
            in_string = True
        elif text.startswith("%{", i):
            end = text.find("%}", i + 2)
            if end == -1:
                return n - 1
            i = end + 2
            continue
        elif ch == "%":
            end = text.find("\n", i)
            if end == -1:
                return n - 1
            i = end + 1
            continue
        elif ch == "{":
            depth += 1
        elif ch == "}":
            depth -= 1
            if depth == 0:
                return i
        i += 1
    return n - 1


def _extract_command_blocks(text: str, command: str) -> list[tuple[int, int, str]]:
    """Find ``<command> { ... }`` blocks outside comments/strings.

    Returns tuples of ``(start_idx, end_idx, body_text)``.
    """
    blocks: list[tuple[int, int, str]] = []
    i = 0
    n = len(text)
    in_string = False
    cmd_len = len(command)

    while i < n:
        ch = text[i]
        if in_string:
            if ch == "\\" and i + 1 < n:
                i += 2
                continue
            if ch == '"':
                in_string = False
            i += 1
            continue
        if ch == '"':
            in_string = True
            i += 1
            continue
        if text.startswith("%{", i):
            end = text.find("%}", i + 2)
            i = n if end == -1 else end + 2
            continue
        if ch == "%":
            end = text.find("\n", i)
            i = n if end == -1 else end + 1
            continue

        if text.startswith(command, i):
            prev_ok = i == 0 or not (text[i - 1].isalnum() or text[i - 1] == "_")
            next_pos = i + cmd_len
            next_ok = next_pos < n and not (text[next_pos].isalnum() or text[next_pos] == "_")
            if prev_ok and next_ok:
                j = next_pos
                while j < n and text[j].isspace():
                    j += 1
                if j < n and text[j] == "{":
                    close_idx = _find_matching_brace(text, j)
                    blocks.append((i, close_idx + 1, text[j + 1 : close_idx]))
                    i = close_idx + 1
                    continue
        i += 1

    return blocks


def _format_pitch(raw_pitch: str, *, include_octave: bool = False) -> str:
    """Convert a LilyPond pitch token like ``bes'`` or ``ees,`` to readable form."""
    m = re.match(r"^([a-g](?:es|is|s)?)([',]*)$", raw_pitch.strip().lower())
    if not m:
        return raw_pitch
    base = _NOTE_MAP.get(m.group(1), m.group(1).upper())
    if not include_octave:
        return base
    oct_marks = m.group(2)
    # In LilyPond absolute mode, c = C3, c' = C4 (middle C), c'' = C5, c, = C2
    octave = 3 + oct_marks.count("'") - oct_marks.count(",")
    return f"{base}{octave}"


def _format_chord_token(token: str) -> str:
    """Convert a LilyPond ``\\chordmode`` token like ``g2:m7.5-`` to ``Gm7♭5``."""
    m = re.match(
        r"^([a-g](?:es|is|s)?)(?:\d+\.*(?:\*\d+)?)?(?::([^\s/|]+))?(?:/([a-g](?:es|is|s)?))?$",
        token.strip().lower(),
    )
    if not m:
        return token
    root = _format_pitch(m.group(1))
    qual_raw = m.group(2) or ""
    bass_raw = m.group(3)

    qual = ""
    if qual_raw:
        parts = qual_raw.split(".")
        head = parts[0]
        rest = parts[1:]

        if head == "m" and rest:
            # Handle m6.9 -> m6/9, m7.5- -> m7♭5
            if rest[0] == "6" or rest[0].startswith("6"):
                head = "m6"
                rest = rest[1:]
        if head == "6" and rest == ["9"]:
            qual = "6/9"
            rest = []
        elif head == "m6" and rest == ["9"]:
            qual = "m6/9"
            rest = []
        elif head == "dim7":
            qual = "°7"
        elif head == "dim":
            qual = "°"
        elif head == "aug":
            qual = "+"
        elif head == "7sus4":
            qual = "7sus4"
        elif head == "9sus4":
            qual = "9sus4"
        elif head == "m7" and rest == ["5-"]:
            qual = "m7♭5"
            rest = []
        else:
            qual = head

        for ext in rest:
            qual += _EXT_MAP.get(ext, ext)

    bass = f"/{_format_pitch(bass_raw)}" if bass_raw else ""
    return f"{root}{qual}{bass}"


def _parse_header(bookpart_clean: str) -> dict[str, str]:
    headers = _extract_command_blocks(bookpart_clean, "\\header")
    result: dict[str, str] = {}
    for _, _, body in headers:
        for key in ("title", "subtitle", "composer", "arranger"):
            m = re.search(rf'\b{key}\s*=\s*"((?:[^"\\]|\\.)*)"', body)
            if m:
                result[key] = m.group(1).replace('\\"', '"')
    return result


def _parse_key_time_tempo(bookpart_clean: str) -> tuple[str, str, str]:
    key_str = ""
    m_key = re.search(r"\\key\s+([a-g](?:es|is|s)?)\s+\\([a-zA-Z]+)", bookpart_clean)
    if m_key:
        pitch = _format_pitch(m_key.group(1))
        mode = m_key.group(2).capitalize()
        key_str = f"{pitch} {mode}"

    time_str = ""
    m_time = re.search(r"\\time\s+(\d+/\d+)", bookpart_clean)
    if m_time:
        time_str = m_time.group(1)

    tempo_str = ""
    m_tempo = re.search(
        r'\\tempo\s+(?:"((?:[^"\\]|\\.)*)"\s*)?(?:(\d+\.?)\s*=\s*(\d+))?',
        bookpart_clean,
    )
    if m_tempo:
        label = (m_tempo.group(1) or "").replace('\\"', '"').strip()
        beat = m_tempo.group(2)
        bpm = m_tempo.group(3)
        if label and bpm:
            tempo_str = f"{label} (♩ = {bpm})"
        elif label:
            tempo_str = label
        elif bpm:
            tempo_str = f"♩ = {bpm}" if beat in ("4", None) else f"{beat} = {bpm}"

    return key_str, time_str, tempo_str


def _parse_chord_section_lines(raw_chordmode_body: str) -> list[dict[str, object]]:
    """Parse bars and section headers from a raw ``\\chordmode { ... }`` body."""
    sections: list[dict[str, object]] = []
    current_label = "Main"
    current_bars: list[str] = []
    pending_tags: list[str] = []

    def flush_section() -> None:
        nonlocal current_bars
        if current_bars:
            sections.append({"section": current_label, "bars": current_bars})
            current_bars = []

    # Process line-by-line preserving section comments while normalizing repeat markers.
    for raw_line in raw_chordmode_body.splitlines():
        stripped = raw_line.strip()
        if not stripped:
            continue
        if stripped.startswith("%"):
            comment_text = stripped.lstrip("%").strip(" -").strip()
            if comment_text and not comment_text.lower().startswith("top line"):
                # Heuristic: treat descriptive section/system comments as section headings.
                if re.search(
                    r"(section|bridge|verse|chorus|intro|outro|system|chain|order|drill|a1|a2|a3|\b[abc]\b)",
                    comment_text,
                    re.IGNORECASE,
                ):
                    flush_section()
                    current_label = comment_text
            continue

        # Strip inline comment
        code_part = stripped.split("%", 1)[0].strip()
        if not code_part:
            continue

        # Skip LilyPond block braces and structural keywords
        code_part = re.sub(r"\\repeat\s+volta\s+\d+\s*\{", " [Repeat] ", code_part)
        code_part = re.sub(r"\\alternative\s*\{", " [Ending] ", code_part)
        code_part = re.sub(r"\\partial\s+\d+\.?\s*(?:s\d+\.*)?", "", code_part)
        code_part = code_part.replace("{", " ").replace("}", " ")

        for bar_raw in code_part.split("|"):
            bar_raw = bar_raw.strip()
            if not bar_raw:
                continue
            tokens = bar_raw.split()
            bar_chords: list[str] = []
            has_spacer = False
            i = 0
            while i < len(tokens):
                tok = tokens[i]
                if tok in ("[Repeat]", "[Ending]"):
                    pending_tags.append(tok)
                    i += 1
                    continue
                if tok == "\\parenthesize" and i + 1 < len(tokens):
                    nxt = tokens[i + 1]
                    if not re.match(r"^[sr](?:\d|\*|$)", nxt):
                        bar_chords.append(f"({_format_chord_token(nxt)})")
                    i += 2
                    continue
                if re.match(r"^[sr](?:\d+\.*(?:\*\d+)?)?$", tok):
                    if re.match(r"^s\d+\.*$", tok):
                        has_spacer = True
                    i += 1
                    continue
                if re.match(r"^[a-g]", tok.lower()):
                    bar_chords.append(_format_chord_token(tok))
                i += 1

            if bar_chords:
                prefix = f"{' '.join(pending_tags)} " if pending_tags else ""
                pending_tags.clear()
                current_bars.append(prefix + " ".join(bar_chords))
            elif has_spacer:
                prefix = f"{' '.join(pending_tags)} " if pending_tags else ""
                pending_tags.clear()
                current_bars.append(prefix + "%")

    flush_section()
    return sections


def _parse_chord_tracks(bookpart_raw: str) -> list[ChordTrack]:
    """Extract all ``\\chordmode`` blocks in a ``\\bookpart``."""
    tracks: list[ChordTrack] = []
    # Find \chordmode blocks in raw text so we keep % section comments
    blocks = _extract_command_blocks(bookpart_raw, "\\chordmode")
    for idx, (start_idx, _, body) in enumerate(blocks):
        prefix = bookpart_raw[max(0, start_idx - 220) : start_idx]
        is_alt = "\\with" in prefix or "alternate" in prefix.lower() or "reharm" in prefix.lower()
        if is_alt and "reharm" in prefix.lower():
            label = "Jazz Reharmonization"
        elif is_alt:
            label = "Alternate Changes"
        elif len(blocks) > 1 and idx == 0:
            label = "Alternate / Top Changes"
        else:
            label = "Main Changes"

        sections = _parse_chord_section_lines(body)
        if sections:
            tracks.append(ChordTrack(label=label, is_alternate=is_alt, sections=sections))
    return tracks


def _parse_rehearsal_marks(bookpart_clean: str) -> list[str]:
    marks: list[str] = []
    for m in re.finditer(r'\\rbMark\s+"((?:[^"\\]|\\.)*)"', bookpart_clean):
        val = m.group(1).replace('\\"', '"').strip()
        if val and val not in marks:
            marks.append(val)
    return marks


def _parse_voicings(bookpart_clean: str) -> list[VoicingMeasure]:
    """Extract notated chord stacks ``<...>`` and inline voice-leading ``\\markup`` cues."""
    voicings: list[VoicingMeasure] = []
    # Scan \new Staff blocks that contain chord stacks <...> (and are not \relative melody-only staves)
    staff_matches = list(re.finditer(r"\\new\s+Staff\b", bookpart_clean))
    for sm in staff_matches:
        brace_pos = bookpart_clean.find("{", sm.end())
        if brace_pos == -1:
            continue
        header_between = bookpart_clean[sm.end() : brace_pos]
        if "\\relative" in header_between:
            continue
        close_pos = _find_matching_brace(bookpart_clean, brace_pos)
        staff_body = bookpart_clean[brace_pos + 1 : close_pos]
        if "<" not in staff_body:
            continue

        # Walk through tokens finding \rbMark and <chord> + optional ^/_ \markup "..."
        current_section = ""
        pattern = re.compile(
            r'\\rbMark\s+"((?:[^"\\]|\\.)*)"'
            r"|<([^<>]+)>\d*\.*"
            r'(?:\s*~?\s*[\^_]\\markup\s*(?:\\italic\s*"((?:[^"\\]|\\.)*)"|\{\s*\\italic\s*"((?:[^"\\]|\\.)*)"\s*\}))?'
        )
        for m in pattern.finditer(staff_body):
            if m.group(1) is not None:
                current_section = m.group(1).replace('\\"', '"').strip()
                continue
            raw_notes = m.group(2).split()
            formatted_notes = "-".join(_format_pitch(p, include_octave=True) for p in raw_notes)
            cue = (m.group(3) or m.group(4) or "").replace('\\"', '"').strip()
            voicings.append(
                VoicingMeasure(
                    section=current_section,
                    notes=formatted_notes,
                    cue=cue,
                )
            )
    return voicings


def _parse_practice_notes(bookpart_clean: str) -> list[str]:
    """Extract bottom-of-page ``\\markup \\column { ... }`` notes outside ``\\score``."""
    # Remove \score { ... } blocks first so we only read page-level markup notes
    cleaned = bookpart_clean
    for start, end, _ in reversed(_extract_command_blocks(cleaned, "\\score")):
        cleaned = cleaned[:start] + cleaned[end:]

    notes: list[str] = []
    for m_hdr in re.finditer(r"\\markup(?:\s+\\[a-zA-Z-]+)*\s*\{", cleaned):
        brace_pos = m_hdr.end() - 1
        close_pos = _find_matching_brace(cleaned, brace_pos)
        body = cleaned[brace_pos + 1 : close_pos]
        for m in re.finditer(r'(?:#"((?:[^"\\]|\\.)*)"|"((?:[^"\\]|\\.)*)")', body):
            txt = (m.group(1) or m.group(2) or "").replace('\\"', '"').strip()
            if txt:
                notes.append(txt)
    return notes


def _compute_short_title(view_title: str, view_idx: int, is_song: bool) -> str:
    if " — " in view_title:
        return view_title.split(" — ", 1)[1].strip()
    if " - " in view_title:
        return view_title.split(" - ", 1)[1].strip()
    if is_song and view_idx == 0:
        return "Lead Sheet"
    return view_title or f"Page {view_idx + 1}"


def parse_lilypond_file(path: Path, *, is_song: bool = True) -> ParsedPiece:
    """Parse a LilyPond ``.ily`` file into metadata, views, chords, voicings, and notes."""
    raw = path.read_text(encoding="utf-8")
    clean = _strip_comments(raw)
    raw_bookparts = _extract_command_blocks(raw, "\\bookpart")
    clean_bookparts = _extract_command_blocks(clean, "\\bookpart")

    if not clean_bookparts:
        clean_bookparts = [(0, len(clean), clean)]
        raw_bookparts = [(0, len(raw), raw)]

    views: list[ViewInfo] = []
    piece_title = ""
    piece_subtitle = ""
    piece_composer = ""
    piece_key = ""
    piece_time = ""
    piece_tempo = ""

    for idx, ((_, _, bp_clean), (_, _, bp_raw)) in enumerate(
        zip(clean_bookparts, raw_bookparts, strict=False)
    ):
        hdr = _parse_header(bp_clean)
        key_str, time_str, tempo_str = _parse_key_time_tempo(bp_clean)
        title = hdr.get("title") or path.stem.replace("_", " ").title()
        subtitle = hdr.get("subtitle", "")
        composer = hdr.get("composer", "")

        if idx == 0:
            piece_title = title
            piece_subtitle = subtitle
            piece_composer = composer
        if not piece_key and key_str:
            piece_key = key_str
        if not piece_time and time_str:
            piece_time = time_str
        if not piece_tempo and tempo_str:
            piece_tempo = tempo_str

        estimated_pages = 1 + len(re.findall(r"\\pageBreak\b", bp_clean))
        views.append(
            ViewInfo(
                index=idx,
                title=title,
                short_title=_compute_short_title(title, idx, is_song=is_song),
                subtitle=subtitle,
                composer=composer,
                key=key_str or piece_key,
                time_signature=time_str or piece_time,
                tempo=tempo_str or piece_tempo,
                rehearsal_marks=_parse_rehearsal_marks(bp_clean),
                chord_tracks=_parse_chord_tracks(bp_raw),
                voicings=_parse_voicings(bp_clean),
                practice_notes=_parse_practice_notes(bp_clean),
                estimated_pages=estimated_pages,
            )
        )

    if not piece_title:
        piece_title = path.stem.replace("_", " ").title()

    return ParsedPiece(
        title=piece_title,
        subtitle=piece_subtitle,
        composer=piece_composer,
        key=piece_key,
        time_signature=piece_time,
        tempo=piece_tempo,
        views=views,
    )


def parse_tex_annotation(path: Path) -> str:
    """Convert an optional ``annotations/<piece>.tex`` guide into readable plain/Markdown text."""
    if not path.is_file():
        return ""
    text = path.read_text(encoding="utf-8")

    replacements = [
        (r"$\sharp$", "♯"),
        (r"\sharp", "♯"),
        (r"$\flat$", "♭"),
        (r"\flat", "♭"),
        (r"$\to$", "→"),
        (r"\to", "→"),
        (r"$\triangle$", "Δ"),
        (r"\triangle", "Δ"),
        (r"$^\circ$", "°"),
        (r"^\circ", "°"),
        (r"\quad$\cdot$\quad", " · "),
        (r"\quad", " "),
        (r"---", "—"),
        (r"--", "–"),
        (r"\&", "&"),
    ]
    for old, new in replacements:
        text = text.replace(old, new)

    # Unwrap simple formatting commands
    for cmd in ("textbf", "textit", "texttt", "emph", "LARGE", "large", "small", "normalsize"):
        text = re.sub(rf"\\{cmd}\{{([^{{}}]*)\}}", r"\1", text)

    # Strip layout boilerplate
    text = re.sub(r"\\begin\{tabularx\}\{[^}]*\}\{[^}]*\}", "", text)
    text = re.sub(r"\\begin\{(?:center|enumerate)\}", "", text)
    text = re.sub(r"\\end\{(?:center|tabularx|enumerate)\}", "", text)
    text = re.sub(
        r"\\(?:clearpage|begingroup|endgroup|noindent|toprule|midrule|bottomrule|bfseries|itshape|footnotesize|small|normalsize)\b",
        "",
        text,
    )
    text = re.sub(r"\\(?:vspace|renewcommand|arraystretch|fbox|parbox)\b[^\n]*", "", text)
    text = re.sub(r"\\item\b", "- ", text)
    text = text.replace(r"\\", "\n")
    text = text.replace("$", "")
    text = re.sub(r"\{\s*([^{}]+?)\s*\}", r"\1", text)

    lines: list[str] = []
    for line in text.splitlines():
        cleaned = " ".join(line.split())
        if cleaned:
            cleaned = cleaned.replace(" & ", " | ")
            lines.append(cleaned)
    return "\n".join(lines)


_OPENING_ONLY_BARS = {".|:", "[|:", "[|", ""}


def _consume_quoted_string(text: str, quote_idx: int) -> tuple[str, int]:
    """Read a LilyPond ``"..."`` string starting at ``quote_idx``."""
    out: list[str] = []
    i = quote_idx + 1
    n = len(text)
    while i < n:
        ch = text[i]
        if ch == "\\" and i + 1 < n:
            out.append(text[i + 1])
            i += 2
            continue
        if ch == '"':
            return "".join(out), i + 1
        out.append(ch)
        i += 1
    return "".join(out), n


def _skip_ws_and_scheme(text: str, pos: int) -> int:
    n = len(text)
    while pos < n and text[pos].isspace():
        pos += 1
    return pos


def _consume_scheme_atom(text: str, pos: int) -> int:
    """Skip a ``#...`` Scheme expression (e.g. ``#2``, ``#'italic``, ``#(list ...)``)."""
    n = len(text)
    if pos >= n or text[pos] != "#":
        return pos
    pos += 1
    if pos < n and text[pos] == "'":
        pos += 1
    if pos < n and text[pos] == '"':
        _, nxt = _consume_quoted_string(text, pos)
        return nxt
    if pos < n and text[pos] == "(":
        depth = 0
        in_str = False
        while pos < n:
            ch = text[pos]
            if in_str:
                if ch == "\\" and pos + 1 < n:
                    pos += 2
                    continue
                if ch == '"':
                    in_str = False
            elif ch == '"':
                in_str = True
            elif ch == "(":
                depth += 1
            elif ch == ")":
                depth -= 1
                if depth == 0:
                    return pos + 1
            pos += 1
        return n
    while pos < n and not text[pos].isspace() and text[pos] not in "{}|":
        pos += 1
    return pos


def _consume_markup_expr(text: str, pos: int) -> tuple[list[str], int]:
    """Consume text following ``\\markup`` and return quoted labels inside it."""
    n = len(text)
    pos = _skip_ws_and_scheme(text, pos)
    while pos < n:
        if text[pos] == '"':
            txt, nxt = _consume_quoted_string(text, pos)
            return ([txt.strip()] if txt.strip() else []), nxt
        if text.startswith('#"', pos):
            txt, nxt = _consume_quoted_string(text, pos + 1)
            return ([txt.strip()] if txt.strip() else []), nxt
        if text[pos] == "{":
            close = _find_matching_brace(text, pos)
            body = text[pos + 1 : close]
            found: list[str] = []
            for m in re.finditer(r'(?:#"((?:[^"\\]|\\.)*)"|"((?:[^"\\]|\\.)*)")', body):
                val = (m.group(1) or m.group(2) or "").replace('\\"', '"').strip()
                if val:
                    found.append(val)
            return found, close + 1
        if text[pos] == "#":
            pos = _consume_scheme_atom(text, pos)
            pos = _skip_ws_and_scheme(text, pos)
            continue
        if text[pos] == "\\":
            m_cmd = re.match(r"\\[a-zA-Z-]+", text[pos:])
            if m_cmd:
                pos += m_cmd.end()
                pos = _skip_ws_and_scheme(text, pos)
                continue
        break
    return [], pos


def _duration_beats(dur_str: str) -> float:
    m = re.match(r"^(\d+)(\.*)$", dur_str.strip())
    if not m:
        return 0.0
    denom = int(m.group(1))
    if denom <= 0:
        return 0.0
    base = 1.0 / denom
    dots = len(m.group(2))
    total = base
    add = base * 0.5
    for _ in range(dots):
        total += add
        add *= 0.5
    return total


def _read_word_token(text: str, pos: int) -> tuple[str, int]:
    n = len(text)
    end = pos
    while end < n and not text[end].isspace() and text[end] not in '{}|"^_~<>':
        end += 1
    return text[pos:end], end


def _split_stream_into_bars(
    body_clean: str,
    *,
    is_chordmode: bool = False,
    include_octave: bool = True,
) -> dict[int, dict[str, Any]]:
    """Parse a comment-stripped ``\\chordmode`` or ``\\new Staff`` stream bar-by-bar."""
    bars: dict[int, dict[str, Any]] = {}
    bar_num = 1
    current_section = ""
    pending_section_change: str | None = None
    partial_remaining: float | None = None
    skip_next_pipe = False
    pending_parenthesize = False
    pending_alt_wrap = False
    brace_stack: list[str] = []

    cur_items: list[str] = []
    cur_cues: list[str] = []
    has_spacer_only = False
    has_rest = False
    last_chord = ""

    def flush_bar(*, advance: bool = True) -> None:
        nonlocal bar_num, cur_items, cur_cues, has_spacer_only, has_rest
        nonlocal pending_section_change, pending_parenthesize, last_chord

        has_any = bool(cur_items or cur_cues or has_spacer_only or has_rest)
        if not has_any:
            pending_parenthesize = False
            if advance and bar_num >= 1:
                bar_num += 1
            return

        sec_for_bar = pending_section_change if pending_section_change is not None else current_section
        pending_section_change = None

        if is_chordmode:
            if cur_items:
                text = " ".join(cur_items)
                hover = " → ".join(c.strip("()") for c in cur_items)
                last_chord = cur_items[-1].strip("()")
            else:
                text = f"% ({last_chord})" if last_chord else "%"
                hover = f"({last_chord})" if last_chord else ""
        else:
            if cur_items:
                text = " ".join(cur_items)
            elif has_rest:
                text = "rest"
            else:
                text = "%"
            hover = ""

        bars[bar_num] = {
            "bar": bar_num,
            "section": sec_for_bar,
            "text": text,
            "hover": hover,
            "cues": list(cur_cues),
        }
        cur_items = []
        cur_cues = []
        has_spacer_only = False
        has_rest = False
        pending_parenthesize = False
        if advance:
            bar_num += 1

    def consume_partial_duration(dur_text: str) -> None:
        nonlocal partial_remaining, skip_next_pipe
        if bar_num != 0 or partial_remaining is None or not dur_text:
            return
        beats = _duration_beats(dur_text)
        if beats <= 0:
            return
        partial_remaining -= beats
        if partial_remaining <= 1e-6:
            partial_remaining = None
            flush_bar(advance=True)
            skip_next_pipe = True

    i = 0
    n = len(body_clean)
    while i < n:
        ch = body_clean[i]
        if ch.isspace():
            i += 1
            continue

        if ch in "~()[],^_":
            if ch in "^_" and i + 1 < n and body_clean[i + 1] in "-+.!>^_":
                i += 2
                continue
            i += 1
            continue

        if ch == "|":
            if skip_next_pipe and not (cur_items or cur_cues or has_spacer_only or has_rest):
                skip_next_pipe = False
                i += 1
                continue
            skip_next_pipe = False
            flush_bar(advance=True)
            i += 1
            continue

        if ch == "{":
            if pending_alt_wrap:
                brace_stack.append("alt_wrap")
                pending_alt_wrap = False
            elif brace_stack and brace_stack[-1] == "alt_wrap":
                brace_stack.append("alt_branch")
            else:
                brace_stack.append("other")
            i += 1
            continue

        if ch == "}":
            kind = brace_stack.pop() if brace_stack else "other"
            if kind == "alt_branch" and (cur_items or cur_cues or has_spacer_only or has_rest):
                flush_bar(advance=True)
            i += 1
            continue

        if ch == '"':
            _, i = _consume_quoted_string(body_clean, i)
            continue

        if ch == "#":
            i = _consume_scheme_atom(body_clean, i)
            continue

        if ch == "<":
            close = body_clean.find(">", i + 1)
            if close == -1:
                i += 1
                continue
            inner = body_clean[i + 1 : close]
            pitches = [
                _format_pitch(tok, include_octave=include_octave)
                for tok in inner.split()
                if re.match(r"^[a-g]", tok.lower())
            ]
            i = close + 1
            dur_m = re.match(r"^(\d+\.*)", body_clean[i:])
            dur_str = dur_m.group(1) if dur_m else ""
            if dur_str:
                i += len(dur_str)
            if pitches:
                skip_next_pipe = False
                cur_items.append("-".join(pitches))
            consume_partial_duration(dur_str)
            continue

        if ch == "\\":
            m_cmd = re.match(r"^\\([a-zA-Z-]+)", body_clean[i:])
            if not m_cmd:
                i += 1
                continue
            cmd = m_cmd.group(1)
            i += m_cmd.end()
            i = _skip_ws_and_scheme(body_clean, i)

            if cmd == "partial":
                tok, nxt = _read_word_token(body_clean, i)
                dur_val = _duration_beats(tok)
                if dur_val > 0:
                    bar_num = 0
                    partial_remaining = dur_val
                    skip_next_pipe = False
                    i = nxt
                continue

            if cmd in ("rbMark", "mark", "sectionLabel"):
                if bar_num == 0 and (cur_items or has_spacer_only or has_rest):
                    flush_bar(advance=True)
                if body_clean.startswith("\\default", i):
                    i += len("\\default")
                else:
                    txts, i = _consume_markup_expr(body_clean, i)
                    if txts:
                        current_section = " ".join(txts).strip()
                        pending_section_change = current_section
                continue

            if cmd == "bar":
                if i < n and body_clean[i] == '"':
                    glyph, i = _consume_quoted_string(body_clean, i)
                    if glyph not in _OPENING_ONLY_BARS and (
                        cur_items or cur_cues or has_spacer_only or has_rest
                    ):
                        flush_bar(advance=True)
                continue

            if cmd == "markup":
                txts, i = _consume_markup_expr(body_clean, i)
                if txts:
                    skip_next_pipe = False
                    cue = " ".join(txts).strip()
                    cur_cues.append(cue)
                    if cur_items:
                        cur_items[-1] = f"{cur_items[-1]} [{cue}]"
                continue

            if cmd == "parenthesize":
                pending_parenthesize = True
                continue

            if cmd == "alternative":
                pending_alt_wrap = True
                continue

            if cmd == "repeat":
                _, i = _read_word_token(body_clean, i)
                i = _skip_ws_and_scheme(body_clean, i)
                _, i = _read_word_token(body_clean, i)
                continue

            if cmd in ("tuplet", "times", "clef"):
                if i < n and body_clean[i] == '"':
                    _, i = _consume_quoted_string(body_clean, i)
                else:
                    _, i = _read_word_token(body_clean, i)
                continue

            if cmd == "key":
                _, i = _read_word_token(body_clean, i)
                i = _skip_ws_and_scheme(body_clean, i)
                if body_clean[i : i + 1] == "\\":
                    _, i = _read_word_token(body_clean, i)
                continue

            if cmd == "time":
                _, i = _read_word_token(body_clean, i)
                continue

            if cmd == "tempo":
                if i < n and body_clean[i] == '"':
                    _, i = _consume_quoted_string(body_clean, i)
                    i = _skip_ws_and_scheme(body_clean, i)
                if re.match(r"^\d+\.*\s*=\s*\d+", body_clean[i:]):
                    m_bpm = re.match(r"^\d+\.*\s*=\s*\d+", body_clean[i:])
                    if m_bpm:
                        i += m_bpm.end()
                continue

            if cmd in ("override", "set"):
                while i < n and body_clean[i] != "\n" and body_clean[i] != "|":
                    if body_clean[i] == '"':
                        _, i = _consume_quoted_string(body_clean, i)
                    elif body_clean[i] == "#":
                        i = _consume_scheme_atom(body_clean, i)
                    elif body_clean[i] == "}":
                        break
                    else:
                        i += 1
                continue

            continue

        tok, nxt = _read_word_token(body_clean, i)
        i = nxt
        if not tok:
            i += 1
            continue

        # Multi-measure rest/spacer e.g. s1*6, R1*4, s2.*2
        m_mult = re.match(r"^([srR])(\d+\.*)\*(\d+)$", tok)
        if m_mult:
            skip_next_pipe = False
            mult = max(1, int(m_mult.group(3)))
            is_rest_tok = m_mult.group(1) in ("r", "R")
            for _ in range(mult):
                if is_rest_tok:
                    has_rest = True
                else:
                    has_spacer_only = True
                flush_bar(advance=True)
            skip_next_pipe = True
            continue

        # Single spacer/rest e.g. s1, r4, r2.
        m_rest = re.match(r"^([srR])(\d+\.*)?$", tok)
        if m_rest:
            skip_next_pipe = False
            if m_rest.group(1) in ("r", "R"):
                has_rest = True
            else:
                has_spacer_only = True
            consume_partial_duration(m_rest.group(2) or "")
            continue

        if is_chordmode and re.match(r"^[a-g]", tok.lower()):
            skip_next_pipe = False
            formatted = _format_chord_token(tok)
            if pending_parenthesize:
                formatted = f"({formatted})"
                pending_parenthesize = False
            cur_items.append(formatted)
            m_dur = re.match(r"^[a-g](?:es|is|s)?(\d+\.*)", tok.lower())
            consume_partial_duration(m_dur.group(1) if m_dur else "")
            continue

        if not is_chordmode and re.match(r"^[a-g](?:es|is|s)?[',]*\d*\.*$", tok.lower()):
            skip_next_pipe = False
            m_note = re.match(r"^([a-g](?:es|is|s)?[',]*)(\d*\.*)$", tok.lower())
            if m_note:
                cur_items.append(_format_pitch(m_note.group(1), include_octave=include_octave))
                consume_partial_duration(m_note.group(2))
            continue

    if cur_items or cur_cues or has_spacer_only or has_rest:
        flush_bar(advance=False)

    return bars


def _get_bookpart_clean_text(ily_source: str, view_index: int) -> str:
    clean = _strip_comments(ily_source)
    bookparts = _extract_command_blocks(clean, "\\bookpart")
    if not bookparts:
        return clean
    idx = max(0, min(view_index, len(bookparts) - 1))
    return bookparts[idx][2]


def _extract_chordmode_streams(bp_clean: str) -> tuple[dict[int, dict[str, Any]], dict[int, dict[str, Any]]]:
    """Return ``(main_bars, alternate_bars)`` from ``\\chordmode`` blocks in a bookpart."""
    blocks = _extract_command_blocks(bp_clean, "\\chordmode")
    if not blocks:
        return {}, {}

    main_idx = 0
    for idx, (start_idx, _, _) in enumerate(blocks):
        prefix = bp_clean[max(0, start_idx - 220) : start_idx].lower()
        is_alt = "\\with" in prefix or "alternate" in prefix or "reharm" in prefix
        if not is_alt:
            main_idx = idx
            break

    main_bars = _split_stream_into_bars(blocks[main_idx][2], is_chordmode=True)
    alt_bars: dict[int, dict[str, Any]] = {}
    if len(blocks) > 1:
        other_idx = 0 if main_idx != 0 else 1
        alt_bars = _split_stream_into_bars(blocks[other_idx][2], is_chordmode=True)
    return main_bars, alt_bars


def _extract_staff_streams(
    bp_clean: str,
) -> tuple[dict[int, dict[str, Any]], dict[int, dict[str, Any]]]:
    """Extract RH/melody and LH/bass bar maps from ``\\new Staff`` blocks in a bookpart."""
    rh_bars: dict[int, dict[str, Any]] = {}
    lh_bars: dict[int, dict[str, Any]] = {}

    piano_blocks = _extract_command_blocks(bp_clean, "\\new PianoStaff")
    piano_ranges = [(s, e) for s, e, _ in piano_blocks]

    staff_matches = list(re.finditer(r"\\new\s+Staff\b", bp_clean))
    staff_entries: list[tuple[int, bool, bool, str]] = []
    for sm in staff_matches:
        brace_pos = bp_clean.find("{", sm.end())
        if brace_pos == -1:
            continue
        header_between = bp_clean[sm.end() : brace_pos]
        is_relative = "\\relative" in header_between
        close_pos = _find_matching_brace(bp_clean, brace_pos)
        body = bp_clean[brace_pos + 1 : close_pos]
        is_bass = bool(re.search(r"\\clef\s+\"?bass\"?", body))
        in_piano = any(ps <= sm.start() <= pe for ps, pe in piano_ranges)
        staff_entries.append((sm.start(), in_piano, is_relative, "bass" if is_bass else body))

    # Classify staves cleanly: explicit bass clef -> LH, first/treble staff -> RH
    for pos, _in_piano, is_relative, _body in staff_entries:
        brace_pos = bp_clean.find("{", pos)
        close_pos = _find_matching_brace(bp_clean, brace_pos)
        body = bp_clean[brace_pos + 1 : close_pos]
        is_bass = bool(re.search(r"\\clef\s+\"?bass\"?", body))
        parsed_bars = _split_stream_into_bars(
            body, is_chordmode=False, include_octave=not is_relative
        )
        if is_bass and not lh_bars:
            lh_bars = parsed_bars
        elif not is_bass and not rh_bars:
            rh_bars = parsed_bars
        elif not lh_bars:
            lh_bars = parsed_bars

    return rh_bars, lh_bars


def extract_bookpart_bar_chords(ily_source: str, view_index: int) -> dict[int, str]:
    """Return mapping ``bar_number -> compact chord hover label`` for one view."""
    bp_clean = _get_bookpart_clean_text(ily_source, view_index)
    main_bars, _ = _extract_chordmode_streams(bp_clean)
    return {
        bnum: info["hover"]
        for bnum, info in main_bars.items()
        if info.get("hover")
    }


def slice_bars(
    ily_source: str,
    view_index: int,
    bar_start: int,
    bar_end: int,
    context_padding: int = 1,
) -> dict[str, Any]:
    """Extract exact bars + surrounding context from a specific ``\\bookpart``."""
    bp_clean = _get_bookpart_clean_text(ily_source, view_index)
    hdr = _parse_header(bp_clean)
    key_str, time_str, _ = _parse_key_time_tempo(bp_clean)
    view_title = hdr.get("title") or f"View {view_index + 1}"

    lo = min(bar_start, bar_end)
    hi = max(bar_start, bar_end)

    main_chords, alt_chords = _extract_chordmode_streams(bp_clean)
    rh_bars, lh_bars = _extract_staff_streams(bp_clean)

    # Pick primary section label across RH staff or main chords
    section = ""
    for bnum in range(lo, hi + 1):
        sec = (rh_bars.get(bnum) or main_chords.get(bnum) or lh_bars.get(bnum) or {}).get(
            "section", ""
        )
        if sec:
            section = sec
            break

    def fmt_chord_bar(bnum: int) -> str | None:
        m = main_chords.get(bnum)
        alt = alt_chords.get(bnum)
        parts: list[str] = []
        if m:
            parts.append(m["text"])
        if alt and not str(alt["text"]).startswith("%"):
            parts.append(f"[Alt: {alt['text']}]")
        if not parts:
            return None
        return f"Bar {bnum}: {' '.join(parts)}"

    chords_out: list[str] = []
    rh_out: list[str] = []
    lh_out: list[str] = []
    cues_out: list[str] = []

    for bnum in range(lo, hi + 1):
        c_line = fmt_chord_bar(bnum)
        if c_line:
            chords_out.append(c_line)
        if bnum in rh_bars:
            rh_info = rh_bars[bnum]
            rh_out.append(f"Bar {bnum}: {rh_info['text']}")
            for cue in rh_info.get("cues", []):
                cues_out.append(f"Bar {bnum}: {cue}")
        if bnum in lh_bars:
            lh_info = lh_bars[bnum]
            lh_out.append(f"Bar {bnum}: {lh_info['text']}")
            for cue in lh_info.get("cues", []):
                cues_out.append(f"Bar {bnum}: {cue}")

    def summarize_pad(bnum: int) -> str | None:
        parts: list[str] = []
        c_txt = (main_chords.get(bnum) or {}).get("text")
        if c_txt:
            parts.append(c_txt)
        r_txt = (rh_bars.get(bnum) or {}).get("text")
        if r_txt:
            parts.append(f"RH: {r_txt}")
        l_txt = (lh_bars.get(bnum) or {}).get("text")
        if l_txt:
            parts.append(f"LH: {l_txt}")
        if not parts:
            return None
        return f"Bar {bnum}: " + " | ".join(parts)

    pad = max(0, context_padding)
    before = [s for b in range(max(0, lo - pad), lo) if (s := summarize_pad(b))]
    after = [s for b in range(hi + 1, hi + 1 + pad) if (s := summarize_pad(b))]

    bar_label = f"Bar {lo}" if lo == hi else f"Bars {lo}–{hi}"
    label = f"{view_title} · {bar_label}" + (f" ({section})" if section else "")

    return {
        "label": label,
        "view_title": view_title,
        "key": key_str,
        "time_signature": time_str,
        "section": section,
        "bar_start": lo,
        "bar_end": hi,
        "chords": chords_out,
        "rh_voicings_or_melody": rh_out,
        "lh_bass_or_voicings": lh_out,
        "annotations": cues_out,
        "surrounding_bars": {"before": before, "after": after},
    }
