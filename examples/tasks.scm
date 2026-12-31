;; A local, shared task board. Run from a writable directory.
(import (scheme base) (ocotillo python) (only sqlite3 connect) (only builtins str)
        (only (srfi 180) json-read json-write) (roadrunner))

;; Open SQLite only when serving requests. The build leaves no database behind.
(define (with-board run)
  (let ((db (connect "roadrunner-tasks.sqlite3")))
    (dynamic-wind
      (lambda () #f)
      (lambda ()
        (.execute db "CREATE TABLE IF NOT EXISTS board (id INTEGER PRIMARY KEY, data TEXT NOT NULL)")
        (.execute db "INSERT OR IGNORE INTO board VALUES (1, '[]')")
        (let ((result (run db))) (.commit db) result))
      (lambda () (.close db)))))

;; Only the SQLite column needs JSON. The service exchanges Scheme values.
;; Each task is a vector of ID, title and completion flag. Validate both snapshots
;; because a caller can submit a save without ever opening the page.
(define (stored rows)
  (define out (open-output-string))
  (define seen '())
  (unless (and (list? rows) (<= (length rows) 200)) (error "Invalid task list"))
  (for-each
    (lambda (row)
      (unless (and (vector? row) (= (vector-length row) 3)
                   (exact-integer? (vector-ref row 0)) (positive? (vector-ref row 0))
                   (not (memv (vector-ref row 0) seen))
                   (string? (vector-ref row 1)) (<= 1 (string-length (vector-ref row 1)) 120)
                   (boolean? (vector-ref row 2)))
        (error "Invalid task"))
      (set! seen (cons (vector-ref row 0) seen)))
    rows)
  (json-write (list->vector rows) out)
  (str (get-output-string out)))

(define-app app
  ;; This private helper reads the starting rows for the HTML response.
  ;; Only save-board is exposed as a browser-callable service.
  (define (load-board)
    (with-board
      (lambda (db)
        (let ((row (.fetchone (.execute db "SELECT data FROM board WHERE id=1"))))
          (vector->list (json-read (open-input-string (tuple-ref row 0))))))))

  ;; Compare and save in one statement. Stale tabs get a conflict.
  (define-service (save-board previous rows)
    (let ((params (make-tuple (stored rows) (stored previous))))
      (with-board
        (lambda (db)
          (let ((result (.execute db "UPDATE board SET data=? WHERE id=1 AND data=?" params)))
            ;; Zero matches means another tab changed the board since this tab read it.
            (= result.rowcount 1))))))

  ;; Try adding a task in two tabs. The second save should report a conflict.
  (define-client (board rows)
    (import (reactive resource))
    ;; A failed read supplies #f. An empty list means the read succeeded with no tasks.
    (define initial (or rows '()))
    ;; Undo and Redo apply to the board, leaving local controls alone.
    (define-reactive tasks initial)
    ;; Typing and changing filters should leave the last task edit available to Undo.
    (define-reactive draft "")
    (define-reactive open-only? #f)
    (define-reactive oldest? #f)
    (define next-id 0)
    ;; One write at a time. Further edits replace the queued snapshot.
    (define-mutation save save-board (snapshot initial))
    (define-computed status
      (case (mutation-status save)
        ((pending) "Saving…")
        ((failed) "Save failed")
        ((conflict) "Conflict: reload to see the saved board")
        (else "Saved")))
    ;; Filtering changes what you see. Completed tasks stay in the saved list.
    (define (visible rows)
      (cond ((null? rows) '())
            ((and open-only? (vector-ref (car rows) 2)) (visible (cdr rows)))
            (else (cons (car rows) (visible (cdr rows))))))
    (define-computed filtered (visible (if oldest? (reverse tasks) tasks)))
    (define (can-add?)
      (and (<= 1 (string-length draft) 120) (< (length tasks) 200)))
    (define (add! event)
      (when (can-add?)
        (set! next-id (+ next-id 1))
        (undoable (set! tasks (cons (vector next-id draft #f) tasks)))
        (set! draft "")))
    ;; Build a new list so Undo and the pending save keep their original snapshots.
    (define (change! id remove?)
      (define (edit rows)
        (if (null? rows) '()
            (let ((row (car rows)))
              (cond ((not (= id (vector-ref row 0))) (cons row (edit (cdr rows))))
                    (remove? (cdr rows))
                    (else (cons (vector id (vector-ref row 1) (not (vector-ref row 2)))
                                (cdr rows)))))))
      (undoable (set! tasks (edit tasks))))
    ;; The row procedure closes over its board. Stable keys retain controls.
    (define (task-row row)
      (let ((id (vector-ref row 0)) (done? (vector-ref row 2)))
        `(li (@ (key ,id) (class ,(if done? "done" "open")))
           (label (input (@ (type "checkbox") (checked ,done?)
                            (onchange ,(lambda (event) (change! id #f)))))
                  (span ,(vector-ref row 1)))
           (button (@ (onclick ,(lambda (event) (change! id #t)))) "Delete"))))
    ;; Start above every saved ID so a new row never takes over an existing control.
    (for-each (lambda (row) (set! next-id (max next-id (vector-ref row 0)))) tasks)
    ;; Save changes from Undo and Redo through the same path as adds and deletes.
    (watch tasks save)
    ;; On a read error, retry the page request before allowing any edits.
    (if (not rows)
        `(button (@ (onclick ,(lambda (event) (.reload (js-global "location"))))) "Retry loading")
        `(section
           (div (input (@ (aria-label "New task") (placeholder "What needs doing?")
                          (value ,(bind draft))))
                (button (@ (disabled ,(not (can-add?))) (onclick ,add!)) "Add"))
           (div (label (input (@ (type "checkbox") (checked ,(bind open-only?)))) " Open only")
                (label (input (@ (type "checkbox") (checked ,(bind oldest?)))) " Oldest first"))
           (ul ,@(map task-row filtered))
           (div (button (@ (disabled ,(not can-undo?))
                           (onclick ,(lambda (event) (undo)))) "Undo")
                (button (@ (disabled ,(not can-redo?))
                           (onclick ,(lambda (event) (redo)))) "Redo")
                (output (@ (aria-live "polite")) ,status)
                ,(if (failed? save)
                     `(button (@ (onclick ,(lambda (event) (retry! save)))) "Retry save")
                     '())))))

  (define-page (index)
    ;; Read once per request. Never offer an empty board after a failed read.
    (let ((initial (guard (e (else #f)) (load-board))))
      `(html
         (head (title "Task board")
               (meta (@ (name "viewport") (content "width=device-width, initial-scale=1")))
               (style "body{background:#f5f4ed;color:#183d34;font:17px system-ui;margin:8vh auto;padding:0 5%;max-width:42rem}
div,li,label{display:flex;gap:.8rem;align-items:center;flex-wrap:wrap}div{margin:1.25rem 0}
button,input{font:inherit;padding:.6rem;border:1px solid #abbab4;border-radius:.4rem}
input:not([type]){flex:1;min-width:9rem}button{background:#205747;color:white;cursor:pointer}
button:disabled{opacity:.5}ul{padding:0}li{background:white;padding:1rem;justify-content:space-between;border-bottom:1px solid #deded8}
li button{background:white;color:#933}span{overflow-wrap:anywhere}.done span{text-decoration:line-through;color:#777}output{font-size:.9rem}"))
         (body
           (h1 "Task board")
           ;; Pass the SQLite snapshot with the page. The browser can skip a second read.
           ,(board initial))))))

(serve app)
