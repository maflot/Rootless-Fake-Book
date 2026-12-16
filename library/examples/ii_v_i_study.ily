\version "2.24.0"

% ==============================================================================
% RFB Demo Piece 1: Original 16-Bar ii-V-I Study (3 Views)
% ==============================================================================

\bookpart {
  \tocItem \markup { \hspace #2 "ii–V–I Study" }

  \header {
    title = "ii–V–I Study"
    composer = "RFB Demo"
    tagline = ##f
  }

  \score {
    <<
      \new ChordNames \chordmode {
        % Keys of C, F, and Bb
        d1:m7 | g1:7 | c1:maj7 | s1 |
        g1:m7 | c1:7 | f1:maj7 | s1 |
        c1:m7 | f1:7 | bes1:maj7 | s1 |
        e1:m7.5- | a1:7.9- | d2:m7 g2:7 | c1:maj7 |
      }

      \new Staff \relative c'' {
        \clef treble
        \key c \major
        \time 4/4
        \tempo "Medium Swing" 4 = 128

        \rbMark "A"
        a4 c8 d8 e4 f4 |
        e4 d8 b8 g2 |
        r8 e8 g8 b8 d2~ |
        d4 b8 g8 e2 | \break

        f8 a8 c8 d8 bes2 |
        a4 g8 e8 d2 |
        r8 f8 a8 c8 e2~ |
        e4 c8 a8 f2 | \break

        \rbMark "B"
        g4 bes8 d8 ees4 c4 |
        d4 c8 a8 f2 |
        g4 a8 bes8 d2~ |
        d4 bes8 g8 f2 | \break

        g4 b8 d8 e4 d4 |
        cis4 bes8 a8 g2 |
        f4 a8 c8 b4 g4 |
        b2 r2 \bar "|."
      }
    >>
  }
}

\bookpart {
  \paper {
    system-system-spacing.basic-distance = #12
    system-system-spacing.padding = #2.5
    score-markup-spacing.basic-distance = #6
  }

  \header {
    title = "ii–V–I Study — Voicing & Practice Sheet"
    subtitle = "LH Roots + RH Rootless Voicings (C4–D5 Register)"
    tagline = ##f
  }

  \score {
    <<
      \new ChordNames \chordmode {
        d1:m9 | g1:13 | c1:maj9 | c1:6.9 |
        g1:m9 | c1:13 | f1:maj9 | f1:6.9 |
        c1:m9 | f1:13 | bes1:maj9 | bes1:6.9 |
        e1:m7.5- | a1:7.9- | d2:m9 g2:13 | c1:maj9 |
      }

      \new PianoStaff <<
        \new Staff {
          \clef treble
          \key c \major
          \time 4/4

          \rbMark "A"
          <f' a' c'' e''>1^\markup \italic "A: 3-5-7-9" |
          <f' a' b' e''>1^\markup \italic "Only C→B" |
          <e' g' b' d''>1^\markup \italic "3-5-7-9" |
          <e' g' a' d''>1^\markup \italic "B→A (6/9)" | \break

          <f' a' bes' d''>1^\markup \italic "B: 7-9-3-5" |
          <e' a' bes' d''>1^\markup \italic "Only F→E" |
          <e' g' a' c''>1^\markup \italic "B♭→A, D→C" |
          <d' g' a' c''>1^\markup \italic "E→D (6/9)" | \break

          \rbMark "B"
          <ees' g' bes' d''>1^\markup \italic "A: 3-5-7-9" |
          <ees' g' a' d''>1^\markup \italic "Only B♭→A" |
          <d' f' a' c''>1^\markup \italic "E♭→D, G→F" |
          <d' f' g' c''>1^\markup \italic "A→G (6/9)" | \break

          <e' g' bes' d''>1^\markup \italic "m7♭5: D→C♯" |
          <e' g' bes' cis''>1^\markup \italic "Only D→C♯" |
          <f' a' c'' e''>2^\markup \italic "A: Dm9" <f' a' b' e''>2^\markup \italic "C→B" |
          <e' g' b' d''>1^\markup \italic "Resolve to I" \bar "|."
        }

        \new Staff {
          \clef bass
          \key c \major
          \time 4/4

          d1 | g,1 | c1 | c1 | \break
          g,1 | c1 | f,1 | f,1 | \break
          c1 | f,1 | bes,1 | bes,1 | \break
          e,1 | a,1 | d2 g,2 | c1 \bar "|."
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
    \vspace #0.5
    \bold "Practice Notes:"
    \fontsize #-1.2 \wordwrap-string #"• Guide-Tone Lock: On every ii–V pair, hold 3 common tones and move only the ♭7 down a half step to the 3rd of V13."
    \fontsize #-1.2 \wordwrap-string #"• Minor ii–V Turnaround (bars 13–14): Keep E–G–B♭ steady and lower D to C♯ for A7♭9."
  }
}

\bookpart {
  \paper {
    system-system-spacing.basic-distance = #13
    system-system-spacing.padding = #2.5
    score-markup-spacing.basic-distance = #6
  }

  \header {
    title = "ii–V–I Study — 4-Inversion Cycle Drill"
    subtitle = "Ascending Rootless Cycles Across C, F, and B♭"
    tagline = ##f
  }

  \score {
    <<
      \new ChordNames \chordmode {
        d2:m9 g2:13 | d2:m9 g2:13 | d2:m9 g2:13 | d2:m9 g2:13 |
        g2:m9 c2:13 | g2:m9 c2:13 | g2:m9 c2:13 | g2:m9 c2:13 |
        c2:m9 f2:13 | c2:m9 f2:13 | c2:m9 f2:13 | c2:m9 f2:13 |
      }

      \new PianoStaff <<
        \new Staff {
          \clef treble
          \key c \major
          \time 4/4

          \rbMark "Key of C"
          <c' e' f' a'>2^\markup \italic "Pos 1 (C→B)" <b e' f' a'>2 |
          <e' f' a' c''>2^\markup \italic "Pos 2 (C→B)" <e' f' a' b'>2 |
          <f' a' c'' e''>2^\markup \italic "Pos 3 (C→B)" <f' a' b' e''>2 |
          <a' c'' e'' f''>2^\markup \italic "Pos 4 (C→B)" <a' b' e'' f''>2 | \break

          \rbMark "Key of F"
          <bes d' f' a'>2^\markup \italic "Pos 1 (F→E)" <bes d' e' a'>2 |
          <d' f' a' bes'>2^\markup \italic "Pos 2 (F→E)" <d' e' a' bes'>2 |
          <f' a' bes' d''>2^\markup \italic "Pos 3 (F→E)" <e' a' bes' d''>2 |
          <a' bes' d'' f''>2^\markup \italic "Pos 4 (F→E)" <a' bes' d'' e''>2 | \break

          \rbMark "Key of B♭"
          <bes d' ees' g'>2^\markup \italic "Pos 1 (B♭→A)" <a d' ees' g'>2 |
          <d' ees' g' bes'>2^\markup \italic "Pos 2 (B♭→A)" <d' ees' g' a'>2 |
          <ees' g' bes' d''>2^\markup \italic "Pos 3 (B♭→A)" <ees' g' a' d''>2 |
          <g' bes' d'' ees''>2^\markup \italic "Pos 4 (B♭→A)" <g' a' d'' ees''>2 \bar "|."
        }

        \new Staff {
          \clef bass
          \key c \major
          \time 4/4

          d2 g,2 | d2 g,2 | d2 g,2 | d2 g,2 | \break
          g,2 c2 | g,2 c2 | g,2 c2 | g,2 c2 | \break
          c2 f,2 | c2 f,2 | c2 f,2 | c2 f,2 \bar "|."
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
}
