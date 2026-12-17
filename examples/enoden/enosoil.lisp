;;; enosoil.lisp
;;; 土、砂、遠景の島、床下機器、屋根など、つやのない地の色。色は材質の (color ..)。
;;; grow を上げると cover-color (苔や草) がまだらに載る。
;;; scale は模様の細かさ (1/m)、bump-size は凹凸の高さ (m)。島のような遠景は scale 0.05、bump-size 5 にする。

(setq enosoil-shader
(make-shader enosoil :keyword :surface
  (
   ((scale float) 7) ((contrast float) 0.9) ((rough float) 0.95)
   ((grow float) 0) ((cover-color color) (make-color 0.065 0.080 0.025))
   ((bump-amount float) 1) ((bump-size float) 0.012)
   ((shore float) -100000) ((shore-color color) (make-color 0.12 0.10 0.08))   ; bare rock below this height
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
    ((gv float) 0) ((cv float) 0)
    )
    ;; --- bump: finite differences of the height hh along two tangents
    (setvar eps (max (/ 0.03 scale) (* dist 0.0005))) (setvar bfade bump-amount)
    (if (< (abs (zcomp Nb)) 0.9) (setvar tu (normalize (cross (make-point 0 0 1) Nb)))
                                 (setvar tu (normalize (cross (make-point 1 0 0) Nb))))
    (setvar tw (cross Nb tu))
    (repeat (bi 3)
      (setvar hq Pg)
      (if (= bi 1) (setvar hq (+ Pg (* tu eps))))
      (if (= bi 2) (setvar hq (+ Pg (* tw eps))))
      (setvar hh (* bump-size (+ (* 0.53 (+ 0.5 (* 1.37 (- (noise (* hq (* scale 1.7))) 0.5)))) (* 0.27 (+ 0.5 (* 1.37 (- (noise (* hq (* scale 3.45))) 0.5)))) (* 0.13 (+ 0.5 (* 1.37 (- (noise (* hq (* scale 7))) 0.5)))))))
      (if (= bi 0) (setvar h0 hh))
      (if (= bi 1) (setvar hu hh)))          ; after the loop hh is the height along tw
    (setvar Nb (normalize (- Nb (* tu (/ (* bfade (- hu h0)) eps)) (* tw (/ (* bfade (- hh h0)) eps)))))
    ;; gv = fBm, 5 octaves, 0..1
    (setvar fq (* Pg scale)) (setvar fa 0.5) (setvar fs 0) (setvar fw 0)
    (repeat (fo 5)
      (setvar fs (+ fs (* fa (noise fq)))) (setvar fw (+ fw fa))
      (setvar fa (* fa 0.5)) (setvar fq (+ (* fq 2.03) (make-point 17.3 5.1 9.7))))
    (setvar gv (+ 0.5 (* 1.37 (- (/ fs fw) 0.5))))
    (setvar base (* Cs (+ (- 0.9 (* 0.5 contrast)) (* contrast gv)))) (setvar rg rough)
    (if (> grow 0)
      (progn
        ;; cv = fBm, 4 octaves, 0..1
        (setvar fq (* Pg (* scale 0.17))) (setvar fa 0.5) (setvar fs 0) (setvar fw 0)
        (repeat (fo 4)
          (setvar fs (+ fs (* fa (noise fq)))) (setvar fw (+ fw fa))
          (setvar fa (* fa 0.5)) (setvar fq (+ (* fq 2.03) (make-point 17.3 5.1 9.7))))
        (setvar cv (+ 0.5 (* 1.37 (- (/ fs fw) 0.5))))
        (setvar base (mix base cover-color (* grow (smoothstep 0.45 0.62 cv))))))
    (if (< (zcomp Pg) shore) (setvar base shore-color))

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

(compile-shader enosoil-shader)
(append-shader enosoil-shader)
