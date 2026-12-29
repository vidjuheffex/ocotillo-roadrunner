(import (scheme base) (roadrunner))

(define app
  (make-app
    (list
      (get "/" (lambda (request)
                 (sxml-response
                   '(html (head (title "Roadrunner"))
                          (body (h1 "Hello from Scheme")
                                (a (@ (href "/hello/world")) "Say hello"))))))
      (get "/hello/{name}"
           (lambda (request)
             (sxml-response
               `(html (body (h1 "Hello, " ,(request-path-param request "name")))))))
      (post "/echo" (lambda (request) (text-response (request-body-text request)))))))

(serve app)
