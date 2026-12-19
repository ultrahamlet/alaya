;;; krposter.lisp
;;; 掲示板や外壁に並べて貼られたポスター。垂直な壁の板 1 枚に貼ると、紙の並び、色、人影、見出し、本文の線まで描く。
;;; 実在の人物や文字は描かない (人影は円と台形、文字は細かい濃淡)。色は材質の (color ..) が壁の地の色になる。
;;; origin = 並びの左下の角 (ワールド座標)、u-axis = 壁に沿った横の向き。sheet-w / sheet-h = 紙の大きさ (m)、gap = すき間。
;;; fill = 貼ってある割合、torn = 角がめくれて欠けた紙の割合、fade = 日焼けの量、seed = 並びを変える数。

(setq krposter-shader
(make-shader krposter :keyword :surface
  (
   ((origin point) (make-point 0 0 0)) ((u-axis point) (make-point 1 0 0))
   ((sheet-w float) 0.42) ((sheet-h float) 0.594) ((gap float) 0.03)
   ((fill float) 0.92) ((torn float) 0.2) ((fade float) 0.35) ((seed float) 0)
   ((rough float) 0.55) ((bump-amount float) 1)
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
    ((tu point) (make-point 1 0 0)) ((tw point) (make-point 0 1 0)) ((hq point) (make-point 0 0 0))
    ((h0 float) 0) ((hu float) 0) ((hh float) 0) ((eps float) 0) ((bfade float) 0) ((bi float) 0)
    ((fq point) (make-point 0 0 0)) ((fa float) 0) ((fs float) 0) ((fw float) 0) ((fo float) 0)
    ((rf float) 0) ((rr float) 0) ((rh float) 0) ((rv float) 0) ((sf float) 0) ((rustc color) (make-color 0 0 0))
    ((bb float) 0) ((sk float) 0)
    ((pu float) 0) ((pv float) 0) ((cu float) 0) ((cv float) 0) ((lu float) 0) ((lv float) 0) ((r1 float) 0) ((r2 float) 0) ((r3 float) 0) ((r4 float) 0) ((pin float) 0) ((mk float) 0) ((lr float) 0) ((dd float) 0) ((asp float) 0) ((pc color) (make-color 0 0 0)) ((ic color) (make-color 0 0 0)) ((bc color) (make-color 0 0 0))
    )
    (setvar base Cs) (setvar rg rough) (setvar asp (/ sheet-h sheet-w))
    (setvar pu (/ (dot (- Pg origin) (normalize u-axis)) (+ sheet-w gap)))
    (setvar pv (/ (- (zcomp Pg) (zcomp origin)) (+ sheet-h gap)))
    (setvar cu (floor pu)) (setvar cv (floor pv))
    (setvar r1 (clamp (+ 0.5 (* 2.7 (- (noise (make-point (+ (* 7.31 cu) seed 0.5) (+ (* 3.17 cv) 0.5) 1.9)) 0.5))) 0 1))
    (setvar r2 (clamp (+ 0.5 (* 2.7 (- (noise (make-point (+ (* 5.13 cu) seed 0.5) (+ (* 9.71 cv) 0.5) 7.3)) 0.5))) 0 1))
    (setvar r3 (clamp (+ 0.5 (* 2.7 (- (noise (make-point (+ (* 3.77 cu) seed 0.5) (+ (* 6.11 cv) 0.5) 3.1)) 0.5))) 0 1))
    (setvar r4 (clamp (+ 0.5 (* 2.7 (- (noise (make-point (+ (* 8.29 cu) seed 0.5) (+ (* 4.43 cv) 0.5) 5.7)) 0.5))) 0 1))
    ;; position inside the sheet, 0..1: each sheet is shifted and tilted a little
    (setvar lu (/ (- (* (- pu cu) (+ sheet-w gap)) (* gap (+ 0.2 (* 0.6 r4)))) sheet-w))
    (setvar lv (/ (- (* (- pv cv) (+ sheet-h gap)) (* gap (+ 0.2 (* 0.6 r2)))) sheet-h))
    (setvar lv (+ lv (* (- lu 0.5) 0.07 (- r3 0.5))))
    (setvar pin 0)
    (if (and (and (> lu 0) (< lu 1)) (and (> lv 0) (< lv 1))) (if (< r1 fill) (setvar pin 1)))
    ;; a corner peeled away
    (setvar dd (noise (* Pg 11)))                  ; (a point made inside an if-condition does not compile: take the noise first)
    (if (> r4 (- 1 torn)) (if (> (+ lu lv) (+ 1.35 (* 0.5 dd))) (setvar pin 0)))
    (if (> pin 0)
      (progn
        (setvar pc (make-color 0.62 0.61 0.57))
        (if (> r2 0.42) (setvar pc (make-color 0.05 0.14 0.42)))
        (if (> r2 0.60) (setvar pc (make-color 0.06 0.30 0.12)))
        (if (> r2 0.74) (setvar pc (make-color 0.62 0.50 0.06)))
        (if (> r2 0.86) (setvar pc (make-color 0.50 0.47 0.40)))
        (setvar ic (make-color 0.02 0.02 0.025))
        (if (and (> r2 0.42) (<= r2 0.74)) (setvar ic (make-color 0.62 0.61 0.57)))
        (if (and (<= r2 0.42) (> r4 0.55)) (setvar ic (make-color 0.50 0.03 0.03)))
        (setvar bc (make-color 0.50 0.03 0.03)) (if (> r4 0.5) (setvar bc (make-color 0.05 0.14 0.42)))
        (setvar mk 0)
        (setvar lr (noise (make-point (+ (* 31.7 (floor (* lv 14))) (* 5.1 cu) 0.5) (+ (* 2.9 cv) 0.5) (+ seed 0.7))))
        (if (< r3 0.40)
          (progn                                   ; a figure on a pale panel, a coloured band of letters below
            (if (and (> lv 0.33) (and (> lu 0.06) (< lu 0.94))) (if (< lv 0.95) (setvar pc (make-color 0.50 0.47 0.40))))
            (setvar ic (make-color 0.02 0.02 0.025))
            (setvar dd (sqrt (+ (* (- lu 0.5) (- lu 0.5)) (* (* (- lv 0.72) asp) (* (- lv 0.72) asp)))))
            (if (< dd 0.15) (setvar mk 1))
            (if (and (> lv 0.36) (< lv 0.58)) (if (< (abs (- lu 0.5)) (- 0.28 (* 0.55 (- lv 0.36)))) (setvar mk 1)))
            (if (< lv 0.30)
              (progn (setvar pc bc) (setvar ic (make-color 0.62 0.61 0.57)) (setvar mk 0)
                (if (and (> lv 0.05) (< lv 0.25)) (if (and (> lu 0.10) (< lu 0.90))
                  (if (> (- (* lu 3.6) (floor (* lu 3.6))) 0.22) (setvar mk (smoothstep 0.42 0.52 (noise (make-point (* lu 31) (* lv 31 asp) (+ (* 3.3 cu) (* 1.7 cv) seed)))))))))))
          (if (< r3 0.72)
            (progn                                 ; a headline bar, then lines of text
              (if (> lv 0.76)
                (progn (setvar pc bc) (setvar ic (make-color 0.62 0.61 0.57))
                  (if (and (> lv 0.80) (< lv 0.96)) (if (and (> lu 0.08) (< lu 0.92))
                    (if (> (- (* lu 4.4) (floor (* lu 4.4))) 0.2) (setvar mk (smoothstep 0.42 0.52 (noise (make-point (* lu 31) (* lv 31 asp) (+ (* 3.3 cu) (* 1.7 cv) seed)))))))))
                (if (and (> lv 0.07) (< lv 0.70))
                  (if (> (- (* lv 14) (floor (* lv 14))) 0.45)
                    (if (and (> lu 0.08) (< lu (+ 0.40 (* 0.9 lr)))) (if (< lu 0.92) (setvar mk 0.85)))))))
            (progn                                 ; tall letters down the left, a small figure, a few lines
              (if (and (> lu 0.07) (< lu 0.42)) (if (and (> lv 0.10) (< lv 0.93))
                (if (> (- (* lv 4.3) (floor (* lv 4.3))) 0.16) (setvar mk (smoothstep 0.42 0.52 (noise (make-point (* lu 31) (* lv 31 asp) (+ (* 3.3 cu) (* 1.7 cv) seed))))))))
              (setvar dd (sqrt (+ (* (- lu 0.70) (- lu 0.70)) (* (* (- lv 0.62) asp) (* (- lv 0.62) asp)))))
              (if (< dd 0.13) (setvar mk 1))
              (if (and (> lv 0.30) (< lv 0.47)) (if (< (abs (- lu 0.70)) (- 0.21 (* 0.5 (- lv 0.30)))) (setvar mk 1)))
              (if (and (> lv 0.05) (< lv 0.25)) (if (> (- (* lv 20) (floor (* lv 20))) 0.5)
                (if (and (> lu 0.50) (< lu (+ 0.62 (* 0.5 lr)))) (if (< lu 0.93) (setvar mk 0.85))))))))
        (setvar base (mix pc ic (clamp mk 0 1)))
        ;; sun-bleached, rain-streaked, wrinkled
        (setvar base (mix base (+ (* base 0.5) (make-color 0.30 0.30 0.28)) (* fade (+ 0.4 (* 0.6 r1)))))
        (setvar base (* base (+ 0.82 (* 0.36 (noise (make-point (* 7 (xcomp Pg)) (* 7 (ycomp Pg)) (* 1.1 (zcomp Pg))))))))
        (setvar bfade (/ bump-amount (+ 1 (* dist 0.05))))
        (setvar jit (noise (* Pg 23) point))
        (setvar Nb (normalize (+ Nb (* (- jit (make-point 0.5 0.5 0.5)) (* 0.10 bfade)))))))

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

(compile-shader krposter-shader)
(append-shader krposter-shader)
