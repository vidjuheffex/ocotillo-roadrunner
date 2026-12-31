# Pages and URLs

`index` maps to `/`. Other names keep their spelling, so `home` maps to
`/home` and `user-profile` maps to `/user-profile`. Supply a path before
the template to override either convention. Include a request binding
only when the page needs it.

```scheme
(define-app site
  (define-page (index)
    `(html (body
       (a (@ (href ,(url-for about))) "About")
       (a (@ (href ,(url-for profile "Ada Lovelace"))) "Profile"))))

  ;; Change the path here and links built with url-for follow it.
  (define-page (about) "/company"
    `(html (body (a (@ (href ,(url-for index))) "Home"))))

  (define-page (profile request) "/users/{id}"
    `(html (body (h1 ,(request-path-param request "id"))))))
```

`url-for` uses the page binding, so the first link points to `/company`.
The second points to `/users/Ada%20Lovelace`. Pass one unencoded string per
parameter in path order. A regular parameter requires one nonempty segment.
A `{rest:path}` parameter can include slashes. Roadrunner rejects dot
segments, ambiguous parameter splits and paths starting with two slashes.
The result is a root-relative path suitable for an SXML attribute.

[Share a layout across pages](layouts.md) or [handle HTTP requests directly](http.md).
