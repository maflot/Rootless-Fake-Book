\version "2.24.0"

% ==============================================================================
% RFB Demo Piece 2: Original 12-Bar F Jazz Blues Study (2 Views)
% ==============================================================================

\bookpart {
  \tocItem \markup { \hspace #2 "F Jazz Blues Étude" }

  \header {
    title = "F Jazz Blues Étude"
    composer = "RFB Demo"
    tagline = ##f
  }

  \score {
    <<
      \new ChordNames \chordmode {
        \partial 4 s4 |
        f1:7 | bes1:7 | f1:7 | c2:m7 f2:7 |
        bes1:7 | b1:dim7 | f1:7 | a2:m7 d2:7.9- |
        g1:m7 | c1:7 | f2:7 d2:7 | g2:m7 c2:7 |
      }

      \new Staff \relative c'' {
        \clef treble
        \key f \major
        \time 4/4
        \tempo "Medium Swing" 4 = 132

        \partial 4 c4 |

        \rbMark "A"
        a4 c8 d8 ees4 c4 |
        d4 bes8 a8 g2 |
        f4 a8 c8 ees4 d4 |
        ees4 d8 c8 a2 | \break

        \rbMark "B"
        bes4 d8 f8 aes4 g4 |
        f4 d8 b8 aes2 |
        r8 f8 a8 c8 ees4 c4 |
        e4 c8 a8 fis2 | \break

        \rbMark "C"
        g4 bes8 d8 f4 d4 |
        e4 c8 bes8 g2 |
        a4 c8 ees8 d4 fis,4 |
        g4 bes8 d8 c4 r4 \bar "|."
      }
    >>
  }
}

\bookpart {
  \paper {
    system-system-spacing.basic-distance = #13
    system-system-spacing.padding = #2.5
    score-markup-spacing.basic-distance = #6
  }

  \header {
    title = "F Jazz Blues Étude — LH Shells & Rootless Comping"
    subtitle = "Left-Hand Guide-Tone Shells & Rootless Comping"
    tagline = ##f
  }

  \score {
    <<
      \new ChordNames \chordmode {
        f1:13 | bes1:9 | f1:13 | c2:m9 f2:13 |
        bes1:9 | b1:dim7 | f1:13 | a2:m7 d2:7.9-.13- |
        g1:m9 | c1:13 | f2:13 d2:7.9+ | g2:m9 c2:13 |
      }

      \new PianoStaff <<
        \new Staff {
          \clef treble
          \key f \major
          \time 4/4

          \rbMark "A"
          <ees' g' a' d''>1^\markup \italic "F13: 7-9-3-13" |
          <d' g' aes' c''>1^\markup \italic "E♭→D, A→A♭" |
          <ees' g' a' d''>1^\markup \italic "Return F13" |
          <ees' g' bes' d''>2^\markup \italic "Cm9" <ees' g' a' d''>2^\markup \italic "B♭→A" | \break

          \rbMark "B"
          <d' f' aes' c''>1^\markup \italic "B♭9: 3-5-7-9" |
          <d' f' aes' b'>1^\markup \italic "Only C→B" |
          <ees' g' a' d''>1^\markup \italic "F13 Anchor" |
          <c' e' g' b'>2^\markup \italic "Am9" <c' ees' fis' bes'>2^\markup \italic "D7♭9.♭13" | \break

          \rbMark "C"
          <f' a' bes' d''>1^\markup \italic "Gm9 (B)" |
          <e' a' bes' d''>1^\markup \italic "Only F→E" |
          <ees' g' a' d''>2^\markup \italic "F13" <c' f' fis' bes'>2^\markup \italic "D7♯9.♭13" |
          <f' a' bes' d''>2^\markup \italic "Gm9" <e' a' bes' d''>2^\markup \italic "F→E turnaround" \bar "|."
        }

        \new Staff {
          \clef bass
          \key f \major
          \time 4/4

          <f, ees>1 | <bes, d>1 | <f, ees>1 | <c ees>2 <f, ees>2 | \break
          <bes, d>1 | <b, d>1 | <f, ees>1 | <a, g>2 <d fis>2 | \break
          <g, f>1 | <c e>1 | <f, a,>2 <d, c>2 | <g, f>2 <c e>2 \bar "|."
        }
      >>
    >>

    \layout {
      #(layout-set-staff-size 18)
      \context {
        \PianoStaff
        \override StaffGrouper.staff-staff-spacing.basic-distance = #8.5
        \override StaffGrouper.staff-staff-spacing.minimum-distance = #6.5
      }
      \context {
        \Voice
        \override TextScript.font-size = #-2
        \override TextScript.padding = #1.1
      }
    }
  }

  \markup \column {
    \vspace #0.5
    \bold "Comping Focus:"
    \fontsize #-1.2 \wordwrap-string #"• Bars 1–2 & 5–6: Hear how LH 3rd/7th guide tones move by half step (E♭→D on F7→B♭7, C→B in RH on B♭9→B°7)."
    \fontsize #-1.2 \wordwrap-string #"• Bar 11–12 Turnaround: Practice keeping F–E♭ and G–F shells rock-steady before adding RH rhythmic comping."
  }
}
