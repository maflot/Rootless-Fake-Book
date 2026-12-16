\version "2.24.0"

\bookpart {
  \tocItem \markup { \hspace #2 "Song Title" }

  \header {
    title = "Song Title"
    composer = "Composer"
    tagline = ##f
  }

  \score {
    <<
      \new ChordNames \chordmode {
        % 4 bars per line
        c1:maj7 | a1:m7 | d1:m7 | g1:7 |
      }

      \new Staff \relative c' {
        \clef treble
        \key c \major
        \time 4/4
        \tempo "Medium Swing" 4 = 120

        \rbMark "A"
        c1 | c1 | c1 | c1 \bar "|."
      }
    >>
  }
}
