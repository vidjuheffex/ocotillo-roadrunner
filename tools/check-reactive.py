"""Probe the installed Reactive library on both public Ocotillo targets."""

import subprocess

import ocotillo

PROGRAM = """
(import (scheme base) (reactive))
(define-reactive x 1)
(define-computed doubled (* 2 x))
(define seen '())
(define stop! (watch doubled (lambda (value) (set! seen (cons value seen)))))
(undoable (set! x 3))
(undo)
(unless can-redo? (error "Missing redo step"))
(stop!)
(batch (set! x 5))
(unless (and can-redo? (not can-undo?)) (error "Batch changed history"))
(unless (equal? seen '(2 6 2)) (error "Unexpected watch history" seen))
"""


def main():
    """Require matching watch, undo and disposal behavior on Python and Node."""
    ocotillo.eval(PROGRAM)
    print("Python passed", flush=True)
    module = ocotillo.compile_javascript(PROGRAM)
    subprocess.run(["node", "--input-type=module"], input=module, text=True, check=True)
    print("JavaScript passed")


if __name__ == "__main__":
    main()
