;;; enopaint.lisp
;;; 塩害で傷んだ塗装金属。錆、錆のにじみ、塩の白浮き、雨だれ。色は材質の (color ..) を使う。
;;; band を 0 より大きくすると、band-axis 方向に band-color との縞になる (踏切の黄黒)。
;;; band は 1 m あたりの縞の組の数。

(setq enopaint-shader
(make-shader enopaint :keyword :surface
  (
   ((rough float) 0.42)
   ((band float) 0) ((band-axis point) (make-point 0 0 1)) ((band-color color) (make-color 0.022 0.021 0.020))
   ((streak float) 0)
   ((rust float) 0.33)          ; 0 = none, 0.5 = half covered
   ((rust-scale float) 6)       ; larger = smaller patches
   ((salt float) 0.3)           ; white salt bloom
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
    ((rf float) 0) ((rr float) 0) ((rh float) 0) ((rv float) 0) ((sf float) 0) ((rustc color) (make-color 0 0 0))
    ((bb float) 0) ((sk float) 0)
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
      (setvar hh (+ (* 0.0005 (+ 0.5 (* 1.37 (- (noise (* hq 38)) 0.5)))) (* 0.00026 (+ 0.5 (* 1.37 (- (noise (* hq 77)) 0.5))))))
      (if (= bi 0) (setvar h0 hh))
      (if (= bi 1) (setvar hu hh)))          ; after the loop hh is the height along tw
    (setvar Nb (normalize (- Nb (* tu (/ (* bfade (- hu h0)) eps)) (* tw (/ (* bfade (- hh h0)) eps)))))
    (setvar base Cs) (setvar rg rough)
    (if (> band 0)
      (progn (setvar bb (* band (dot Pg band-axis))) (setvar bb (- bb (floor bb)))
             (if (>= bb 0.5) (setvar base band-color))))
    (if (> streak 0)
      (progn
        ;; sk = fBm, 4 octaves, 0..1
        (setvar fq (make-point (* 6 (xcomp Pg)) (* 6 (ycomp Pg)) (* 0.8 (zcomp Pg)))) (setvar fa 0.5) (setvar fs 0) (setvar fw 0)
        (repeat (fo 4)
          (setvar fs (+ fs (* fa (noise fq)))) (setvar fw (+ fw fa))
          (setvar fa (* fa 0.5)) (setvar fq (+ (* fq 2.03) (make-point 17.3 5.1 9.7))))
        (setvar sk (+ 0.5 (* 1.37 (- (/ fs fw) 0.5))))
        (setvar base (* base (- 1 (* streak (smoothstep 0.45 0.75 sk)))))))
    ;; --- rust: a halo of stained paint, then flaking rust
    ;; rf = fBm, 5 octaves, 0..1
    (setvar fq (* Pg rust-scale)) (setvar fa 0.5) (setvar fs 0) (setvar fw 0)
    (repeat (fo 5)
      (setvar fs (+ fs (* fa (noise fq)))) (setvar fw (+ fw fa))
      (setvar fa (* fa 0.5)) (setvar fq (+ (* fq 2.03) (make-point 17.3 5.1 9.7))))
    (setvar rf (+ 0.5 (* 1.37 (- (/ fs fw) 0.5))))
    (setvar rf (+ rf (* 0.18 (- (+ 0.5 (* 1.37 (- (noise (* Pg (* rust-scale 9))) 0.5))) 0.5))))
    (setvar rr (smoothstep (- 0.94 rust) (- 1.05 rust) rf))
    (setvar rh (* (smoothstep (- 0.80 rust) (- 1 rust) rf) (- 1 rr)))
    (setvar rv (+ 0.5 (* 1.37 (- (noise (* Pg 160)) 0.5))))
    (setvar rustc (mix (make-color 0.20 0.065 0.022) (make-color 0.36 0.15 0.055) rv))
    (setvar base (mix base (* base (make-color 0.80 0.60 0.42)) (* 0.8 rh)))
    (setvar base (mix base rustc rr))
    (setvar rg (+ (* rg (- 1 rr)) (* 0.92 rr)))
    (setvar mt (* mt (- 1 rr)))
    ;; --- salt bloom
    ;; sf = fBm, 4 octaves, 0..1
    (setvar fq (make-point (* 3.1 (xcomp Pg)) (* 3.1 (ycomp Pg)) (* 1.2 (zcomp Pg)))) (setvar fa 0.5) (setvar fs 0) (setvar fw 0)
    (repeat (fo 4)
      (setvar fs (+ fs (* fa (noise fq)))) (setvar fw (+ fw fa))
      (setvar fa (* fa 0.5)) (setvar fq (+ (* fq 2.03) (make-point 17.3 5.1 9.7))))
    (setvar sf (+ 0.5 (* 1.37 (- (/ fs fw) 0.5))))
    (setvar sf (+ sf (* 0.25 (- (+ 0.5 (* 1.37 (- (noise (* Pg 60)) 0.5))) 0.5))))
    (setvar sf (* salt (smoothstep 0.48 0.74 sf)))
    (setvar base (mix base (make-color 0.62 0.60 0.56) sf))
    (setvar rg (+ (* rg (- 1 sf)) (* 0.9 sf)))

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

(compile-shader enopaint-shader)
(append-shader enopaint-shader)
