;;; glow.lisp -- a surface that only emits: Cs * power. far = power when met by bounced light (0 = same).
(setq glow-shader
(make-shader glow :keyword :surface
  (((power float) 1) ((far float) 0) ((core float) 0)
   ((low color) (make-color 0 0 0)) ((z0 float) 0) ((z1 float) 0))   ; z1 > z0: colour low at z0, Cs at z1
  (enter (((Nb point) (faceforward (normalize N) I)) ((hv point) (- (normalize (- Pg E)) I)) ((k float) 0) ((f float) 0) ((col color) (make-color 0 0 0)))
    (setvar k power)
    (if (and (> far 0) (> (length hv) 0.00004)) (setvar k far))
    (setvar f (clamp (dot Nb (normalize (- I))) 0 1))
    (setvar col Cs)
    (if (> z1 z0) (setvar col (mix low Cs (smoothstep z0 z1 (zcomp P)))))
    (setvar Oi Os)
    (setvar Ci (* col (* k (+ (- 1 core) (* core f f)))))
)))
(compile-shader glow-shader)
(append-shader glow-shader)
