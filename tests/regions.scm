(import (scheme base) (roadrunner))

(define-app app
  (define-service (pending-read) "ready")
  (define-page (index)
    (client
      (import (reactive) (reactive dom) (reactive resource))
      (define-transient mounted? #f)
      (define (reader)
        (define-resource job (pending-read))
        `(p ,(reactive (if (loading? job) "Waiting" (resource-value job)))))
      (define-reactive shown? #t)
      (define-reactive n 0)
      (define-reactive rows '("Ada" "Grace" "Lin"))
      (define (row name)
        `(li (@ (key ,name) (title ,(number->string n)))
           (input (@ (value ,name)))
           (span ,name " " ,n)
           (button (@ (onclick ,(lambda (event) (set! rows (list name))))) "Keep")))
      ;; Both a direct call and a keyed component own these effects. Returning
      ;; two siblings also exercises moving and removing a whole region.
      (define (probe label)
        (define-reactive text label)
        (define (note! message)
          (set! logbook.textContent (string-append logbook.textContent message)))
        ((on-dispose) (lambda () (note! "stop ")))
        (watch text (lambda (value) (note! (string-append value " "))))
        (list `(input (@ (aria-label ,label) (value ,(bind text))))
              `(em ,(reactive text))))
      (define (increment event) (set! n (+ n 1)))
      (define (observe node) (bind-text! node (number->string n)))
      (define stop! (bind-sxml! marker `(small ,n)))
      ;; A rejected construction must release effects already registered by ref.
      (define released? #f)
      (define duplicate? #f)
      (guard (e (else (set! duplicate? #t)))
        (bind-sxml! marker '((span (@ (key 0))) (strong (@ (key 0))))))
      (unless duplicate? (error "expected duplicate key rejection"))
      (define (track node) ((on-dispose) (lambda () (set! released? #t))))
      (guard (e (else (unless released? (error "leaked failed region"))))
        (bind-sxml! marker `(div (@ (ref ,track)) (script "unsafe"))))
      (unless released? (error "expected script rejection")))
    `(html
       (body
         (button (@ (onclick ,(client (set! shown? (not shown?))))) "Toggle")
         (button (@ (onclick ,(client (set! n (+ n 1))))) "Next")
         (output ,(reactive n))
         (button (@ (onclick ,(client (set! mounted? (not mounted?))))) "Mount")
         (aside ,(reactive (if mounted? (component "reader" reader) '())))
         (p (@ (id "logbook")) "")
         (section
           ,(reactive (if shown? (probe "Direct") '()))
           ,(reactive (if shown? (component "key" probe "Keyed") '())))

         (button (@ (id "flip") (onclick ,(client (set! rows (reverse rows))))) "Flip")
         (button (@ (id "add") (onclick ,(client (set! rows (cons "Pat" rows))))) "Add")
         (ul ,(reactive (map row rows)))
         (template (@ (id "marker")) "")
         (button (@ (onclick ,(client () (stop!) (stop!)))) "Stop")
         (div
           "before"
           ,(reactive
              (if shown?
                  (list `(button (@ (class "inside") (onclick ,increment)) "Inside")
                        `(strong (@ (ref ,observe))))
                  '()))
           "after")))))
(serve app)
