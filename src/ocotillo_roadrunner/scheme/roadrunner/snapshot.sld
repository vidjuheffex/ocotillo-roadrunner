;; Server semantics of a single render. Ocotillo compiles the view, local
;; procedures and macros as ordinary Scheme. No event loop or persistent
;; graph is needed: variables are lexical and computed reads are lazy.
(define-library (roadrunner snapshot)
  (export css-vars define-reactive undoable define-computed watch batch
          can-undo? can-redo? bind reactive keyed component action boundary on-mount on-dispose
          define-resource define-mutation loading? failed? pending?
          resource-status mutation-status)
  (import (scheme base) (srfi 211 identifier-syntax))
  (begin
    (define-syntax define-reactive
      (syntax-rules () ((_ name initial) (define name initial))))
    ;; A server render has no undo stack.
    (define-syntax undoable
      (syntax-rules () ((_ form ...) (begin form ...))))
    (define-syntax define-computed
      (syntax-rules ()
        ((_ name expression) (define-syntax name (identifier-syntax expression)))))
    (define can-undo? #f)
    (define can-redo? #f)
    (define-syntax batch
      (syntax-rules () ((_ form ...) (begin form ...))))
    ;; A ref only runs after a browser node exists.
    (define-syntax css-vars
      (syntax-rules () ((_ entry ...) (lambda (node) #f))))
    (define-syntax watch
      (syntax-rules () ((_ form ...) (lambda () #f))))
    ;; Mount effects and cleanup are paired in the browser only.
    (define-syntax on-mount
      (syntax-rules () ((_ body ...) #f)))
    (define-syntax on-dispose
      (syntax-rules () ((_ body ...) #f)))
    (define-syntax boundary
      (syntax-rules ()
        ((_ fallback expression)
         (guard (reason (else (fallback reason))) expression))))
    (define-syntax action
      (syntax-rules () ((_ form ...) #f)))
    (define (bind value) value)
    (define (reactive value) value)
    (define-syntax keyed
      (syntax-rules () ((_ key call) call)))
    (define (component key factory . args) (apply factory args))

    ;; Omit loader expressions entirely. Only the browser starts requests
    ;; and registers mutation observers.
    (define-syntax define-resource
      (syntax-rules () ((_ name form ...) (define name 'loading))))
    (define-syntax define-mutation
      (syntax-rules () ((_ name form ...) (define name 'idle))))
    (define (resource-status state) state)
    (define (mutation-status state) state)
    (define (loading? state) (eq? state 'loading))
    (define (pending? state) (eq? state 'pending))
    (define (failed? state) (eq? state 'failed))))
