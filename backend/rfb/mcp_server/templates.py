"""Style guide and LilyPond sheet templates for ``rfb-mcp``."""

from __future__ import annotations

STYLE_GUIDE = """# Rootless Fake Book (rfb) LilyPond Style Guide

Follow these exact rules so every generated sheet compiles cleanly with `style/realbook-style.ily` and LilyJAZZ:

1. **Do NOT add `\\include "style/..."`** — the compiler injects `style/realbook-style.ily` and LilyJAZZ fonts automatically.
2. **Structure**: Wrap each page/view in `\\bookpart { ... }` with `\\version "2.24.0"` at the top and a `\\header { title = "..." subtitle = "..." tagline = ##f }` block.
3. **Rehearsal Marks**: Use `\\rbMark "A"`, `\\rbMark "B"`, `\\rbMark "1: Type A"`, etc.
4. **Chords (`\\new ChordNames \\chordmode`)**:
   - Use LilyPond jazz durations + qualities: `ees1:maj9`, `bes2:m9 ees2:13`, `g2:m7.5- c2:7.9-.13-`, `c1:6.9`, `a2:m7/d`.
   - Use `s1` / `s2` for rest/continuation bars and `\\parenthesize` for optional alternates.
5. **Piano Voicings (`\\new PianoStaff`)**:
   - **Always use ABSOLUTE pitches** (NO `\\relative` on voicing staves!): `c` = C3, `c'` = C4 (Middle C), `c''` = C5, `c,` = C2.
   - Right hand rootless voicings sit comfortably in the C4–D5 register (`<d' f' g' bes'>`, `<e' g' a' d''>`).
   - Left hand bass roots sit in the F2–E3 register (`ees,`, `bes,`, `d`, `g,`).
   - Add voice-leading hints directly on chords: `^\\markup \\italic "Only C→B"` or `_\\markup \\italic "3-5-7-9"`.
6. **Layout & Paging**:
   - Break systems cleanly every 4 bars with `\\break` (4–5 systems per A4 page).
   - Optionally include a compact `\\layout { #(layout-set-staff-size 17.5) ... }` and a bottom `\\markup \\column { ... }` with 2–3 concise practice tips.
"""

TEMPLATES: dict[str, str] = {
    "lead_sheet": r"""\version "2.24.0"

\bookpart {
  \header {
    title = "Untitled Lead Sheet"
    composer = "Composer"
    tagline = ##f
  }

  \score {
    <<
      \new ChordNames \chordmode {
        \repeat volta 2 {
          c1:maj7 | a1:m7 | d1:m7 | g1:7 |
        }
      }

      \new Staff \relative c' {
        \clef treble
        \key c \major
        \time 4/4
        \tempo "Medium Swing" 4 = 120

        \rbMark "A"
        \repeat volta 2 {
          e4 g4 b4 d4 | c2 a2 | f4 a4 c4 e4 | d2 b2 \bar "|."
        }
      }
    >>
  }
}
""",
    "voicing_sheet": r"""\version "2.24.0"

\bookpart {
  \paper {
    system-system-spacing.basic-distance = #12
    system-system-spacing.padding = #2.5
    score-markup-spacing.basic-distance = #5
  }

  \header {
    title = "Untitled — Voicing & Practice Sheet"
    subtitle = "LH Roots + RH Rootless Voicings (C4–D5 Register)"
    tagline = ##f
  }

  \score {
    <<
      \new ChordNames \chordmode {
        d2:m9 g2:13 | c1:maj9 | d2:m9 g2:13 | c1:6.9 |
      }

      \new PianoStaff <<
        \new Staff {
          \clef treble
          \key c \major
          \time 4/4

          \rbMark "Type A / B"
          <f' a' c'' e''>2^\markup \italic "A: 3-5-7-9" <f' a' b' e''>2^\markup \italic "Only C→B" |
          <e' g' b' d''>1 |
          <c' e' f' a'>2^\markup \italic "B: 7-9-3-5" <b e' f' a'>2^\markup \italic "Only C→B" |
          <a d' e' g'>1 \bar "|."
        }

        \new Staff {
          \clef bass
          \key c \major
          \time 4/4

          d2 g,2 | c1 | d2 g,2 | c1 \bar "|."
        }
      >>
    >>

    \layout {
      #(layout-set-staff-size 17.5)
      \context {
        \PianoStaff
        \override StaffGrouper.staff-staff-spacing.basic-distance = #8.5
        \override StaffGrouper.staff-staff-spacing.minimum-distance = #6.5
      }
      \context {
        \Voice
        \override TextScript.font-size = #-2
        \override TextScript.padding = #1.0
      }
    }
  }

  \markup \column {
    \vspace #0.4
    \bold "Practice Notes:"
    \fontsize #-1.5 \wordwrap-string #"• Freeze 3 common tones on ii–V and drop only the ♭7 down a half step to the 3rd."
  }
}
""",
    "traversal_drill": r"""\version "2.24.0"

\bookpart {
  \paper {
    system-system-spacing.basic-distance = #13
    system-system-spacing.padding = #2.5
    score-markup-spacing.basic-distance = #6
  }

  \header {
    title = "Untitled — 4-Inversion Traversal Drill"
    subtitle = "Ascending Rootless Cycles · Keep Voice Leading Minimal"
    tagline = ##f
  }

  \score {
    <<
      \new ChordNames \chordmode {
        d2:m9 g2:13 | d2:m9 g2:13 | d2:m9 g2:13 | d2:m9 g2:13 |
      }

      \new PianoStaff <<
        \new Staff {
          \clef treble
          \key c \major
          \time 4/4

          \rbMark "All 4 Positions"
          <c' e' f' a'>2^\markup \italic "Pos 1 (C→B)" <b e' f' a'>2 |
          <e' f' a' c''>2^\markup \italic "Pos 2 (C→B)" <e' f' a' b'>2 |
          <f' a' c'' e''>2^\markup \italic "Pos 3 (C→B)" <f' a' b' e''>2 |
          <a' c'' e'' f''>2^\markup \italic "Pos 4 (C→B)" <a' b' e'' f''>2 \bar "|."
        }

        \new Staff {
          \clef bass
          \key c \major
          \time 4/4

          d2 g,2 | d2 g,2 | d2 g,2 | d2 g,2 \bar "|."
        }
      >>
    >>

    \layout {
      #(layout-set-staff-size 18)
      \context {
        \Voice
        \override TextScript.font-size = #-2
        \override TextScript.padding = #1.2
      }
    }
  }
}
""",
    "lh_shells": r"""\version "2.24.0"

\bookpart {
  \header {
    title = "Untitled — Left-Hand Bud Powell Shells"
    subtitle = "1–3 → 1–7 → 1–3 Voice-Leading Chains (Bass Clef)"
    tagline = ##f
  }

  \score {
    <<
      \new ChordNames \chordmode {
        d2:m7 g2:7 | c1:maj7 | c2:m7 f2:7 | bes1:maj7 |
      }

      \new Staff {
        \clef bass
        \key c \major
        \time 4/4

        \rbMark "C"
        <d f>2_\markup \italic "1-3" <g, f>2_\markup \italic "Keep F" |
        <c e>1_\markup \italic "F→E" |
        \rbMark "B♭"
        <c ees>2 <f, ees>2_\markup \italic "Keep E♭" |
        <bes, d>1_\markup \italic "E♭→D" \bar "|."
      }
    >>

    \layout {
      \context {
        \Voice
        \override TextScript.font-size = #-2
        \override TextScript.padding = #1.2
      }
    }
  }
}
""",
}
