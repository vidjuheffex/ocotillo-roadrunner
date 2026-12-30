;; Application sheets are immutable. Only the current render owns the
;; extra rules produced by helpers, conditional branches and request data.
(define-library (roadrunner styles)
  (export styles styles? named-style style-program style-class style-link make-sheet
          with-page-styles page-styles style-response class-value style?)
  (import (scheme base) (roadrunner references) (roadrunner classes) (only (css) css->string)
          (only (ocotillo python) list->python-list)
          (prefix (only ocotillo_roadrunner.transport
                        style-class style-route style-url inline-css) host:))
  (begin
    (define-record-type <styles>
      (group parts name)
      styles?
      (parts parts-of)
      (name name-of))

    ;;> Include document-wide CSS in every page of this application.
    (define (styles first . rest) (group (cons first rest) #f))
    (define (named-style name value) (group (list value) name))

    (define (style? x) (and (pair? x) (eq? (car x) 'style)))

    ;;> Return the generated class for a reusable (css) style.
    (define (style-class value)
      (unless (style? value) (error "style-class: expected a style"))
      (host:style-class (css->string value)))

    (define (rule-for name value)
      (css->string (list 'rule (string-append "." name) value)))

    (define (make-sheet items)
      (define (source value)
        (if (style? value) (rule-for (style-class value) value) (css->string value)))
      (host:style-route (list->python-list (map source items))))

    ;;> Insert a stylesheet link manually in the document head.
    (define (style-link sheet)
      `(link (@ (rel "stylesheet") (href ,(host:style-url sheet)))))

    (define current-links (make-parameter '()))
    (define current-classes (make-parameter '()))
    (define extra-rules (make-parameter '()))

    ;; Only generated class strings cross the compiler boundary.
    (define named-classes (make-parameter '()))

    ;; Resolve the static portion once, then capture it in the page handlers.
    (define (with-page-styles groups build)
      (define items (apply append (map parts-of groups)))
      (define sheet (and (pair? items) (make-sheet items)))
      (define links (if sheet (list (style-link sheet)) '()))
      (define classes '())
      (define names '())
      (for-each
        (lambda (group)
          (for-each
            (lambda (item)
              (when (style? item)
                (let ((name (style-class item)))
                  (set! classes (cons (cons item name) classes))
                  (when (name-of group)
                    (set! names (cons (cons (name-of group) name) names))))))
            (parts-of group)))
        groups)
      (parameterize ((named-classes names))
        (build sheet
          (lambda (render)
            (parameterize ((current-links links) (current-classes classes) (extra-rules '()))
              (render))))))

    ;; Apply the same class normalization in browser and snapshot programs.
    ;; Leave ordinary Scheme calls and quoted data alone.
    (define (style-program forms)
      (define used '())
      (define normalize? #f)
      (define (collect value)
        (for-each
          (lambda (entry)
            (let ((key (car entry)))
              (when (and (not (memq key used))
                         (mentions? (list value) (symbol->string key))
                         (mentions? (cdr forms) (symbol->string key)))
                (set! used (cons key used)))))
          (named-classes)))
      (define (field value)
        (if (and (tag? value 'class) (pair? (cdr value)) (tag? (cadr value) 'unquote))
            (let ((expr (cadr (cadr value))))
              (collect expr)
              (set! normalize? #t)
              (list 'class (list 'unquote (list 'rr:class-names expr))))
            value))
      (define (visit value)
        (cond ((tag? value 'quote) value)
              ((tag? value '@) (cons '@ (map field (cdr value))))
              ((list? value) (map visit value))
              (else value)))
      (let ((body (map visit (cdr forms))))
        (if normalize?
            (cons (append (car forms) '((prefix (roadrunner classes) rr:)))
              (append (map (lambda (key) (list 'define key (cdr (assq key (named-classes))))) used)
                      body))
            forms)))

    (define (resolve value)
      (cond ((assoc value (current-classes)) => cdr)
            (else
              (let ((name (style-class value)))
                (current-classes (cons (cons value name) (current-classes)))
                (extra-rules (cons (rule-for name value) (extra-rules)))
                name))))

    (define (class-value value) (join-classes value style? resolve))

    (define (tag? node tag) (and (pair? node) (eq? (car node) tag)))

    ;; Direct sxml-response calls bypass the page visitor, including custom
    ;; status responses. Keep each such render independent of its caller.
    (define (style-response tree)
      (define (field item)
        (if (and (tag? item 'class) (pair? (cdr item)) (not (string? (cadr item))))
            (list 'class (class-value (cadr item))) item))
      (define (walk node)
        (cond ((tag? node '@) (cons '@ (map field (cdr node))))
              ((and (pair? node) (list? node)) (map walk node))
              (else node)))
      (parameterize ((current-classes (current-classes)) (extra-rules '()))
        (page-styles (walk tree))))

    ;; Preserve html attributes and any existing head (including its charset).
    (define (page-styles tree)
      (define assets
        (if (null? (extra-rules)) (current-links)
            (append (current-links)
                    (list (list 'style '(@ (data-rr-styles ""))
                                (host:inline-css (apply string-append (reverse (extra-rules)))))))))
      (define (insert nodes)
        (cond ((and (pair? nodes) (tag? (car nodes) '@))
               (cons (car nodes) (insert (cdr nodes))))
              ((and (pair? nodes) (tag? (car nodes) 'head))
               (cons (append (car nodes) assets) (cdr nodes)))
              (else (cons (cons 'head assets) nodes))))
      (cond ((null? assets) tree)
            ((tag? tree 'html) (cons 'html (insert (cdr tree))))
            (else (append assets (list tree)))))))
