;;; enowindow.lisp
;;; 電車の窓ガラス。板 1 枚に貼ると、空の映り込みの奥に灯りのついた車内が見える。
;;; 車内は面の裏に仮想の箱を置いて計算する (実物の内装は不要。面の裏側は実際には見えない)。
;;; 本当に向こうが透けるガラスが要るときは、材質の (ior 1.5) と厚みのある板を使う。
;;; floor-z / ceiling-z は車内の床と天井の高さ、room は向かいの窓までの奥行き (m)。
;;; angle は車体の向き (度)。outside は向かいの窓の外の色、interior は車内の明るさ。

(setq enowindow-shader
(make-shader enowindow :keyword :surface
  (
   ((floor-z float) 0.92) ((ceiling-z float) 2.80) ((room float) 2.3) ((angle float) 0)
   ((interior float) 1) ((lamp color) (make-color 1.00 0.78 0.47))
   ((wall-color color) (make-color 0.74 0.55 0.27)) ((seat-color color) (make-color 0.014 0.125 0.060))
   ((outside color) (make-color 1.05 0.72 0.45))
   ((pane-pitch float) 1.085) ((sill float) 0.78) ((head float) 1.70)   ; far windows, above the floor
   ((people float) 1) ((dirt float) 0.06)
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
    ((dd float) 0) ((tb float) 0) ((th float) 0) ((zz float) 0) ((al float) 0) ((frac float) 0) ((dn float) 0)
    ((room-c color) (make-color 0 0 0)) ((hitp point) (make-point 0 0 0)) ((glowl float) 0) ((sm float) 0) ((kind float) 0)
    )
    (setvar dd (max 0.06 (- 0 (dot I Nb)))) (setvar tb (/ room dd)) (setvar dn (zcomp I))
    ;; --- which side of the box does the ray reach first?  0 far wall, 1 ceiling, 2 floor
    (if (> dn 0.0001)
      (progn (setvar th (max 0 (/ (- ceiling-z (zcomp Pg)) dn)))
             (if (< th tb) (progn (setvar tb th) (setvar kind 1)))))
    (if (< dn -0.0001)
      (progn (setvar th (max 0 (/ (- floor-z (zcomp Pg)) dn)))
             (if (< th tb) (progn (setvar tb th) (setvar kind 2)))))
    (setvar hitp (+ Pg (* I tb))) (setvar zz (- (zcomp hitp) floor-z)) (setvar frac (/ (* tb dd) room))
    (setvar al (- (* (xcomp hitp) (cos (radians angle))) (* (ycomp hitp) (sin (radians angle)))))
    (setvar glowl (exp (* -1.1 (- (- ceiling-z floor-z) zz))))         ; brighter near the lamps
    (if (= kind 0)
      (progn
        (setvar room-c (* wall-color lamp (+ 0.34 (* 0.60 glowl))))
        (setvar th (/ al pane-pitch)) (setvar th (- th (floor th)))
        (if (and (> zz sill) (< zz head) (> th 0.07) (< th 0.93)) (setvar room-c outside))
        (if (and (> zz (+ sill 0.44)) (< zz (+ sill 0.475))) (setvar room-c (* room-c 0.25)))   ; sash bar
        (if (< zz (- sill 0.02)) (setvar room-c (* seat-color lamp 1.2)))))                      ; seat backs
    (if (= kind 1)
      (progn
        (setvar room-c (* wall-color lamp 0.75))
        (setvar th (/ al 1.5)) (setvar th (- th (floor th)))
        (if (and (< (abs (- (abs (- frac 0.5)) 0.18)) 0.035) (> th 0.13) (< th 0.87)) (setvar room-c (* lamp 7)))))
    (if (= kind 2) (setvar room-c (make-color 0.05 0.035 0.02)))
    ;; --- strap rings and seated passengers on a plane half way in
    (setvar hitp (+ Pg (* I (/ (* 0.55 room) dd)))) (setvar zz (- (zcomp hitp) floor-z))
    (setvar al (- (* (xcomp hitp) (cos (radians angle))) (* (ycomp hitp) (sin (radians angle)))))
    (setvar th (/ al 0.42)) (setvar th (* 0.42 (- (- th (floor th)) 0.5)))
    (setvar sm (sqrt (+ (* th th) (* (- zz 1.30) (- zz 1.30)))))
    (if (and (> sm 0.036) (< sm 0.055)) (setvar room-c (* wall-color lamp 1.1)))
    (if (> people 0)
      (progn
        (setvar th (/ al 0.62)) (setvar sm (sin (+ 1.7 (* 91.7 (floor th)))))     ; one seat in three is taken
        (setvar th (* 0.62 (- (- th (floor th)) 0.5)))
        (if (> sm (- 1 (* 0.66 people)))
          (progn
            (if (< (+ (* 33 th th) (* 14 (- zz 0.62) (- zz 0.62))) 1) (setvar room-c (make-color 0.030 0.026 0.028)))
            (if (< (+ (* 118 th th) (* 64 (- zz 1.02) (- zz 1.02))) 1) (setvar room-c (make-color 0.055 0.036 0.026)))))))
    ;; --- the pane itself
    ;; sm = fBm, 3 octaves, 0..1
    (setvar fq (* Pg 7)) (setvar fa 0.5) (setvar fs 0) (setvar fw 0)
    (repeat (fo 3)
      (setvar fs (+ fs (* fa (noise fq)))) (setvar fw (+ fw fa))
      (setvar fa (* fa 0.5)) (setvar fq (+ (* fq 2.03) (make-point 17.3 5.1 9.7))))
    (setvar sm (+ 0.5 (* 1.37 (- (/ fs fw) 0.5))))
    (setvar base (* (make-color 0.62 0.60 0.56) (* dirt sm)))
    (setvar emi (* room-c (* interior 0.86))) (setvar rg 0.05)

    ;; --- light: Lambert and GGX for every lamp, then one blurred mirror ray
    (setvar rg (clamp rg 0.02 1)) (setvar mt (clamp mt 0 1))
    (setvar nv (clamp (dot Nb Ir) 0.02 1))
    (setvar fres (/ (* 2 (+ 0.04 (* 0.96 (pow (- 1 nv) 5)))) (+ 1.04 (* 0.96 (pow (- 1 nv) 5)))))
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
    (setvar Ci (+ (* emi (- 1 fres)) sumc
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

(compile-shader enowindow-shader)
(append-shader enowindow-shader)
