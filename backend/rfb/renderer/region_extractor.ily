\version "2.24.0"

% Rootless Fake Book (rfb) Scheme hook for extracting normalized system/bar/section geometry.
% Injected dynamically by LilyPondRenderer and rfb-mcp alongside style/realbook-style.ily.

#(use-modules (srfi srfi-1) (ice-9 format))

#(define rfb-bp-idx 0)
#(define rfb-global-page 0)
#(define (rfb-get-regions-out-path)
   (if (defined? 'rfb-regions-out-path) rfb-regions-out-path ""))

#(define (rfb-json-escape s)
   (let ((str (if (string? s) s "")))
     (string-concatenate
      (map (lambda (ch)
             (cond
              ((char=? ch #\\) "\\\\")
              ((char=? ch #\") "\\\"")
              ((char=? ch #\newline) "\\n")
              ((char=? ch #\return) "")
              ((char=? ch #\tab) " ")
              (else (string ch))))
           (string->list str)))))

#(define (rfb-markup->string m)
   (cond
    ((string? m) m)
    ((pair? m)
     (let* ((items (if (list? m) m (list (car m) (cdr m))))
            (parts (filter (lambda (x) (and (string? x) (> (string-length x) 0)))
                           (map rfb-markup->string items))))
       (string-trim-both (string-join parts " "))))
    (else "")))

#(define (rfb-bar-engraver context)
   (let ((last-col #f))
     (make-engraver
      ((stop-translation-timestep engraver)
       (catch #t
         (lambda ()
           (let ((col (ly:context-property context 'currentCommandColumn #f))
                 (barnum (ly:context-property context 'currentBarNumber #f))
                 (mpos (ly:context-property context 'measurePosition #f)))
             (when (and (ly:grob? col) (not (eq? col last-col)))
               (set! last-col col)
               (let ((mp-num (if (ly:moment? mpos)
                                 (exact->inexact (ly:moment-main mpos))
                                 0.0)))
                 (ly:grob-set-property! col 'details
                   (acons 'rfb-bar-num (if (integer? barnum) barnum 0)
                     (acons 'rfb-meas-pos mp-num
                       (ly:grob-property col 'details '()))))))))
         (lambda (key . args) #f))))))

#(define (rfb-extract-system sys line y-cfg lm tm pw ph)
   (let* ((extra (ly:prob-property line 'extra-offset '(0.0 . 0.0)))
          (x-off (+ (ly:prob-property line 'X-offset 0.0) (car extra)))
          (y-off (+ (let ((yo (ly:prob-property line 'Y-offset #f)))
                      (if (number? yo) yo (if (number? y-cfg) y-cfg 0.0)))
                    (cdr extra)))
          (sx (ly:grob-extent sys sys X))
          (sy (ly:grob-extent sys sys Y))
          (cols-arr (ly:grob-object sys 'columns))
          (cols (if (ly:grob-array? cols-arr) (ly:grob-array->list cols-arr) '()))
          (elts-arr (ly:grob-object sys 'all-elements))
          (elts (if (ly:grob-array? elts-arr) (ly:grob-array->list elts-arr) '()))
          (first-col (if (pair? cols) (car cols) #f))
          (first-det (if (ly:grob? first-col) (ly:grob-property first-col 'details '()) '()))
          (first-bar (or (assq-ref first-det 'rfb-bar-num) 1))
          (first-mpos (or (assq-ref first-det 'rfb-meas-pos) 0.0))
          (prefix-right (car sx))
          (bar-entries '())
          (marks '()))
     (for-each
      (lambda (g)
        (let ((nm (grob::name g)))
          (cond
           ((and (ly:grob? first-col)
                 (memq nm '(Clef KeySignature TimeSignature))
                 (eq? (ly:item-get-column g) first-col))
            (let ((gx (ly:grob-extent g sys X)))
              (when (and (pair? gx) (not (interval-empty? gx)))
                (set! prefix-right (max prefix-right (cdr gx))))))
           ((eq? nm 'BarLine)
            (let* ((gx (ly:grob-extent g sys X))
                   (glyph (ly:grob-property g 'glyph ""))
                   (col (ly:item-get-column g))
                   (det (if (ly:grob? col) (ly:grob-property col 'details '()) '()))
                   (bn (assq-ref det 'rfb-bar-num))
                   (mp (or (assq-ref det 'rfb-meas-pos) 0.0)))
              (when (and (pair? gx)
                         (not (interval-empty? gx))
                         (string? glyph)
                         (> (string-length glyph) 0))
                (set! bar-entries
                      (cons (list (car gx) (cdr gx) (if (integer? bn) bn -1) mp glyph)
                            bar-entries)))))
           ((or (eq? nm 'RehearsalMark) (eq? nm 'SectionLabel))
            (let* ((gx (ly:grob-extent g sys X))
                   (txt (rfb-markup->string (ly:grob-property g 'text #f))))
              (when (and (> (string-length txt) 0)
                         (pair? gx)
                         (not (interval-empty? gx)))
                (set! marks
                      (cons (list (/ (+ lm x-off (car gx)) pw) txt)
                            marks))))))))
      elts)
     (let* ((to-nx (lambda (x) (/ (+ lm x-off x) pw)))
            (to-ny (lambda (y) (/ (+ tm y-off (- y)) ph)))
            (nx0 (to-nx (max 0.0 (car sx))))
            (nx1 (to-nx (cdr sx)))
            (ny0 (to-ny (cdr sy)))
            (ny1 (to-ny (car sy)))
            (msx (to-nx (max 0.0 prefix-right))))
       (format #f "{\"bbox\":[~,5f,~,5f,~,5f,~,5f],\"music_start_x\":~,5f,\"first_bar\":~a,\"first_mpos\":~,5f,\"barlines\":[~a],\"marks\":[~a]}"
               nx0 ny0 (- nx1 nx0) (- ny1 ny0)
               msx first-bar first-mpos
               (string-join
                (map (lambda (b)
                       (format #f "{\"x0\":~,5f,\"x1\":~,5f,\"bar\":~a,\"mpos\":~,5f,\"glyph\":\"~a\"}"
                               (to-nx (list-ref b 0))
                               (to-nx (list-ref b 1))
                               (list-ref b 2)
                               (list-ref b 3)
                               (rfb-json-escape (list-ref b 4))))
                     bar-entries)
                ",")
               (string-join
                (map (lambda (m)
                       (format #f "{\"x\":~,5f,\"text\":\"~a\"}"
                               (car m)
                               (rfb-json-escape (cadr m))))
                     marks)
                ",")))))

#(define (rfb-page-hook paper pages)
   (set! rfb-bp-idx (+ rfb-bp-idx 1))
   (ly:message "RFB_BOOKPART_PAGES:~a:~a" rfb-bp-idx (length pages))
   (catch #t
     (lambda ()
       (let ((out-path (rfb-get-regions-out-path)))
         (when (and (string? out-path) (> (string-length out-path) 0))
           (let* ((pw (ly:output-def-lookup paper 'paper-width))
                  (ph (ly:output-def-lookup paper 'paper-height))
                  (two-sided (ly:output-def-lookup paper 'two-sided #f))
                  (port (open-file out-path "a")))
             (for-each
              (lambda (page)
                (set! rfb-global-page (+ rfb-global-page 1))
                (let* ((pnum (ly:prob-property page 'page-number rfb-global-page))
                       (lm (if (and two-sided (even? pnum))
                               (ly:prob-property page 'right-margin
                                 (ly:output-def-lookup paper 'left-margin))
                               (ly:prob-property page 'left-margin
                                 (ly:output-def-lookup paper 'left-margin))))
                       (tm (ly:prob-property page 'top-margin
                             (ly:output-def-lookup paper 'top-margin)))
                       (lines (ly:prob-property page 'lines '()))
                       (cfg (ly:prob-property page 'configuration '()))
                       (sys-jsons '()))
                  (for-each
                   (lambda (line y-cfg)
                     (let ((sys (ly:prob-property line 'system-grob #f)))
                       (when (ly:grob? sys)
                         (set! sys-jsons
                               (cons (rfb-extract-system sys line y-cfg lm tm pw ph)
                                     sys-jsons)))))
                   lines cfg)
                  (display
                   (format #f "{\"bookpart\":~a,\"page\":~a,\"systems\":[~a]}\n"
                           rfb-bp-idx rfb-global-page
                           (string-join (reverse sys-jsons) ","))
                   port)))
              pages)
             (close-port port)))))
     (lambda (key . args)
       (ly:warning "rfb region extractor skipped: ~a ~a" key args))))

\layout {
  \context {
    \Score
    \consists #rfb-bar-engraver
  }
}

\paper {
  page-post-process = #rfb-page-hook
}
