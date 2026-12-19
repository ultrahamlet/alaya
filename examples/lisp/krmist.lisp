;;; krmist.lisp
;;; 夜の路地の霧 (:volume)。シーンの (volume ..) に付ける。enohaze.lisp と同じ使い方で、風に引き伸ばされた濃淡の流れを足したもの。
;;; density = いちばん濃い所の 1 m あたりの濃さ、base / falloff = この高さから上へ薄くなる。
;;; wisp = 流れの強さ (0 = 一様、1 = 切れ切れ)、wisp-size = 流れの太さ (m)、flow = 流れる向き、stretch = その向きへの伸び (倍)。
;;; drift = 模様をずらす (動画では flow の向きに少しずつ動かすと、霧が流れる)。low = 地面近くにたまる層の濃さ (density に足す倍率)、
;;; low-height = その層の厚み (m)。edge-width = 箱の端で消える幅。
(defvar krmist-shader)
(setq krmist-shader
 (make-shader krmist :keyword :volume
  (((density float) 0.014)
   ((base float) 0.0)
   ((falloff float) 80.0)
   ((wisp float) 0.6)
   ((wisp-size float) 5.0)
   ((flow point) (make-point 1 0.3 0))
   ((stretch float) 4.0)
   ((drift point) (make-point 0 0 0))
   ((low float) 0.6)
   ((low-height float) 1.5)
   ((edge-width float) 0.05)
   ((albedo color) (make-color 0.96 0.95 0.94)))
  (enter (((lift float) 0.0) ((puff float) 0.0) ((edge float) 0.0) ((along float) 0.0)
          ((fd point) (make-point 1 0 0)) ((qq point) (make-point 0 0 0)))
    (setvar lift (max 0 (- (zcomp Pg) base)))
    ;; squeeze the pattern along the wind, so the wisps come out long
    (setvar fd (normalize flow))
    (setvar qq (- Pg drift))
    (setvar along (dot qq fd))
    (setvar qq (- qq (* fd (* along (- 1 (/ 1 stretch))))))
    (setvar qq (make-point (/ (xcomp qq) wisp-size) (/ (ycomp qq) wisp-size) (/ (* 2.2 (zcomp qq)) wisp-size)))
    (setvar puff (* 0.6 (noise qq)))
    (setvar qq (+ (* qq 2.7) (make-point 3.1 7.7 1.3)))
    (setvar puff (+ puff (* 0.4 (noise qq))))
    (setvar puff (+ (- 1 wisp) (* wisp 2 (smoothstep 0.32 0.68 puff))))
    (setvar edge (smoothstep 0.0 edge-width v))
    (setvar t (* density edge puff (+ (exp (- (/ lift falloff))) (* low (exp (- (/ lift low-height)))))))
    (setvar Cl albedo)
    (setvar Oi (make-color 1 1 1))
    (setvar Ci (make-color 0 0 0)))))
(compile-shader krmist-shader)
(append-shader krmist-shader)
