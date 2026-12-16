\version "2.24.0"

% ==============================================================================
% Greensleeves (Jazz Waltz) — Public-Domain Showcase Chart (3 Views)
% Melody: Traditional English folk tune (16th century, registered 1580; Public Domain worldwide)
% Composer/Lyricist: Anonymous traditional (< 1600)
% License: Public Domain (melody) / CC0 (original jazz-waltz arrangement & voicings)
% ==============================================================================

\bookpart {
  \paper {
    system-system-spacing.basic-distance = #10.5
    system-system-spacing.padding = #1.5
    score-markup-spacing.basic-distance = #5
  }

  \tocItem \markup { \hspace #2 "Greensleeves" }

  \header {
    title = "Greensleeves"
    composer = "Traditional (16th c., Public Domain)"
    tagline = ##f
  }

  \score {
    <<
      \new ChordNames \chordmode {
        \partial 4 s4 |
        e2.:m9 | g2.:maj7 | d2.:maj7 | b2.:m7 |
        c2.:maj7 | e2.:m7+ | b2.:7 | b2.:7.9- |
        e2.:m9 | g2.:maj7 | d2.:maj7 | b2.:m7 |
        a2.:m9 | b2.:9 | e2.:m9 | e2.:m6.9 |
        g2.:maj9 | s2. | d2.:maj9 | b2.:m7 |
        c2.:maj9 | e2.:m7+ | b2.:7 | b2.:7.9- |
        g2.:maj9 | s2. | d2.:maj9 | b2.:m7 |
        a2.:m9 | b2.:9 | e2.:m9 | e2.:m6.9 |
      }

      \new Staff \relative c' {
        \clef treble
        \key e \minor
        \time 3/4
        \tempo "Jazz Waltz" 4 = 152

        \partial 4 e4 |

        \rbMark "A1"
        g2 a4 | b4. c8 b4 | a2 fis4 | d4. e8 fis4 | \break
        g2 e4 | e4. dis8 e4 | fis2 dis4 | b2 e4 | \break

        \rbMark "A2"
        g2 a4 | b4. c8 b4 | a2 fis4 | d4. e8 fis4 | \break
        g4. fis8 e4 | dis4. cis8 b4 | e2. | e2 r4 | \break

        \rbMark "B1"
        d'2. | d4. c8 b4 | a2 fis4 | d4. e8 fis4 | \break
        g2 e4 | e4. dis8 e4 | fis2 dis4 | b2. | \break

        \rbMark "B2"
        d'2. | d4. c8 b4 | a2 fis4 | d4. e8 fis4 | \break
        g4. fis8 e4 | dis4. cis8 b4 | e2. | e2. \bar "|."
      }
    >>

    \layout {
      #(layout-set-staff-size 18.5)
    }
  }
}

\bookpart {
  \paper {
    system-system-spacing.basic-distance = #11
    system-system-spacing.padding = #2.0
    score-markup-spacing.basic-distance = #5
  }

  \header {
    title = "Greensleeves — Voicing & Practice Sheet"
    subtitle = "LH Roots + RH 4-Note Rootless Voicings (3/4 Jazz Waltz)"
    tagline = ##f
  }

  \score {
    <<
      \new ChordNames \chordmode {
        e2.:m9 | g2.:maj9 | d2.:maj9 | b2.:m9 |
        c2.:maj9 | e2.:m7+ | b2.:9 | b2.:7.9- |
        e2.:m9 | g2.:maj9 | d2.:maj9 | b2.:m9 |
        a2.:m9 | b2.:9 | e2.:m9 | e2.:m6.9 |
        g2.:maj9 | g2.:6.9 | d2.:maj9 | b2.:m9 |
        c2.:maj9 | e2.:m7+ | b2.:9 | b2.:7.9- |
        g2.:maj9 | g2.:6.9 | d2.:maj9 | b2.:m9 |
        a2.:m9 | b2.:9 | e2.:m9 | e2.:m6.9 |
      }

      \new PianoStaff <<
        \new Staff {
          \clef treble
          \key e \minor
          \time 3/4

          \rbMark "A1"
          <d' fis' g' b'>2.^\markup \italic "Em9 (B)" |
          <d' fis' a' b'>2.^\markup \italic "G→A" |
          <cis' e' fis' a'>2.^\markup \italic "Dmaj9" |
          <d' fis' a' cis''>2.^\markup \italic "Bm9" |
          <e' g' b' d''>2.^\markup \italic "Cmaj9" |
          <dis' fis' g' b'>2.^\markup \italic "D→D♯" |
          <dis' fis' a' cis''>2.^\markup \italic "B9" |
          <dis' fis' a' c''>2.^\markup \italic "C♯→C" | \break

          \rbMark "A2"
          <d' fis' g' b'>2. |
          <d' fis' a' b'>2. |
          <cis' e' fis' a'>2. |
          <d' fis' a' cis''>2. |
          <c' e' g' b'>2.^\markup \italic "Am9 (A)" |
          <cis' dis' fis' a'>2.^\markup \italic "Step ↓/↑" |
          <d' fis' g' b'>2.^\markup \italic "Em9" |
          <cis' fis' g' b'>2.^\markup \italic "D→C♯" | \break

          \rbMark "B1"
          <b d' fis' a'>2.^\markup \italic "Gmaj9" |
          <b d' e' a'>2.^\markup \italic "F♯→E" |
          <cis' e' fis' a'>2. |
          <d' fis' a' cis''>2. |
          <e' g' b' d''>2. |
          <dis' fis' g' b'>2. |
          <dis' fis' a' cis''>2. |
          <dis' fis' a' c''>2. | \break

          \rbMark "B2"
          <b d' fis' a'>2. |
          <b d' e' a'>2. |
          <cis' e' fis' a'>2. |
          <d' fis' a' cis''>2. |
          <c' e' g' b'>2. |
          <cis' dis' fis' a'>2. |
          <d' fis' g' b'>2. |
          <cis' fis' g' b'>2. \bar "|."
        }

        \new Staff {
          \clef bass
          \key e \minor
          \time 3/4

          e,2. | g,2. | d2. | b,2. | c2. | e,2. | b,2. | b,2. | \break
          e,2. | g,2. | d2. | b,2. | a,2. | b,2. | e,2. | e,2. | \break
          g,2. | g,2. | d2. | b,2. | c2. | e,2. | b,2. | b,2. | \break
          g,2. | g,2. | d2. | b,2. | a,2. | b,2. | e,2. | e,2. \bar "|."
        }
      >>
    >>

    \layout {
      #(layout-set-staff-size 16.5)
      \context {
        \PianoStaff
        \override StaffGrouper.staff-staff-spacing.basic-distance = #8
        \override StaffGrouper.staff-staff-spacing.minimum-distance = #6
      }
      \context {
        \Voice
        \override TextScript.font-size = #-2.5
        \override TextScript.padding = #0.9
      }
    }
  }

  \markup \column {
    \vspace #0.4
    \bold "Practice Notes:"
    \fontsize #-1.2 \wordwrap-string #"• Bars 13–16 Cadence: Glide smoothly from Am9 (C–E–G–B) through B9 (C♯–D♯–F♯–A) into Em9 (D–F♯–G–B), then lower D→C♯ for Em6/9."
    \fontsize #-1.2 \wordwrap-string #"• Comp in 3/4: Play the bass root on beat 1 and place the RH rootless chord on beats 2 or 3 (& of 2) for a buoyant jazz-waltz pulse."
  }
}

\bookpart {
  \paper {
    system-system-spacing.basic-distance = #13
    system-system-spacing.padding = #2.5
    score-markup-spacing.basic-distance = #6
  }

  \header {
    title = "Greensleeves — 4-Inversion Cycle Drill"
    subtitle = "Ascending Rootless Cycles on Core Cadences"
    tagline = ##f
  }

  \score {
    <<
      \new ChordNames \chordmode {
        fis2:m7.5- b4:7.9- | fis2:m7.5- b4:7.9- | fis2:m7.5- b4:7.9- | fis2:m7.5- b4:7.9- |
        a2:m9 d4:13 | a2:m9 d4:13 | a2:m9 d4:13 | a2:m9 d4:13 |
        a2:m9 b4:9 | a2:m9 b4:9 | a2:m9 b4:9 | a2:m9 b4:9 |
      }

      \new PianoStaff <<
        \new Staff {
          \clef treble
          \key e \minor
          \time 3/4

          \rbMark "F♯m7♭5 → B7♭9"
          <c' e' fis' a'>2^\markup \italic "Pos 1 (E→D♯)" <c' dis' fis' a'>4 |
          <e' fis' a' c''>2^\markup \italic "Pos 2 (E→D♯)" <dis' fis' a' c''>4 |
          <fis' a' c'' e''>2^\markup \italic "Pos 3 (E→D♯)" <fis' a' c'' dis''>4 |
          <a' c'' e'' fis''>2^\markup \italic "Pos 4 (E→D♯)" <a' c'' dis'' fis''>4 | \break

          \rbMark "Am9 → D13"
          <b c' e' g'>2^\markup \italic "Pos 1 (G→F♯)" <b c' e' fis'>4 |
          <c' e' g' b'>2^\markup \italic "Pos 2 (G→F♯)" <c' e' fis' b'>4 |
          <e' g' b' c''>2^\markup \italic "Pos 3 (G→F♯)" <e' fis' b' c''>4 |
          <g' b' c'' e''>2^\markup \italic "Pos 4 (G→F♯)" <fis' b' c'' e''>4 | \break

          \rbMark "Am9 → B9"
          <g b c' e'>2^\markup \italic "Pos 1" <fis a cis' dis'>4 |
          <b c' e' g'>2^\markup \italic "Pos 2" <a cis' dis' fis'>4 |
          <c' e' g' b'>2^\markup \italic "Pos 3" <cis' dis' fis' a'>4 |
          <e' g' b' c''>2^\markup \italic "Pos 4" <dis' fis' a' cis''>4 \bar "|."
        }

        \new Staff {
          \clef bass
          \key e \minor
          \time 3/4

          fis,2 b,4 | fis,2 b,4 | fis,2 b,4 | fis,2 b,4 | \break
          a,2 d4 | a,2 d4 | a,2 d4 | a,2 d4 | \break
          a,2 b,4 | a,2 b,4 | a,2 b,4 | a,2 b,4 \bar "|."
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
