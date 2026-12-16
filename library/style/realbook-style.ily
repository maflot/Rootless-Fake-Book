\version "2.24.0"

% ==============================================================================
% Authentic Handwritten Real Book Look (LilyJAZZ)
% ==============================================================================
\include "style/lilyjazz.ily"

\paper {
  #(set-paper-size "a4")
  top-margin = 14\mm
  bottom-margin = 14\mm
  left-margin = 15\mm
  right-margin = 15\mm
  indent = 0\mm
  ragged-last = ##f
  ragged-bottom = ##f
  system-system-spacing.basic-distance = #14
  score-markup-spacing.basic-distance = #10

  % Real Book style: bottom-center page numbers, no LilyPond tagline
  print-page-number = ##t
  print-first-page-number = ##f
  oddHeaderMarkup = \markup \null
  evenHeaderMarkup = \markup \null
  oddFooterMarkup = \markup \fill-line {
    \if \should-print-page-number
    \bold \fromproperty #'page:page-number-string
  }
  evenFooterMarkup = \oddFooterMarkup

  % Clean Table of Contents styling
  tocTitleMarkup = \markup \column {
    \vspace #1
    \fill-line { \fontsize #5 \bold "TABLE OF CONTENTS" }
    \vspace #1.5
  }
  tocItemMarkup = \tocItemWithDotsMarkup
}

\layout {
  \context {
    \Score
    % Boxed, left-aligned rehearsal marks ([A], [B], etc.)
    rehearsalMarkFormatter = #format-mark-box-alphabet
    \override RehearsalMark.font-size = #2
    \override RehearsalMark.font-series = #'bold
    \override RehearsalMark.self-alignment-X = #LEFT
    \override RehearsalMark.break-align-symbols = #'(time-signature key-signature clef)

    % Show bar numbers only at the start of systems (subtle, like Real Book)
    \override BarNumber.break-visibility = #begin-of-line-visible
    \override BarNumber.font-size = #-2
  }

  \context {
    \ChordNames
    % Real Book chord conventions: CΔ, D-7, E°7
    majorSevenSymbol = \markup { \triangle ##f }
    minorChordModifier = \markup { "-" }
    noChordSymbol = ""
    \override ChordName.font-series = #'bold
    \override ChordName.font-size = #1.5
    \override ChordName.Y-offset = #1.2
  }

  \context {
    \Staff
    \override TimeSignature.style = #'numbered
  }
}

% Helper macro for custom rehearsal marks like [A1], [A2], [B]
rbMark = #(define-music-function (label) (string?)
  #{ \mark \markup \box \bold #label #})
