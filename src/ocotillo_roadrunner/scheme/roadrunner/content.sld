;;> Markdown and local posts. This library can be used without an HTTP app.
(define-library (roadrunner content)
  (export markdown->sxml collection make-post post? post-slug post-title
          post-date post-tags post-body find-post)
  (import (scheme base)
          (only (ocotillo python) python-list->list tuple-ref)
          (prefix (only ocotillo_roadrunner.content collection markdown) source:))
  (begin
    ;; Only parser-generated element and attribute names become symbols.
    ;; Author text stays ordinary strings for the SXML serializer to escape.
    (define (nodes items)
      (define (node value)
        (if (string? value) value
            (let ((parts (python-list->list value)))
              (cons (string->symbol (car parts)) (map node (cdr parts))))))
      (map node (python-list->list items)))

    ;;> Convert CommonMark text to a list of SXML children for comma-at splicing.
    (define (markdown->sxml text)
      (unless (string? text) (error "markdown->sxml: expected text"))
      (nodes (source:markdown text)))

    ;;> A post holds a slug, title, ISO date or #f, list of tags and SXML children.
    (define-record-type <post>
      (make-post slug title date tags body)
      post?
      (slug post-slug)
      (title post-title)
      (date post-date)
      (tags post-tags)
      (body post-body))

    ;;> Read published Markdown files in a directory, newest first.
    (define (collection directory)
      (define (post row)
        (make-post (tuple-ref row 0) (tuple-ref row 1) (tuple-ref row 2)
                   (python-list->list (tuple-ref row 3)) (nodes (tuple-ref row 4))))
      (unless (string? directory) (error "collection: expected a directory"))
      (map post (python-list->list (source:collection directory))))

    ;;> Return the matching post or #f for an unknown slug.
    (define (find-post posts slug)
      (cond ((null? posts) #f)
            ((string=? (post-slug (car posts)) slug) (car posts))
            (else (find-post (cdr posts) slug))))))
