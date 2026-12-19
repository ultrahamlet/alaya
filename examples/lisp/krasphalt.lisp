;;; krasphalt.lisp
;;; enoasphalt.lisp に wet (濡れ) と marks (路面標示) を足したもの。wet 0、marks 0 で元と同じ。霧や雨上がりの夜の路面用。
;;; marks 1 で、路側線 (道 2 本ぶん、各 2 本)、分かれ目の先を回る線、停止線を、舗装の面そのものに描く (標示の形の面は要らない)。
;;; 位置はワールドの xy で与える。擦れは paint と同じ計算なので、文字など形で作った標示 (paint 1) と見た目がそろう。
;;; 海沿いの古いアスファルト。骨材、轍の照り、長いひび、亀甲ひび、油染み、路肩の砂、線路脇の錆色。
;;; paint を 1 にすると、同じ舗装の上に擦れた路面標示が載る。標示は「標示の形をした薄い面」に
;;; paint 1 の材質を貼って作る (路面と同じワールド座標で計算するので、剥げた所は下の舗装につながる)。
;;; 轍と路肩は y 方向に伸びる道路が前提。lane 0 / edge 0 で消える。

(setq krasphalt-shader
(make-shader krasphalt :keyword :surface
  (
   ((tone float) 1)                                        ; 0.6 = fresh trench repair
   ((crack float) 1) ((gator float) 1) ((oil float) 0.45)
   ((lane float) 0) ((lane-width float) 0.55)              ; wheel tracks at x = +-lane
   ((edge float) 0)                                        ; sand gathers beyond |x| = edge
   ((rust-wash float) 0)
   ((paint float) 0) ((wear float) 0.43)
   ((paint-color color) (make-color 0.66 0.64 0.585))
   ((bump-amount float) 1)
   ((marks float) 0)                                       ; 1 = draw the markings below on this surface (no geometry needed)
   ((ra-o point) (make-point 0 0 0)) ((ra-d point) (make-point 0 1 0))     ; road A: a point on its axis, its direction (unit, in xy)
   ((ra-c point) (make-point -1 1 0.15))                   ; offsets of its two lines to the right of the axis, line width
   ((ra-s point) (make-point 0 0 0))                       ; where line 1 and line 2 start along the axis, where both end
   ((rb-o point) (make-point 0 0 0)) ((rb-d point) (make-point 0 1 0))     ; road B, the same
   ((rb-c point) (make-point -1 1 0.15)) ((rb-s point) (make-point 0 0 0))
   ((tip-a point) (make-point 0 0 0)) ((tip-b point) (make-point 0 0 0)) ((tip-c point) (make-point 0 0 0))   ; curve joining two lines round the fork
   ((stop-a point) (make-point 0 0 0)) ((stop-b point) (make-point 0 0 0)) ((stop-w float) 0.45)              ; stop line
   ((wet float) 0.6)                                       ; 0 = dry, 1 = soaked: darker and glossier, in patches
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
    ((agg float) 0) ((agg2 float) 0) ((big float) 0) ((mid float) 0) ((gr float) 0) ((lanes float) 0)
    ((wx float) 0) ((wy float) 0) ((w2 float) 0) ((cw float) 0) ((ck float) 0) ((al float) 0) ((edg float) 0)
    ((cx float) 0) ((cy float) 0) ((gi float) 0) ((gj float) 0) ((gx float) 0) ((gy float) 0) ((px float) 0) ((py float) 0)
    ((d1 float) 0) ((d2 float) 0) ((dd float) 0) ((bx float) 0) ((by float) 0) ((qx float) 0) ((qy float) 0) ((hv float) 0)
    ((pw float) 0) ((mk float) 0) ((pm float) 0) ((aw float) 0) ((ms float) 0) ((mc float) 0) ((mh float) 0) ((bd float) 0) ((bk float) 0) ((t0 float) 0) ((t1 float) 0) ((x0 float) 0) ((y0 float) 0) ((x1 float) 0) ((y1 float) 0) ((ex float) 0) ((ey float) 0) ((tt float) 0) ((stn float) 0) ((ed float) 0) ((pc color) (make-color 0 0 0))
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
      (setvar hh (+ (* 0.0022 (+ 0.5 (* 1.37 (- (noise (* hq 95)) 0.5)))) (* 0.0030 (+ 0.5 (* 1.37 (- (noise (* hq 43)) 0.5)))) (* 0.010 (+ 0.5 (* 1.37 (- (noise (* hq 2.2)) 0.5))))))
      (if (= bi 0) (setvar h0 hh))
      (if (= bi 1) (setvar hu hh)))          ; after the loop hh is the height along tw
    (setvar Nb (normalize (- Nb (* tu (/ (* bfade (- hu h0)) eps)) (* tw (/ (* bfade (- hh h0)) eps)))))

    (setvar agg (+ 0.5 (* 1.37 (- (noise (* Pg 150)) 0.5)))) (setvar agg2 (+ 0.5 (* 1.37 (- (noise (* Pg 62)) 0.5))))
    ;; big = fBm, 5 octaves, 0..1
    (setvar fq (* Pg 0.55)) (setvar fa 0.5) (setvar fs 0) (setvar fw 0)
    (repeat (fo 5)
      (setvar fs (+ fs (* fa (noise fq)))) (setvar fw (+ fw fa))
      (setvar fa (* fa 0.5)) (setvar fq (+ (* fq 2.03) (make-point 17.3 5.1 9.7))))
    (setvar big (+ 0.5 (* 1.37 (- (/ fs fw) 0.5))))
    ;; mid = fBm, 4 octaves, 0..1
    (setvar fq (* Pg 4)) (setvar fa 0.5) (setvar fs 0) (setvar fw 0)
    (repeat (fo 4)
      (setvar fs (+ fs (* fa (noise fq)))) (setvar fw (+ fw fa))
      (setvar fa (* fa 0.5)) (setvar fq (+ (* fq 2.03) (make-point 17.3 5.1 9.7))))
    (setvar mid (+ 0.5 (* 1.37 (- (/ fs fw) 0.5))))
    (if (> lane 0)
      (setvar lanes (exp (* -3 (smoothstep 0 1 (/ (abs (- (abs (xcomp Pg)) lane)) lane-width))))))
    ;; --- binder and aggregate, polished in the wheel tracks
    (setvar gr (+ 0.060 (* 0.050 big) (* 0.030 (- mid 0.5)) (* 0.016 lanes)))
    (setvar gr (* tone (+ (* gr (+ 0.62 (* 0.75 agg2))) (* 0.11 (smoothstep 0.80 0.95 agg)))))
    (setvar base (make-color (* 1.04 gr) gr (* 0.94 gr)))
    (setvar rg (+ 0.80 (* -0.16 lanes) (* 0.12 agg2)))
    ;; --- cracks: long ones, and alligator cracking where the base failed
    ;; wx = fBm, 4 octaves, 0..1
    (setvar fq (* Pg 2.1)) (setvar fa 0.5) (setvar fs 0) (setvar fw 0)
    (repeat (fo 4)
      (setvar fs (+ fs (* fa (noise fq)))) (setvar fw (+ fw fa))
      (setvar fa (* fa 0.5)) (setvar fq (+ (* fq 2.03) (make-point 17.3 5.1 9.7))))
    (setvar wx (+ 0.5 (* 1.37 (- (/ fs fw) 0.5))))
    ;; wy = fBm, 4 octaves, 0..1
    (setvar fq (+ (* Pg 2.1) (make-point 9.2 2.4 4.6))) (setvar fa 0.5) (setvar fs 0) (setvar fw 0)
    (repeat (fo 4)
      (setvar fs (+ fs (* fa (noise fq)))) (setvar fw (+ fw fa))
      (setvar fa (* fa 0.5)) (setvar fq (+ (* fq 2.03) (make-point 17.3 5.1 9.7))))
    (setvar wy (+ 0.5 (* 1.37 (- (/ fs fw) 0.5))))
    (setvar w2 (+ 0.5 (* 1.37 (- (noise (* Pg 17)) 0.5))))
    (setvar wx (+ (xcomp Pg) (* 0.35 (- wx 0.5)) (* 0.05 w2))) (setvar wy (+ (ycomp Pg) (* 0.35 (- wy 0.5)) (* 0.05 w2)))
    (setvar cw (+ 0.004 (* 0.010 (+ 0.5 (* 1.37 (- (noise (* Pg 1.3)) 0.5))))))
    (if (> crack 0)
      (progn
        (setvar gr (* 0.42 wx)) (setvar al (* 0.30 wy))
        ;; edg = distance to the nearest cell border
        (setvar cx (floor gr)) (setvar cy (floor al)) (setvar d1 9) (setvar d2 9)
        (repeat (gj 3) (repeat (gi 3)
          (setvar gx (+ cx (- gi 1))) (setvar gy (+ cy (- gj 1)))
          (setvar hv (* 437.5453 (sin (+ (* gx 12.9898) (* gy 78.233) 2.1)))) (setvar px (+ gx (- hv (floor hv))))
          (setvar hv (* 274.8732 (sin (+ (* gx 39.3461) (* gy 11.135) 2.1)))) (setvar py (+ gy (- hv (floor hv))))
          (setvar dd (+ (* (- px gr) (- px gr)) (* (- py al) (- py al))))
          (if (< dd d1) (progn (setvar d2 d1) (setvar qx bx) (setvar qy by) (setvar d1 dd) (setvar bx px) (setvar by py))
            (if (< dd d2) (progn (setvar d2 dd) (setvar qx px) (setvar qy py))))))
        (setvar edg (/ (- d2 d1) (* 2 (sqrt (+ 0.000001 (* (- qx bx) (- qx bx)) (* (- qy by) (- qy by)))))))
        (setvar ck (* crack (- 1 (smoothstep (* 0.5 cw) (* 1.6 cw) (* 2.6 edg)))
                      (smoothstep 0.40 0.52 (+ 0.5 (* 1.37 (- (noise (+ (* Pg 0.75) (make-point 4.4 4.1 4.7))) 0.5))))))))
    (if (> gator 0)
      (progn
        ;; w2 = fBm, 3 octaves, 0..1
        (setvar fq (+ (* Pg 0.62) (make-point 2.2 7.6 1.4))) (setvar fa 0.5) (setvar fs 0) (setvar fw 0)
        (repeat (fo 3)
          (setvar fs (+ fs (* fa (noise fq)))) (setvar fw (+ fw fa))
          (setvar fa (* fa 0.5)) (setvar fq (+ (* fq 2.03) (make-point 17.3 5.1 9.7))))
        (setvar w2 (+ 0.5 (* 1.37 (- (/ fs fw) 0.5))))
        (setvar w2 (* gator (smoothstep 0.56 0.66 w2)))
        (if (> w2 0)
          (progn
            (setvar gr (* 5.5 wx)) (setvar al (* 5.5 wy))
            ;; edg = distance to the nearest cell border
            (setvar cx (floor gr)) (setvar cy (floor al)) (setvar d1 9) (setvar d2 9)
            (repeat (gj 3) (repeat (gi 3)
              (setvar gx (+ cx (- gi 1))) (setvar gy (+ cy (- gj 1)))
              (setvar hv (* 437.5453 (sin (+ (* gx 12.9898) (* gy 78.233) 5.3)))) (setvar px (+ gx (- hv (floor hv))))
              (setvar hv (* 274.8732 (sin (+ (* gx 39.3461) (* gy 11.135) 5.3)))) (setvar py (+ gy (- hv (floor hv))))
              (setvar dd (+ (* (- px gr) (- px gr)) (* (- py al) (- py al))))
              (if (< dd d1) (progn (setvar d2 d1) (setvar qx bx) (setvar qy by) (setvar d1 dd) (setvar bx px) (setvar by py))
                (if (< dd d2) (progn (setvar d2 dd) (setvar qx px) (setvar qy py))))))
            (setvar edg (/ (- d2 d1) (* 2 (sqrt (+ 0.000001 (* (- qx bx) (- qx bx)) (* (- qy by) (- qy by)))))))
            (setvar ck (max ck (* w2 (- 1 (smoothstep 0.003 0.011 (* 0.18 edg))))))))))
    ;; --- road markings drawn by the shader: two edge lines per road, the line round the tip of the fork, a stop line
    (setvar mk 0)
    (if (> marks 0)
      (progn
        (setvar aw (+ 0.006 (* dist 0.0007)))                 ; soft edge, wider far away so that thin lines do not flicker
        (setvar ms (+ (* (- (xcomp Pg) (xcomp ra-o)) (xcomp ra-d)) (* (- (ycomp Pg) (ycomp ra-o)) (ycomp ra-d))))
        (setvar mc (- (* (- (xcomp Pg) (xcomp ra-o)) (ycomp ra-d)) (* (- (ycomp Pg) (ycomp ra-o)) (xcomp ra-d))))
        (setvar mh (* 0.5 (zcomp ra-c)))
        (setvar mk (max mk (* (- 1 (smoothstep (- mh aw) (+ mh aw) (abs (- mc (xcomp ra-c))))) (smoothstep (- (xcomp ra-s) aw) (+ (xcomp ra-s) aw) ms) (- 1 (smoothstep (- (zcomp ra-s) aw) (+ (zcomp ra-s) aw) ms)))))
        (setvar mk (max mk (* (- 1 (smoothstep (- mh aw) (+ mh aw) (abs (- mc (ycomp ra-c))))) (smoothstep (- (ycomp ra-s) aw) (+ (ycomp ra-s) aw) ms) (- 1 (smoothstep (- (zcomp ra-s) aw) (+ (zcomp ra-s) aw) ms)))))
        (setvar ms (+ (* (- (xcomp Pg) (xcomp rb-o)) (xcomp rb-d)) (* (- (ycomp Pg) (ycomp rb-o)) (ycomp rb-d))))
        (setvar mc (- (* (- (xcomp Pg) (xcomp rb-o)) (ycomp rb-d)) (* (- (ycomp Pg) (ycomp rb-o)) (xcomp rb-d))))
        (setvar mh (* 0.5 (zcomp rb-c)))
        (setvar mk (max mk (* (- 1 (smoothstep (- mh aw) (+ mh aw) (abs (- mc (xcomp rb-c))))) (smoothstep (- (xcomp rb-s) aw) (+ (xcomp rb-s) aw) ms) (- 1 (smoothstep (- (zcomp rb-s) aw) (+ (zcomp rb-s) aw) ms)))))
        (setvar mk (max mk (* (- 1 (smoothstep (- mh aw) (+ mh aw) (abs (- mc (ycomp rb-c))))) (smoothstep (- (ycomp rb-s) aw) (+ (ycomp rb-s) aw) ms) (- 1 (smoothstep (- (zcomp rb-s) aw) (+ (zcomp rb-s) aw) ms)))))
        ;; the tip: distance to a quadratic curve, taken as 12 straight pieces
        (setvar bd 9)
        (repeat (bk 12)
          (setvar t0 (/ bk 12)) (setvar t1 (/ (+ bk 1) 12))
          (setvar x0 (+ (* (- 1 t0) (- 1 t0) (xcomp tip-a)) (* 2 t0 (- 1 t0) (xcomp tip-b)) (* t0 t0 (xcomp tip-c)))) (setvar y0 (+ (* (- 1 t0) (- 1 t0) (ycomp tip-a)) (* 2 t0 (- 1 t0) (ycomp tip-b)) (* t0 t0 (ycomp tip-c))))
          (setvar x1 (+ (* (- 1 t1) (- 1 t1) (xcomp tip-a)) (* 2 t1 (- 1 t1) (xcomp tip-b)) (* t1 t1 (xcomp tip-c)))) (setvar y1 (+ (* (- 1 t1) (- 1 t1) (ycomp tip-a)) (* 2 t1 (- 1 t1) (ycomp tip-b)) (* t1 t1 (ycomp tip-c))))
          (setvar ex (- x1 x0)) (setvar ey (- y1 y0))
          (setvar tt (clamp (/ (+ (* (- (xcomp Pg) x0) ex) (* (- (ycomp Pg) y0) ey)) (+ 0.000001 (* ex ex) (* ey ey))) 0 1))
          (setvar ex (- (xcomp Pg) (+ x0 (* tt ex)))) (setvar ey (- (ycomp Pg) (+ y0 (* tt ey))))
          (setvar tt (sqrt (+ (* ex ex) (* ey ey))))
          (if (< tt bd) (setvar bd tt)))
        (setvar mh (* 0.5 (zcomp ra-c)))
        (setvar mk (max mk (- 1 (smoothstep (- mh aw) (+ mh aw) bd))))
        ;; the stop line: a bar from stop-a to stop-b
        (setvar ex (- (xcomp stop-b) (xcomp stop-a))) (setvar ey (- (ycomp stop-b) (ycomp stop-a)))
        (setvar tt (sqrt (+ 0.000001 (* ex ex) (* ey ey)))) (setvar ex (/ ex tt)) (setvar ey (/ ey tt))
        (setvar ms (+ (* (- (xcomp Pg) (xcomp stop-a)) ex) (* (- (ycomp Pg) (ycomp stop-a)) ey)))
        (setvar mc (- (* (- (xcomp Pg) (xcomp stop-a)) ey) (* (- (ycomp Pg) (ycomp stop-a)) ex)))
        (setvar mh (* 0.5 stop-w))
        (setvar mk (max mk (* (- 1 (smoothstep (- mh aw) (+ mh aw) (abs mc))) (smoothstep (- 0 aw) aw ms) (- 1 (smoothstep (- tt aw) (+ tt aw) ms)))))
        (setvar mk (* mk marks))))
    (setvar pm (max paint mk))
    ;; --- worn paint
    (if (> pm 0)
      (progn
        ;; pw = fBm, 4 octaves, 0..1
        (setvar fq (* Pg 1.7)) (setvar fa 0.5) (setvar fs 0) (setvar fw 0)
        (repeat (fo 4)
          (setvar fs (+ fs (* fa (noise fq)))) (setvar fw (+ fw fa))
          (setvar fa (* fa 0.5)) (setvar fq (+ (* fq 2.03) (make-point 17.3 5.1 9.7))))
        (setvar pw (+ 0.5 (* 1.37 (- (/ fs fw) 0.5))))
        (setvar pw (+ (* 0.52 pw) (* 0.28 (+ 0.5 (* 1.37 (- (noise (* Pg 75)) 0.5)))) (* 0.20 (+ 0.5 (* 1.37 (- (noise (* Pg 21)) 0.5))))))
        (setvar pw (* pm (smoothstep (- wear 0.07) (+ wear 0.07) pw) (- 1 (* 0.85 ck))))
        (if (> agg2 0.90) (setvar pw (* 0.35 pw)))
        (setvar pc (* paint-color (+ 0.72 (* 0.36 mid))))
        (setvar base (mix base pc pw)) (setvar rg (+ (* rg (- 1 pw)) (* 0.58 pw)))))
    ;; --- oil, kerb dust, rust washed off the rails
    ;; stn = fBm, 4 octaves, 0..1
    (setvar fq (+ (* Pg 1.15) (make-point 5.3 1.2 8.4))) (setvar fa 0.5) (setvar fs 0) (setvar fw 0)
    (repeat (fo 4)
      (setvar fs (+ fs (* fa (noise fq)))) (setvar fw (+ fw fa))
      (setvar fa (* fa 0.5)) (setvar fq (+ (* fq 2.03) (make-point 17.3 5.1 9.7))))
    (setvar stn (+ 0.5 (* 1.37 (- (/ fs fw) 0.5))))
    (setvar stn (smoothstep 0.62 0.80 stn))
    (setvar base (* base (- 1 (* oil stn)))) (setvar rg (- rg (* 0.16 stn)))
    (if (> edge 0) (setvar ed (smoothstep (- edge 0.45) (+ edge 0.45) (+ (abs (xcomp Pg)) (* 0.5 mid)))))
    (setvar base (mix base (* (make-color 0.21 0.165 0.11) (+ 0.7 (* 0.6 agg2))) (* 0.55 ed)))
    (setvar base (mix base (make-color 0.15 0.075 0.038) (* rust-wash big)))
    (setvar base (* base (- 1 (* 0.86 ck))))

    ;; --- light: Lambert and GGX for every lamp, then one blurred mirror ray
    ;; --- damp road: darker, and the lamps streak on it
    (setvar rg (* rg (- 1 (* 0.62 wet (+ 0.45 (* 0.55 (smoothstep 0.3 0.7 (noise (* Pg 0.7)))))))))
    (setvar base (* base (- 1 (* 0.35 wet))))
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

(compile-shader krasphalt-shader)
(append-shader krasphalt-shader)
