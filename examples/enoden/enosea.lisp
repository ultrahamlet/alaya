;;; enosea.lisp
;;; 夕方の海。水平な板 (z 軸が上) に貼る。
;;; うねりとさざ波は法線だけで作り、距離に応じて細かい波を省く。
;;; shore-angle は汀線の向き (度)。0 なら x 軸が汀線で +y が沖。
;;; surf は砕け波の帯が始まる、原点からの沖向きの距離。surf-amount 0 で消える。

(setq enosea-shader
(make-shader enosea :keyword :surface
  (
   ((deep color) (make-color 0.010 0.038 0.046)) ((foam-color color) (make-color 0.70 0.70 0.68))
   ((shore-angle float) 0)
   ((wave float) 1)                                        ; wave height
   ((surf float) 72) ((surf-amount float) 1)
   ((calm float) 0.075)                                    ; roughness of the near water
   ((gloss float) 1)                                       ; strength of the sun glitter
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
    ((ca float) (cos (radians shore-angle))) ((sa float) (sin (radians shore-angle)))
    ((ha float) 0) ((hc float) 0) ((ax float) 0) ((ay float) 0) ((wy float) 0) ((tear float) 0)
    ((foam float) 0) ((wi float) 0) ((behind float) 0) ((run float) 0) ((len float) 0) ((fm float) 0)
    )
    ;; --- bump: finite differences of the height hh along two tangents
    (setvar eps (max 0.012 (* dist 0.0005))) (setvar bfade wave)
    (if (< (abs (zcomp Nb)) 0.9) (setvar tu (normalize (cross (make-point 0 0 1) Nb)))
                                 (setvar tu (normalize (cross (make-point 1 0 0) Nb))))
    (setvar tw (cross Nb tu))
    (repeat (bi 3)
      (setvar hq Pg)
      (if (= bi 1) (setvar hq (+ Pg (* tu eps))))
      (if (= bi 2) (setvar hq (+ Pg (* tw eps))))
      (setvar ha (- (* (xcomp hq) ca) (* (ycomp hq) sa))) (setvar hc (+ (* (xcomp hq) sa) (* (ycomp hq) ca)))
      (setvar hh (* 0.20 (sin (+ (* 0.42 hc) (* 0.07 ha) (* 2.2 (+ 0.5 (* 1.37 (- (noise (make-point (* 0.02 ha) (* 0.03 hc) 1.3)) 0.5))))))))
      (setvar hh (+ hh (* 0.34 (+ 0.5 (* 1.37 (- (noise (make-point (* 0.11 ha) (* 0.26 hc) 2.5)) 0.5))))
                       (* 0.15 (+ 0.5 (* 1.37 (- (noise (make-point (+ 4 (* 0.34 ha)) (* 0.75 hc) 7.5)) 0.5))))))
      (if (< dist 1600) (setvar hh (+ hh (* 0.052 (+ 0.5 (* 1.37 (- (noise (make-point (* 1.1 ha) (* 2 hc) 3.5)) 0.5)))))))
      (if (< dist 500) (setvar hh (+ hh (* 0.020 (+ 0.5 (* 1.37 (- (noise (make-point (* 3.1 ha) (* 4.7 hc) 5.5)) 0.5)))))))
      (if (< dist 200) (setvar hh (+ hh (* 0.006 (+ 0.5 (* 1.37 (- (noise (make-point (* 9 ha) (* 12 hc) 5.5)) 0.5)))))))
      (if (= bi 0) (setvar h0 hh))
      (if (= bi 1) (setvar hu hh)))          ; after the loop hh is the height along tw
    (setvar Nb (normalize (- Nb (* tu (/ (* bfade (- hu h0)) eps)) (* tw (/ (* bfade (- hh h0)) eps)))))

    (setvar base deep) (setvar rg (+ calm (* 0.10 (clamp (/ dist 2500) 0 1))))
    (setvar ax (- (* (xcomp Pg) ca) (* (ycomp Pg) sa))) (setvar ay (+ (* (xcomp Pg) sa) (* (ycomp Pg) ca)))
    ;; --- four rollers breaking on the beach, white water trailing landward
    (if (and (> surf-amount 0) (< dist 900))
      (progn
        ;; wy = fBm, 3 octaves, 0..1
        (setvar fq (make-point (* 0.018 ax) 3.3 2.2)) (setvar fa 0.5) (setvar fs 0) (setvar fw 0)
        (repeat (fo 3)
          (setvar fs (+ fs (* fa (noise fq)))) (setvar fw (+ fw fa))
          (setvar fa (* fa 0.5)) (setvar fq (+ (* fq 2.03) (make-point 17.3 5.1 9.7))))
        (setvar wy (+ 0.5 (* 1.37 (- (/ fs fw) 0.5))))
        (setvar wy (+ ay (* 18 (- wy 0.5))))
        ;; tear = fBm, 5 octaves, 0..1
        (setvar fq (make-point (* 0.09 ax) (* 0.35 ay) 6.4)) (setvar fa 0.5) (setvar fs 0) (setvar fw 0)
        (repeat (fo 5)
          (setvar fs (+ fs (* fa (noise fq)))) (setvar fw (+ fw fa))
          (setvar fa (* fa 0.5)) (setvar fq (+ (* fq 2.03) (make-point 17.3 5.1 9.7))))
        (setvar tear (+ 0.5 (* 1.37 (- (/ fs fw) 0.5))))
        (repeat (wi 4)
          (setvar behind (- (+ surf (* 17 wi) (* 3 wi wi)) wy))
          (setvar run (+ 0.5 (* 1.37 (- (noise (make-point (+ (* 0.012 ax) (* 7.3 wi)) (+ 0.4 wi) 9.2)) 0.5))))
          (setvar len (* (- 9 (* 1.4 wi)) run))
          (if (and (> behind 0) (< behind len))
            (setvar foam (max foam (* (- 1 (* 0.65 (/ behind len)))
                                      (smoothstep (+ 0.36 (* 0.05 wi)) (+ 0.60 (* 0.04 wi)) (+ run (* 0.55 (- tear 0.5)))))))))
        (setvar foam (* foam (smoothstep 0.30 0.62 (+ tear (* 0.35 (- (+ 0.5 (* 1.37 (- (noise (* Pg 2.7)) 0.5))) 0.5)) (* 0.2 foam)))))
        (setvar fm (* 0.55 (smoothstep 0.80 0.90 (+ 0.5 (* 1.37 (- (noise (make-point (* 0.10 ax) (* 0.5 ay) 11.4)) 0.5)))) (clamp (- 1 (/ dist 900)) 0 1)))
        (setvar foam (* surf-amount (max foam fm)))
        (setvar base (mix deep foam-color foam)) (setvar rg (+ (* rg (- 1 foam)) (* 0.8 foam)))))

    ;; --- light: Lambert and GGX for every lamp, then one blurred mirror ray
    (setvar rg (clamp rg 0.02 1)) (setvar mt (clamp mt 0 1))
    (setvar nv (clamp (dot Nb Ir) 0.02 1))
    (setvar fres (* (- 1 foam) (+ 0.02 (* 0.98 (pow (- 1 nv) 5)))))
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
          (setvar gl (* gloss (/ (* a2 nl) (* dn2 dn2 gv1 (+ nl (sqrt (+ a2 (* (- 1 a2) nl nl))))))))
          (setvar tint (+ (* (- 1 mt) (+ 0.02 (* (- 1 0.02) fh))) (* mt (+ base (* (- 1 base) fh)))))
          (setvar sumc (+ sumc (* Cl (+ (* base (- 1 mt) (- 1 fh) nl) (* tint gl))))))))
    (setvar krefl (* (- 1 (* rg rg)) (- 1 (* rg rg))))
    (setvar tint (+ (* (- 1 mt) fres) (* mt base)))
    ;; fine noise jitters the mirror ray inside a pixel, which blurs the reflection
    (setvar jit (noise (* Pg 7919) point))
    (setvar rdir (normalize (+ (reflect I Nb) (* (- jit (make-point 0.5 0.5 0.5)) (* 3 rg rg)))))
    (setvar rdir (make-point (xcomp rdir) (ycomp rdir) (max 0.004 (abs (zcomp rdir)))))   ; a wave hides the wave behind it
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

(compile-shader enosea-shader)
(append-shader enosea-shader)
