;;; krroom.lisp
;;; 夜、灯りのついた部屋の窓。板 1 枚に貼ると、カーテンのひだ、天井灯、家具の影、中桟、窓ごとの色の違いまで描く。
;;; on = 0 で消えた暗いガラス、1 で点灯 (動画ではこの値をコマごとに変える)。lamp = 灯りの色、power = 明るさ。
;;; origin = 並びの左下の角、u-axis = 壁に沿った横の向き、pane = 窓の並ぶ間隔 (m)、width = そのうち窓の占める割合、
;;; height = 窓の高さ (m)、storey = 階の高さ (m。階ごとに別の部屋にする)。curtain = カーテンの引かれ具合 (0 = なし)。
;;; lit = 灯りのついている窓の割合 (0..1。窓ごとに決まった順でともるので、動画でこの値を上げていくと 1 つずつともる)。
;;; cap = 跳ね返った光で見たときの明るさの上限 (暗い夜景で白い点のノイズを防ぐ)。

(setq krroom-shader
(make-shader krroom :keyword :surface
  (
   ((on float) 1) ((lamp color) (make-color 1 0.72 0.40)) ((power float) 1.5) ((cap float) 0.3)
   ((origin point) (make-point 0 0 0)) ((u-axis point) (make-point 1 0 0))
   ((pane float) 1.8) ((width float) 1) ((height float) 1.2) ((storey float) 2.9)
   ((curtain float) 0.6) ((lit float) 1) ((seed float) 0)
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
    ((pu float) 0) ((cu float) 0) ((cv float) 0) ((lu float) 0) ((lv float) 0) ((r1 float) 0) ((r2 float) 0) ((r3 float) 0) ((r4 float) 0) ((sh float) 0) ((cw float) 0) ((seen float) 0) 
    )
    (setvar base (make-color 0.012 0.014 0.016)) (setvar rg 0.14)
    (setvar pu (/ (dot (- Pg origin) (normalize u-axis)) pane))
    (setvar cu (floor pu)) (setvar lu (/ (- pu cu) width))
    (setvar cv (floor (/ (- (zcomp Pg) (zcomp origin)) storey)))
    (setvar lv (clamp (/ (- (- (zcomp Pg) (zcomp origin)) (* cv storey)) height) 0 1))
    (setvar r1 (clamp (+ 0.5 (* 2.7 (- (noise (make-point (+ (* 7.31 cu) seed 0.5) (+ (* 3.17 cv) 0.5) 1.9)) 0.5))) 0 1))
    (setvar r2 (clamp (+ 0.5 (* 2.7 (- (noise (make-point (+ (* 5.13 cu) seed 0.5) (+ (* 9.71 cv) 0.5) 7.3)) 0.5))) 0 1))
    (setvar r3 (clamp (+ 0.5 (* 2.7 (- (noise (make-point (+ (* 3.77 cu) seed 0.5) (+ (* 6.11 cv) 0.5) 3.1)) 0.5))) 0 1))
    ;; the room: brighter under the ceiling lamp, furniture dark along the bottom
    (setvar sh (+ 0.30 (* 0.70 (smoothstep 0.35 1.0 lv))))
    (setvar cw (noise (make-point (* pu 3.1) (+ cv 0.5) (+ seed 2.2))))
    (if (< lv (+ 0.22 (* 0.30 cw))) (setvar sh (* sh 0.22)))
    (setvar sh (+ sh (* 1.6 (- 1 (smoothstep 0.0 0.14 (sqrt (+ (* (- lu (+ 0.3 (* 0.4 r2))) (- lu (+ 0.3 (* 0.4 r2)))) (* (- lv 0.90) (- lv 0.90)))))))))
    ;; the curtain: drawn from one side, lit from behind, with folds
    (setvar cw (clamp (* curtain (+ 0.3 (* 1.3 r1))) 0 1))
    (if (> r3 0.5) (setvar lu (- 1 lu)))
    (if (< lu cw) (setvar sh (* 0.55 (+ 0.70 (* 0.30 (noise (make-point (* lu pane width 42) 0.5 (+ cu cv seed))))))))
    (if (> r3 0.5) (setvar lu (- 1 lu)))
    ;; frame and the bar between the sashes
    (if (< (abs (- lu 0.5)) (/ 0.02 (* pane width))) (setvar sh (* sh 0.04)))
    (setvar sh (* sh (smoothstep 0.0 0.02 lu) (smoothstep 0.0 0.02 (- 1 lu)) (smoothstep 0.0 0.03 lv) (smoothstep 0.0 0.03 (- 1 lv))))
    (setvar r4 (clamp (+ 0.5 (* 2.7 (- (noise (make-point (+ (* 8.29 cu) seed 0.5) (+ (* 4.43 cv) 0.5) 5.7)) 0.5))) 0 1))
    (setvar sh (* sh (smoothstep (* 0.94 r4) (+ (* 0.94 r4) 0.06) lit)))   ; this window comes on when lit passes its own number
    (setvar seen 1)
    (setvar hv3 (- (normalize (- Pg E)) I))                  ; not zero when met by bounced light:
    (if (and (> (length hv3) 0.00004) (> power cap)) (setvar seen (/ cap power)))   ; cap it there, or it sparkles
    (setvar emi (* (mix lamp (make-color 0.95 0.90 0.80) (* 0.7 r2)) (* power on sh seen)))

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

(compile-shader krroom-shader)
(append-shader krroom-shader)
