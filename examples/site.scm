;; Run with roadrunner dev examples/site.scm while writing.
;; Publish with roadrunner export examples/site.scm -o public.
(import (scheme base) (roadrunner) (css))

(define notes
  '(("first-light" "First light" "The desert wakes before the sun clears the ridge.")
    ("after-rain" "After rain" "A single night of rain turns the ocotillo green.")))

(define-app site
  ;; This rule and the local style become a single fingerprinted CSS file.
  (styles
    (rule "body" (font "1.2rem/1.6 Georgia, serif") (color "#243d33")
      (background "#fbf9ef") (margin "10vh auto") (max-width 36rem) (padding 1rem))
    (rule "a" (color "#9a4027") (text-underline-offset .2em)))
  (define-style label
    (font "600 .8rem system-ui") (letter-spacing .12em) (text-transform uppercase))

  (define (layout title body)
    `(html (@ (lang "en"))
       (head (meta (@ (charset "utf-8")))
             (meta (@ (name "viewport") (content "width=device-width, initial-scale=1")))
             (title ,title))
       (body (header (@ (class ,label)) (a (@ (href ,(url-for index))) "Field notes"))
             (main (h1 ,title) ,body))))

  (define-page (index)
    (layout "The Sonoran Desert"
      `(ul ,@(map (lambda (note)
                    `(li (a (@ (href ,(url-for article (car note)))) ,(cadr note))))
                  notes))))

  (define-page (article request) "/notes/{slug}"
    (let ((note (assoc (request-path-param request "slug") notes)))
      (if note (layout (cadr note) `(p ,(car (cddr note))))
          (text-response "Unknown note" 404))))

  ;; Only the exporter needs the finite set of URLs. The same article
  ;; handler runs for a live request or an enumerated build-time request.
  (static-paths (map (lambda (note) (url-for article (car note))) notes))

  ;; Explicit file routes also work for feeds, sitemaps and other text.
  (get "/robots.txt" (lambda (request) (text-response "User-agent: *\nAllow: /\n"))))

(serve site)
