;;; krsiding.lisp
;;; 古い木造家屋の金属サイディング、雨戸、シャッター。垂直な壁に貼る。色は材質の (color ..)。
;;; pitch = 板の重なりの間隔 (m)。シャッターは 0.09、下見板は 0.30。groove = 重なりの影の濃さ。
;;; streak = 雨だれ、grime = 地面からの泥はねと排気の煤 (low がその始まる高さ、grime-height が届く高さ)、
;;; rust = 釘まわりと傷の錆 (0 = なし)、rough = 粗さ。板 1 枚ごとに明るさがわずかに違う。

(setq krsiding-shader
(make-shader krsiding :keyword :surface
  (
   ((pitch float) 0.30) ((groove float) 0.6) ((rough float) 0.55)
   ((streak float) 0.5) ((grime float) 0.5) ((low float) 0) ((grime-height float) 1.1)
   ((rust float) 0.10) ((bump-amount float) 1)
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
    ((lp float) 0) ((gz float) 0) ((gk float) 0) ((dz float) 0) ((gm float) 0) 
    )
    (setvar base Cs) (setvar rg rough)
    ;; one tone per board
    (setvar lp (/ (zcomp Pg) pitch)) (setvar gz (- lp (floor lp)))
    (setvar gk (noise (make-point (* 7.31 (floor lp)) 3.7 1.9)))
    (setvar base (* base (+ 0.86 (* 0.28 gk))))
    ;; the lap: a dark line, and the normal leans beside it
    (setvar dz (- 1 (smoothstep 0.0 0.07 gz)))
    (setvar base (* base (- 1 (* groove 0.75 dz))))
    (setvar bfade (/ bump-amount (+ 1 (* dist 0.03))))
    (setvar Nb (normalize (+ Nb (* (make-point 0 0 1)
                 (* bfade (- (* 0.9 (- 1 (smoothstep 0.0 0.14 gz))) (* 0.5 (smoothstep 0.86 1.0 gz))))))))
    ;; rain streaks
    ;; sk = fBm, 4 octaves, 0..1
    (setvar fq (make-point (* 6 (xcomp Pg)) (* 6 (ycomp Pg)) (* 0.5 (zcomp Pg)))) (setvar fa 0.5) (setvar fs 0) (setvar fw 0)
    (repeat (fo 4)
      (setvar fs (+ fs (* fa (noise fq)))) (setvar fw (+ fw fa))
      (setvar fa (* fa 0.5)) (setvar fq (+ (* fq 2.03) (make-point 17.3 5.1 9.7))))
    (setvar sk (+ 0.5 (* 1.37 (- (/ fs fw) 0.5))))
    (setvar base (* base (- 1 (* streak 0.55 (smoothstep 0.42 0.78 sk)))))
    ;; grime rising from the ground
    ;; sf = fBm, 4 octaves, 0..1
    (setvar fq (* Pg 2.3)) (setvar fa 0.5) (setvar fs 0) (setvar fw 0)
    (repeat (fo 4)
      (setvar fs (+ fs (* fa (noise fq)))) (setvar fw (+ fw fa))
      (setvar fa (* fa 0.5)) (setvar fq (+ (* fq 2.03) (make-point 17.3 5.1 9.7))))
    (setvar sf (+ 0.5 (* 1.37 (- (/ fs fw) 0.5))))
    (setvar gm (* grime (- 1 (smoothstep low (+ low grime-height (* 1.2 sf)) (zcomp Pg)))))
    (setvar base (mix base (make-color 0.035 0.033 0.030) (* 0.7 gm)))
    ;; rust specks
    ;; rf = fBm, 4 octaves, 0..1
    (setvar fq (* Pg 9)) (setvar fa 0.5) (setvar fs 0) (setvar fw 0)
    (repeat (fo 4)
      (setvar fs (+ fs (* fa (noise fq)))) (setvar fw (+ fw fa))
      (setvar fa (* fa 0.5)) (setvar fq (+ (* fq 2.03) (make-point 17.3 5.1 9.7))))
    (setvar rf (+ 0.5 (* 1.37 (- (/ fs fw) 0.5))))
    (setvar rr (smoothstep (- 0.97 rust) (- 1.03 rust) rf))
    (if (<= rust 0) (setvar rr 0))
    (setvar base (mix base (make-color 0.20 0.085 0.035) rr))
    (setvar rg (+ (* rg (- 1 rr)) (* 0.9 rr)))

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

(compile-shader krsiding-shader)
(append-shader krsiding-shader)
