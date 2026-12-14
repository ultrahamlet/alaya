;;; Build dr_sbcl shaders into one core file in a private folder.
;;;   sbcl --script dr_build.lisp <work-dir/> <file.lisp> ...
;;; Writes <work-dir>/out.core. DR_HOME is the dr_sbcl checkout; nothing inside it is written.
(require :sb-posix)
(load (concatenate 'string (sb-posix:getenv "DR_HOME") "/interface/shader.lisp"))

(defvar *work* (second sb-ext:*posix-argv*))

(defmethod compile-shader :before ((s shader))
  (setf (slot-value s 'library-path) *work*
        (slot-value s 'library-name) "out.core")
  (format t "~&ALAYA-SHADER ~A~%" (get-name s)))

(dolist (file (cddr sb-ext:*posix-argv*))
  (load file))
