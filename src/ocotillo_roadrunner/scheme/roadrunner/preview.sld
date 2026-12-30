;; Serialize only the supported DOM vocabulary, even for quoted subtrees.
;; The native renderer returns SXML, never executable HTML or attributes.
(define-library (roadrunner preview)
  (export preview)
  (import (scheme base) (only (srfi 180) json-read) (only (roadrunner wire) rpc-decode))
  (begin
    (define (attributes fields)
      (if (null? fields) '()
          (let* ((field (car fields)) (name (car field)) (value (cadr field))
                 (rest (attributes (cdr fields))))
            (case name
              ((ref key onclick onchange oninput) rest)
              ((checked selected disabled hidden)
               (if value (cons (list name "") rest) rest))
              ((class id title role aria-label aria-live alt placeholder value type)
               (unless (string? value) (error "expected string attribute"))
               (cons field rest))
              (else (error "unsupported attribute"))))))

    (define (nodes tree)
      (cond ((null? tree) '())
            ((number? tree) (list (number->string tree)))
            ((string? tree) (list tree))
            ((not (pair? tree)) (error "unsupported child"))
            ((not (symbol? (car tree))) (apply append (map nodes tree)))
            (else
             (unless (memq (car tree)
                       '(article aside blockquote br button code dd div dl dt em fieldset
                         footer h1 h2 h3 h4 h5 h6 header hr i input label legend li main
                         nav ol option output p pre section select small span strong table
                         tbody td textarea th thead tr ul))
               (error "unsupported element"))
             (let* ((body (cdr tree))
                    (attrs? (and (pair? body) (pair? (car body)) (eq? '@ (caar body))))
                    (fields (if attrs? (attributes (cdar body)) '()))
                    (content (apply append (map nodes (if attrs? (cdr body) body))))
                    ;; HTML parsers ignore the slash in an empty non-void tag.
                    (children (if (and (null? content) (not (memq (car tree) '(input br hr))))
                                  '("") content)))
               (list (cons (car tree)
                       (if (null? fields) children (cons (cons '@ fields) children))))))))

    (define (preview render marker data)
      ;; A browser-only dependency can surface inside a nested component.
      ;; Fall back at the enclosing mount without dropping its siblings.
      (guard (e (else #f))
        ;; Decode the same snapshot that the browser receives. A component
        ;; may mutate its own input without modifying a sibling or server state.
        (let ((inputs (if (string=? data "") (vector)
                          (rpc-decode (json-read (open-input-string data))))))
          (nodes (render marker inputs)))))))
