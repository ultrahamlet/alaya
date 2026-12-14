;;; Translate dr_sbcl shaders to C for Alaya, without building shader.core.
;;;   sbcl --script dr_export.lisp <out-dir/> <file.lisp> ...
;;; DR_HOME is the dr_sbcl checkout; nothing inside it is written.
(require :sb-posix)
(load (concatenate 'string (sb-posix:getenv "DR_HOME") "/interface/shader.lisp"))

(defvar *out* (second sb-ext:*posix-argv*))

(defmethod compile-shader ((s shader))
  (setf (slot-value s 'library-path) *out*)
  (shader-to-c s)
  (rename-file (format nil "~A~A.c" *out* (get-anonymous s))
               (format nil "~A~A.c" *out* (get-name s)))
  (format t "~&ALAYA-SHADER ~A~%" (get-name s))
  s)

(defmethod append-shader ((s shader)) s)

(dolist (file (cddr sb-ext:*posix-argv*))
  (load file))
