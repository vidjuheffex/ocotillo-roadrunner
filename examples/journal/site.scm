;; From the Roadrunner root, run
;; uv run --extra content roadrunner dev examples/journal/site.scm
(import (scheme base) (css) (roadrunner) (roadrunner content))

;; Read the files once. Live requests and static export use the same posts.
(define posts (collection "examples/journal/posts"))

(define-app journal
  (styles
    (rule "body" (font "1.12rem/1.6 system-ui") (margin "8vh auto")
                 (max-width 40rem) (padding 1rem) (color "#182432"))
    (rule "a" (color "#3251be"))
    (rule "pre" (overflow auto) (padding 1rem) (background "#f1f4f9")
          (border-radius .6rem))
    ;; Code tokens already have classes when the document reaches the browser.
    (rule "pre .k, pre .kn" (color "#7139ae") (font-weight bold))
    (rule "pre .nb, pre .nf" (color "#1653ab"))
    (rule "pre .mi, pre .s" (color "#9a4310"))
    (rule "pre .c1, pre .c" (color "#476a61")))

  (define (layout title content)
    `(html (@ (lang "en"))
       (head (meta (@ (charset "utf-8")))
             (meta (@ (name "viewport") (content "width=device-width, initial-scale=1")))
             (title ,title))
       (body (main (h1 ,title) ,content))))

  (define (permalink post) (url-for article (post-slug post)))

  (define-page (index)
    (layout "Scheme notes"
      `(ul ,@(map (lambda (post)
                    `(li (a (@ (href ,(permalink post))) ,(post-title post))))
                  posts))))

  ;; Keep the existing /post/{uid} URL shape. Markdown produces ordinary
  ;; SXML children, so comma-at places them alongside the date and backlink.
  (define-page (article request) "/post/{uid}"
    (let ((post (find-post posts (request-path-param request "uid"))))
      (if post
          (layout (post-title post)
            `(article
               ,@(if (post-date post) `((time ,(post-date post))) '())
               ,@(post-body post)
               (a (@ (href ,(url-for index))) "All notes")))
          (text-response "Unknown post" 404))))

  (static-paths (map permalink posts)))

(serve journal)
