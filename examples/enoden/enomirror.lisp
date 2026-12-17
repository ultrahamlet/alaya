;;; enomirror.lisp
;;; カーブミラー。曲がりはメッシュ側で作る。cloudy で塩と埃の曇り。

(setq enomirror-shader
(make-shader enomirror :keyword :surface
  (
   ((silver color) (make-color 0.80 0.81 0.80)) ((cloudy float) 0.08)
   ((sun-dir point) (make-point 0.3773 0.91997 0.10626))   ; direction towards the sun
   ((haze float) 0)                                        ; salt haze per metre, 0 = none
   ((haze-away color) (make-color 0.36 0.32 0.36))         ; haze seen away from the sun
   ((haze-sun color) (make-color 1.10 0.66 0.34))          ; haze seen towards the sun
  )
  (enter (
    ((Ir point) (normalize (- I)))
    ((Nb point) (faceforward (normalize N) I))
    ((dist float) (distance Pg E))
    ((base color) (make-color 0.5 0.5 0.5)) ((emi color) (make-color 0 0 0))
    ((rg float) 0.6) ((mt float) 0)
    ((nv float) 0) ((fres float) 0) ((krefl float) 0) ((facing float) 0)
    ((rdir point) (make-point 0 0 1)) ((jit point) (make-point 0 0 0))
    ((tint color) (make-color 1 1 1)) ((trans float) 1) ((hazec color) (make-color 0 0 0))
    ((a2 float) 0) ((gv1 float) 0) ((gl float) 0) ((nl float) 0) ((nh float) 0) ((fh float) 0) ((dn2 float) 0)
    ((lj float) 0) ((vis float) 0) ((hv3 point) (make-point 0 0 1)) ((sumc color) (make-color 0 0 0))
    ((sunflat point) (make-point 0 1 0)) ((rayflat point) (make-point 0 1 0))
    ((fq point) (make-point 0 0 0)) ((fa float) 0) ((fs float) 0) ((fw float) 0) ((fo float) 0)
    ((cl2 float) 0)
    )
    ;; cl2 = fBm, 4 octaves, 0..1
    (setvar fq (* Pg 9)) (setvar fa 0.5) (setvar fs 0) (setvar fw 0)
    (repeat (fo 4)
      (setvar fs (+ fs (* fa (noise fq)))) (setvar fw (+ fw fa))
      (setvar fa (* fa 0.5)) (setvar fq (+ (* fq 2.03) (make-point 17.3 5.1 9.7))))
    (setvar cl2 (+ 0.5 (* 1.37 (- (/ fs fw) 0.5))))
    (setvar cl2 (* cloudy (smoothstep 0.42 0.72 cl2)))
    (setvar rdir (reflect I Nb))
    (setvar Oi Os)
    (setvar Ci (+ (* silver (- 1 cl2) (trace P rdir))
                  (* (make-color 0.62 0.60 0.56) cl2 (+ (ambient) (diffuse Nb)))))
    ;; --- salt haze between the eye and the surface
    (if (> haze 0)
      (progn
        (setvar trans (exp (- 0 (* haze dist))))
        (setvar sunflat (normalize (make-point (xcomp sun-dir) (ycomp sun-dir) 0)))
        (setvar rayflat (normalize (make-point (xcomp I) (ycomp I) 0)))
        (setvar facing (+ 0.5 (* 0.5 (dot sunflat rayflat))))
        (setvar hazec (mix haze-away haze-sun (* facing facing facing)))
        (setvar Ci (+ (* Ci trans) (* hazec (- 1 trans))))))
)))

(compile-shader enomirror-shader)
(append-shader enomirror-shader)
