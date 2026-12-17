;;; 潮の霞 — 海辺の低い所にたまる薄い霞 (:volume)
;;; シーンの (volume ..) に付ける。物の影が霞に落ち、光の筋になる。
;;; t = 1 m あたりの濃さ、Cl = 散乱の色、Ci = 自分で光る分 (なし)。
(defvar enohaze-shader)
(setq enohaze-shader
 (make-shader enohaze :keyword :volume
  (((density float) 0.01)               ; 一番濃い所の、1 m あたりの濃さ
   ((base float) 0.0)                   ; この高さ (z) から上へ薄くなる
   ((falloff float) 6.0)                ; 濃さが約 1/3 になる高さの差 (m)
   ((patchy float) 0.5)                 ; むら 0 = 一様 .. 1 = ちぎれた霧
   ((patch-size float) 9.0)             ; むらの大きさ (m)
   ((drift point) (make-point 0 0 0))   ; むらをずらす (風)
   ((edge-width float) 0.15)            ; 箱の端で消える幅 (箱の半分に対する割合)
   ((albedo color) (make-color 0.96 0.94 0.92)))
  (enter (((lift float) 0.0) ((puff float) 0.0) ((edge float) 0.0) ((qq point) (make-point 0 0 0)))
    (setvar lift (max 0 (- (zcomp Pg) base)))
    ;; むらは横に長い
    (setvar qq (- Pg drift))
    (setvar qq (make-point (/ (xcomp qq) patch-size) (/ (ycomp qq) patch-size)
                           (/ (* 2.5 (zcomp qq)) patch-size)))
    (setvar puff (+ (* 0.65 (noise qq)) (* 0.35 (noise (* qq 2.7)))))
    (setvar puff (+ (- 1 patchy) (* patchy 2 (smoothstep 0.3 0.7 puff))))
    (setvar edge (smoothstep 0.0 edge-width v))
    (setvar t (* density edge puff (exp (- (/ lift falloff)))))
    (setvar Cl albedo)
    (setvar Oi (make-color 1 1 1))
    (setvar Ci (make-color 0 0 0)))))
(compile-shader enohaze-shader)
(append-shader enohaze-shader)
