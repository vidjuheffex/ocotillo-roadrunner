;; Each ref receives its own disposal scope from (reactive dom).
(define-library (roadrunner variables)
  (export css-vars)
  (import (scheme base) (ocotillo javascript) (only (reactive) watch on-dispose)
          (only (reactive dom) on-mount))
  (begin
    (define (install! element name read)
      (define (publish value)
        (if value (.setProperty element.style name value)
            (.removeProperty element.style name)))
      (unless (and (> (string-length name) 2)
                   (string=? (substring name 0 2) "--"))
        (error "css-vars: expected a custom property" name))
      (watch (read) publish)
      ((on-dispose) (lambda () (.removeProperty element.style name))))
    ;;> Create a client ref that watches custom properties until the node is disposed.
    ;;> Each entry supplies a literal property name and a reactive value expression.
    (define-syntax css-vars
      (syntax-rules ()
        ((_ (name expression) ...)
         (lambda (node)
           ;; Refs attach during hydration. Defer browser-only writes until
           ;; the initial DOM has been compared with the server render.
           (on-mount
             (install! node (symbol->string 'name) (lambda () expression)) ...)))))))
