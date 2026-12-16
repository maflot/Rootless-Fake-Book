\version "2.24.0"

% Load optional project-local LilyJAZZ OTF fonts if installed under library/fonts/lilyjazz/
#(let* ((this-dir (dirname (car (ly:input-file-line-char-column (*location*)))))
        (root-dir (dirname this-dir))
        (otf-dir (string-append root-dir "/fonts/lilyjazz/otf"))
        (text-dir (string-append root-dir "/fonts/lilyjazz/supplementary-files/lilyjazz-text"))
        (chord-dir (string-append root-dir "/fonts/lilyjazz/supplementary-files/lilyjazz-chord"))
        (has-jazz (file-exists? (string-append otf-dir "/lilyjazz-20.otf"))))
   (if has-jazz
       (begin
         (ly:font-config-add-directory otf-dir)
         (if (file-exists? text-dir) (ly:font-config-add-directory text-dir))
         (if (file-exists? chord-dir) (ly:font-config-add-directory chord-dir))
         (ly:parser-include-string "
\\paper {
  property-defaults.fonts.music = \"lilyjazz\"
  property-defaults.fonts.serif = \"lilyjazz-text\"
  property-defaults.fonts.sans = \"lilyjazz-chord\"
}
"))))

\layout {
  \override Score.Hairpin.thickness = #2
  \override Score.Stem.thickness = #2
  \override Score.TupletBracket.thickness = #2
  \override Score.VoltaBracket.thickness = #2
  \override Score.SystemStartBar.thickness = #4
  \override StaffGroup.SystemStartBracket.padding = #0.25
  \override ChoirStaff.SystemStartBracket.padding = #0.25
  \override Staff.Tie.line-thickness = #2
  \override Staff.Slur.thickness = #3
  \override Staff.PhrasingSlur.thickness = #3
  \override Staff.BarLine.hair-thickness = #4
  \override Staff.BarLine.thick-thickness = #8
  \override Staff.MultiMeasureRest.hair-thickness = #3
  \override Staff.MultiMeasureRestNumber.font-size = #2
  \override LyricHyphen.thickness = #3
  \override LyricExtender.thickness = #3
  \override PianoPedalBracket.thickness = #2
}
