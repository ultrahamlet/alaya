;;; enoconcrete.lisp
;;; 潮風にさらされたコンクリート。気泡、縦の雨だれ、苔、錆汁。擁壁、縁石、電柱用。
;;; 雨だれは angle (度) 方向の壁に沿って並ぶ。電柱のような丸い物は streak を 0.3、moss と stain を 0 にする。

(setq enoconcrete-shader
(make-shader enoconcrete :keyword :surface
  (
   ((tone float) 1) ((streak float) 0.58) ((moss float) 0.62) ((stain float) 0.42) ((angle float) 0)
   ((bump-amount float) 1)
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
    ((big float) 0) ((fine float) 0) ((pit float) 0) ((gr float) 0) ((al float) 0)
    ((sk float) 0) ((ms float) 0) ((stn float) 0) ((upf float) 1)
    )
    ;; --- bump: finite differences of the height hh along two tangents
    (setvar eps (max 0.0025 (* dist 0.0005))) (setvar bfade (/ bump-amount (+ 1 (* dist 0.035))))
    (if (< (abs (zcomp Nb)) 0.9) (setvar tu (normalize (cross (make-point 0 0 1) Nb)))
                                 (setvar tu (normalize (cross (make-point 1 0 0) Nb))))
    (setvar tw (cross Nb tu))
    (repeat (bi 3)
      (setvar hq Pg)
      (if (= bi 1) (setvar hq (+ Pg (* tu eps))))
      (if (= bi 2) (setvar hq (+ Pg (* tw eps))))
      (setvar fq (* hq 14))
      (setvar hh (+ (* 0.0016 (+ 0.5 (* 1.37 (- (noise (* hq 130)) 0.5)))) (* 0.0018 (+ 0.5 (* 1.37 (- (noise fq) 0.5)))) (* 0.0009 (+ 0.5 (* 1.37 (- (noise (* fq 2.03)) 0.5))))))
      (if (= bi 0) (setvar h0 hh))
      (if (= bi 1) (setvar hu hh)))          ; after the loop hh is the height along tw
    (setvar Nb (normalize (- Nb (* tu (/ (* bfade (- hu h0)) eps)) (* tw (/ (* bfade (- hh h0)) eps)))))
    ;; big = fBm, 5 octaves, 0..1
    (setvar fq (* Pg 1.3)) (setvar fa 0.5) (setvar fs 0) (setvar fw 0)
    (repeat (fo 5)
      (setvar fs (+ fs (* fa (noise fq)))) (setvar fw (+ fw fa))
      (setvar fa (* fa 0.5)) (setvar fq (+ (* fq 2.03) (make-point 17.3 5.1 9.7))))
    (setvar big (+ 0.5 (* 1.37 (- (/ fs fw) 0.5))))
    (setvar fine (+ 0.5 (* 1.37 (- (noise (* Pg 120)) 0.5)))) (setvar pit (+ 0.5 (* 1.37 (- (noise (* Pg 34)) 0.5)))) (setvar pit (smoothstep 0.80 0.90 pit))
    (setvar gr (* tone (+ 0.23 (* 0.12 big) (* 0.06 (- fine 0.5)))))
    (setvar base (make-color (* 1.03 gr) gr (* 0.92 gr))) (setvar rg 0.90)
    (setvar al (- (* (xcomp Pg) (cos (radians angle))) (* (ycomp Pg) (sin (radians angle)))))
    ;; sk = fBm, 4 octaves, 0..1
    (setvar fq (make-point (* 5.5 al) 2.3 (* 0.35 (zcomp Pg)))) (setvar fa 0.5) (setvar fs 0) (setvar fw 0)
    (repeat (fo 4)
      (setvar fs (+ fs (* fa (noise fq)))) (setvar fw (+ fw fa))
      (setvar fa (* fa 0.5)) (setvar fq (+ (* fq 2.03) (make-point 17.3 5.1 9.7))))
    (setvar sk (+ 0.5 (* 1.37 (- (/ fs fw) 0.5))))
    (if (> (abs (zcomp N)) 0.6) (setvar upf 0.35))
    (setvar base (* base (- 1 (* streak upf (smoothstep 0.50 0.72 sk)))))
    ;; ms = fBm, 5 octaves, 0..1
    (setvar fq (+ (* Pg 2.6) (make-point 3.3 8.2 2.6))) (setvar fa 0.5) (setvar fs 0) (setvar fw 0)
    (repeat (fo 5)
      (setvar fs (+ fs (* fa (noise fq)))) (setvar fw (+ fw fa))
      (setvar fa (* fa 0.5)) (setvar fq (+ (* fq 2.03) (make-point 17.3 5.1 9.7))))
    (setvar ms (+ 0.5 (* 1.37 (- (/ fs fw) 0.5))))
    (setvar ms (* moss (smoothstep 0.50 0.70 (+ ms (* 0.10 (abs (zcomp N)))))))
    (setvar base (mix base (* (make-color 0.060 0.080 0.030) (+ 0.7 (* 0.8 fine))) ms))
    ;; stn = fBm, 4 octaves, 0..1
    (setvar fq (make-point (* 2.1 al) 5.4 (* 0.3 (zcomp Pg)))) (setvar fa 0.5) (setvar fs 0) (setvar fw 0)
    (repeat (fo 4)
      (setvar fs (+ fs (* fa (noise fq)))) (setvar fw (+ fw fa))
      (setvar fa (* fa 0.5)) (setvar fq (+ (* fq 2.03) (make-point 17.3 5.1 9.7))))
    (setvar stn (+ 0.5 (* 1.37 (- (/ fs fw) 0.5))))
    (setvar base (mix base (make-color 0.24 0.11 0.05) (* stain (smoothstep 0.64 0.76 stn))))
    (setvar base (* base (- 1 (* 0.5 pit))))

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

(compile-shader enoconcrete-shader)
(append-shader enoconcrete-shader)
