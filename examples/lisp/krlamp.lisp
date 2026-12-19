;;; krlamp.lisp
;;; enolamp.lisp の、跳ね返った光で見たときの明るさの上限 (元は 3 に固定) を引数 cap にしたもの。
;;; 暗い夜景では 3 でも白い点のノイズになるので、シーンの明るさに合わせて下げる。
;;; 灯りのレンズ: 前照灯、踏切の警報灯、車内灯、LED 表示。
;;; 発光だけを受け持つ。周りを照らすには、近くに点光源を置く。power 0 で消灯したレンズになる。
;;; hot は正面の明るさの集中。led を 0 より大きくすると、その間隔 (m) の LED の粒になる。

(setq krlamp-shader
(make-shader krlamp :keyword :surface
  (
   ((lens color) (make-color 0.085 0.006 0.006))
   ((glow color) (make-color 1 0.056 0.022)) ((power float) 34) ((cap float) 0.3) ((hot float) 0.65)
   ((led float) 0) ((led-u point) (make-point 1 0 0)) ((led-v point) (make-point 0 0 1))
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
    ((lu float) 0) ((lv float) 0) ((lm float) 1) ((seen float) 1)
    )
    (setvar base lens) (setvar rg 0.14)
    (if (> led 0)
      (progn (setvar lu (/ (dot Pg led-u) led)) (setvar lv (/ (dot Pg led-v) led))
             (setvar lu (- (- lu (floor lu)) 0.5)) (setvar lv (- (- lv (floor lv)) 0.5))
             (setvar lm (- 1 (smoothstep 0.30 0.42 (sqrt (+ (* lu lu) (* lv lv))))))))
    (setvar hv3 (- (normalize (- Pg E)) I))                  ; not zero when met by bounced light:
    (if (and (> (length hv3) 0.00004) (> power cap)) (setvar seen (/ cap power)))   ; cap it there, or it sparkles
    (setvar emi (* glow (* power lm seen (+ (- 1 hot) (* hot (smoothstep 0 1 (clamp (dot Nb Ir) 0 1)))))))

    ;; --- light: Lambert and GGX for every lamp, then one blurred mirror ray
    (setvar rg (clamp rg 0.02 1)) (setvar mt (clamp mt 0 1))
    (setvar nv (clamp (dot Nb Ir) 0.02 1))
    (setvar fres (+ 0.04 (* 0.96 (pow (- 1 nv) 5))))
    (setvar hv3 (- (normalize (- Pg E)) I))     ; not zero on a surface seen by bounced light:
    (setvar a2 (max rg 0.10)) (if (> (length hv3) 0.00004) (setvar a2 (max rg 0.40)))   ; blur it there, or it sparkles
    (setvar a2 (pow a2 4)) (setvar gv1 (+ nv (sqrt (+ a2 (* (- 1 a2) nv nv)))))
    (setvar sumc (make-color 0 0 0))
    (repeat (lj (lightcount))
      (setvar vis (lightsel lj)) (setvar nl (dot Nb L))
      (if (and (> vis 0) (> nl 0))
        (progn
          (setvar hv3 (normalize (+ L Ir))) (setvar nh (max 0 (dot Nb hv3)))
          (setvar fh (pow (- 1 (clamp (dot Ir hv3) 0 1)) 5))
          (setvar dn2 (+ 1 (* nh nh (- a2 1))))
          (setvar gl (* 1 (/ (* a2 nl) (* dn2 dn2 gv1 (+ nl (sqrt (+ a2 (* (- 1 a2) nl nl))))))))
          (setvar tint (+ (* (- 1 mt) (+ 0.04 (* (- 1 0.04) fh))) (* mt (+ base (* (- 1 base) fh)))))
          (setvar sumc (+ sumc (* Cl (+ (* base (- 1 mt) (- 1 fh) nl) (* tint gl))))))))
    (setvar krefl (* (- 1 (* rg rg)) (- 1 (* rg rg))))
    (setvar tint (+ (* (- 1 mt) fres) (* mt base)))
    ;; fine noise jitters the mirror ray inside a pixel, which blurs the reflection
    (setvar jit (noise (* Pg 7919) point))
    (setvar rdir (normalize (+ (reflect I Nb) (* (- jit (make-point 0.5 0.5 0.5)) (* 3 rg rg)))))
    (setvar Oi Os)
    (setvar Ci (+ emi sumc
                  (* base (- 1 mt) (- 1 fres) (ambient))
                  (* tint krefl (trace P rdir))))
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

(compile-shader krlamp-shader)
(append-shader krlamp-shader)
