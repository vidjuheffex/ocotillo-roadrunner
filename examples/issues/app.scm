;; From the repository root: uv run --extra reactive roadrunner dev examples/issues/app.scm
;; SQLite is opened on the first request, so builds never include local issues.
(import (scheme base) (scheme char) (ocotillo python)
        (only sqlite3 connect) (only builtins str) (flight) (css) (roadrunner))

(define (with-db run)
  (let ((db (connect "roadrunner-issues.sqlite3")))
    (dynamic-wind
      (lambda () #f)
      (lambda ()
        (.execute db "CREATE TABLE IF NOT EXISTS issues (
          id INTEGER PRIMARY KEY AUTOINCREMENT, title TEXT NOT NULL,
          details TEXT NOT NULL, status TEXT NOT NULL, priority TEXT NOT NULL,
          version INTEGER NOT NULL DEFAULT 1)")
        (let ((result (run db))) (.commit db) result))
      (lambda () (.close db)))))

;; Only these fixed labels reach the filter URLs. SQL values use placeholders.
(define statuses '("Open" "Active" "Closed"))
(define priorities '("High" "Normal" "Low"))
(define (read-issues status priority id)
  (with-db
    (lambda (db)
      (python-list->list
        (.fetchall (.execute db
          "SELECT id, title, details, status, priority, version FROM issues
           WHERE (?1='' OR status=?1) AND (?2='' OR priority=?2)
             AND (?3='' OR CAST(id AS TEXT)=?3) ORDER BY id DESC"
          (make-tuple (str status) (str priority) (str id))))))))

(define (issue-id row) (number->string (tuple-ref row 0)))
(define (title row) (tuple-ref row 1))
(define (details row) (tuple-ref row 2))
(define (status row) (tuple-ref row 3))
(define (priority row) (tuple-ref row 4))
(define (version row) (number->string (tuple-ref row 5)))

;; Services are public. Check direct calls as well as browser submissions.
(define (validate title description status priority)
  (cond
    ((or (not (string? title)) (> (string-length title) 120)
         (let blank? ((chars (string->list title)))
           (or (null? chars) (and (char-whitespace? (car chars)) (blank? (cdr chars))))))
     (invalid 'title "Give this issue a title of 1–120 characters."))
    ((or (not (string? description)) (> (string-length description) 4000))
     (invalid 'description "Use at most 4,000 characters."))
    ((not (member status statuses)) (invalid 'status "Choose a status."))
    ((not (member priority priorities)) (invalid 'priority "Choose a priority."))
    (else #f)))

;; Reuse the controls for new and existing issues. An explicit feedback slot
;; places a message next to its field. Other errors use the form's own output.
(define (choices name label options current)
  `(label ,label
     (select (@ (name ,name))
       ,@(map (lambda (item)
                `(option (@ (value ,item)
                            ,@(if (equal? item current) '((selected "selected")) '()))
                   ,item))
              options))))

(define (fields row)
  `(div (@ (class "fields"))
     (label "Title"
       (input (@ (name "title") (required "required") (maxlength "120")
                 (placeholder "What needs attention?") (value ,(if row (title row) "")))))
     ,(feedback 'title)
     (label "Description"
       (textarea (@ (name "description") (rows "6") (maxlength "4000")
                    (placeholder "Add context, steps or a proposed fix…"))
         ,(if row (details row) "")))
     ,(feedback 'description)
     (div (@ (class "pair"))
       ,(choices "status" "Status" statuses (if row (status row) "Open"))
       ,(choices "priority" "Priority" priorities (if row (priority row) "Normal")))))

(define (identity-fields row)
  `((input (@ (type "hidden") (name "id") (value ,(issue-id row))))
    (input (@ (type "hidden") (name "revision") (value ,(version row))))))

(define-app app
  (styles flight)

  ;; Just a Scheme function. The same pair of declarations supplies the
  ;; default badge and both overrides.
  (define (badge-colors text fill)
    (style (color ,text) (background ,fill)))

  ;; These names stay in Scheme. Roadrunner derives each class from the CSS.
  (define-style status-chip
    (text-align center)
    (font-size .82rem)
    (font-weight 650)
    (min-width 5rem)
    (padding .3rem .7rem)
    ,(badge-colors "#3949a1" "#edf0ff")
    (border-radius 1rem)
    ("&[data-state=Active]" ,(badge-colors "#865515" "#fff2d6"))
    ("&[data-state=Closed]" ,(badge-colors "#14684f" "#ddf6ea")))

  ;; Browser updates only change --share and --tone. Keep geometry, animation
  ;; and the fallback for a server-rendered first frame in CSS.
  (define-style pulse
    (display grid)
    (gap .65rem)
    (width 100%)
    (color white)
    (text-align left)
    (background "#202849")
    (padding 1.3rem 1.5rem)
    (border-radius 1rem)
    (margin-bottom 1.6rem)
    ("&:hover" (background "#293356"))
    ("& span" ,centered-row (justify-content space-between) (gap 1rem))
    ("& small" (color "#c3cae9"))
    ("& i" (background "#ffffff26") (border-radius 1rem) (overflow hidden))
    ("& i::before"
      (content (quoted "")) (display block) (height .45rem)
      (border-radius inherit) (background (var --tone "#a5a0ff"))
      (width (var --share 0%)))
    ("@media (scripting: none)" (display none))
    ("@media (prefers-reduced-motion: no-preference)"
      ("& i::before" (transition (comma "width .25s ease" "background .25s ease")))))

  ;; A conditional class changes the surface. The bar itself uses live
  ;; custom properties because its width varies with the issue counts.
  (define-style completed
    (background "#143b39")
    ("&:hover" (background "#1e504a"))
    ("& small" (color "#beede0")))

  ;; Send only aggregate counts to the browser. Changing the selected metric
  ;; updates the bar without fetching the issues again or changing filters.
  (define (count-status rows state)
    (let loop ((rest rows) (n 0))
      (if (null? rest) n
          (loop (cdr rest) (if (equal? (status (car rest)) state) (+ n 1) n)))))

  (define-client (overview total active closed)
    (define-reactive show-closed? #f)
    (define-computed amount (if show-closed? closed active))
    (define-computed share
      (string-append (number->string (quotient (* 100 amount) (max total 1))) "%"))
    `(button (@ (class ,(list pulse (and show-closed? completed))) (type "button")
                (ref ,(css-vars (--share share)
                                (--tone (if show-closed? "#63e4be" "#ffcb74"))))
                (onclick ,(lambda (e) (set! show-closed? (not show-closed?)))))
       (span (strong ,(if show-closed? "Closed" "In progress") " · " ,amount " of " ,total)
             (small ,(if show-closed? "Show active ↻" "Show closed ↻")))
       (i)))

  ;; A layout is just a procedure. Its last argument is the changing main region.
  (define (layout name content)
    `(html (@ (lang "en"))
       (head (meta (@ (charset "utf-8")))
             (meta (@ (name "viewport") (content "width=device-width, initial-scale=1")))
             (title ,(string-append name " · Flight")))
       (body
         (header (nav
           (a (@ (class "brand") (href ,(url-for index))) (span "↗") "Flight")
           (a (@ (class "primary") (href ,(url-for create))) "+ New issue")))
         ,content)))

  (define-service (create-issue title description status priority)
    (or (validate title description status priority)
        (with-db
          (lambda (db)
            (let ((cursor (.execute db
                    "INSERT INTO issues(title, details, status, priority) VALUES (?, ?, ?, ?)"
                    (make-tuple (str title) (str description) (str status) (str priority)))))
              (redirect (url-for issue (number->string cursor.lastrowid))))))))

  ;; Match both the ID and revision in the write itself. A second tab must
  ;; reload before saving or deleting a row that changed under it.
  (define (identifier? value)
    (and (string? value) (<= 1 (string-length value) 19)
         (let ((n (string->number value)))
           (and (exact-integer? n) (positive? n) (equal? value (number->string n))))))

  (define (change id revision sql params destination)
    (if (and (identifier? id) (identifier? revision))
        (with-db
          (lambda (db)
            (let ((cursor (.execute db sql params)))
              (if (= cursor.rowcount 1) (redirect destination)
                  (invalid 'revision "This issue changed or was deleted. Reload before trying again.")))))
        (invalid 'id "Invalid issue.")))

  (define-service (save-issue id revision title description status priority)
    (or (validate title description status priority)
        (and (not (identifier? id)) (invalid 'id "Invalid issue."))
        (change id revision
          "UPDATE issues SET title=?, details=?, status=?, priority=?, version=version+1
           WHERE id=? AND version=?"
          (make-tuple (str title) (str description) (str status) (str priority) (str id) (str revision))
          (url-for issue id))))

  (define-service (delete-issue id revision)
    (change id revision "DELETE FROM issues WHERE id=? AND version=?"
            (make-tuple (str id) (str revision)) (url-for index)))

  (define (row-link row)
    `(li
       (a (@ (class "row") (href ,(url-for issue (issue-id row))))
         (small "#" ,(issue-id row))
         (strong ,(title row))
         (span (@ (class "rank") (data-level ,(priority row))) ,(priority row))
         (span (@ (class ,status-chip) (data-state ,(status row))) ,(status row)))))

  ;; Filter links keep the other choice in the URL. Back, Forward and sharing
  ;; work without any separate browser state.
  (define (filters label options chosen url)
    `(div (@ (class "filters"))
       (small ,label)
       ,@(map (lambda (item)
                `(a (@ (href ,(url item))
                       ,@(if (equal? item chosen) '((aria-current "true")) '()))
                   ,(if (equal? item "") "All" item)))
              (cons "" options))))

  (define-page (index request)
    (let* ((state (or (request-query-param request "status") ""))
           (rank (or (request-query-param request "priority") ""))
           (s (if (member state statuses) state ""))
           (p (if (member rank priorities) rank ""))
           (rows (read-issues s p "")))
      (layout "Issues"
        `(main
           (h1 "Issues " (small ,(number->string (length rows))))
           ,(overview (length rows)
                      (count-status rows "Active") (count-status rows "Closed"))
           (section (@ (class "tools"))
             ,(filters "Status" statuses s
                (lambda (item) (string-append "/?status=" item "&priority=" p)))
             ,(filters "Priority" priorities p
                (lambda (item) (string-append "/?status=" s "&priority=" item))))
           ,(if (pair? rows) `(ul ,@(map row-link rows))
                (if (and (equal? s "") (equal? p ""))
                    `(section (@ (class "empty")) (span (@ (aria-hidden "true")) "↗") (h2 "No issues yet")
                       (p "Track a bug, a request or a small improvement.")
                       (a (@ (href ,(url-for create))) "Create your first issue →"))
                    `(section (@ (class "empty")) (h2 "No matching issues")
                       (a (@ (href ,(url-for index))) "Clear filters"))))))))

  (define-page (create) "/new"
    (layout "New issue"
      `(main (@ (class "editor"))
         (a (@ (href ,(url-for index))) "← Issues")
         (h1 "New issue")
         (form (@ (action ,create-issue))
           ,(fields #f)
           (button "Create issue")))))

  (define-page (issue request) "/issues/{id}"
    (let ((rows (read-issues "" "" (request-path-param request "id"))))
      (if (null? rows)
          (sxml-response (layout "Not found"
            `(main (h1 "Issue not found") (a (@ (href ,(url-for index))) "Back to issues"))) 404)
          (let ((row (car rows)))
            (layout (title row)
              `(main (@ (class "editor"))
                 (a (@ (href ,(url-for index))) "← Issues")
                 (h1 "Issue #" ,(issue-id row))
                 (form (@ (action ,save-issue))
                   ,@(identity-fields row)
                   ,(fields row)
                   (button "Save changes"))
                 (details (summary "Delete issue")
                   (p "This permanently removes the issue.")
                   (form (@ (action ,delete-issue))
                     ,@(identity-fields row)
                     (button (@ (class "danger")) "Confirm deletion"))))))))))
(serve app)
