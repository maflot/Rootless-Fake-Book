\bookpart {
  \paper {
    system-system-spacing.basic-distance = #12
    system-system-spacing.padding = #2.5
    score-markup-spacing.basic-distance = #5
  }

  \header {
    title = "Song Title — Voicing & Practice Sheet"
    subtitle = "LH Roots + RH Rootless Voicings"
    tagline = ##f
  }

  \score {
    <<
      \new ChordNames \chordmode {
        c1:maj9 | a1:m9 | d1:m9 | g1:13 |
      }
      \new PianoStaff <<
        \new Staff {
          \clef treble
          \key c \major
          \time 4/4
          \rbMark "A"
          <e' g' b' d''>1^\markup \italic "Annotation here" |
          <c' e' g' b'>1 |
          <c' e' f' a'>1 |
          <b e' f' a'>1 \bar "|."
        }
        \new Staff {
          \clef bass
          \key c \major
          \time 4/4
          c1 | a,1 | d1 | g,1 \bar "|."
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
    \vspace #0.8
    \bold "Notes:"
    \fontsize #-1 \wordwrap-string #"• Add harmonic roles, alternate chords, or drill ideas here."
  }
}
