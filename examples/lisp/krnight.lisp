;;; krnight.lisp
;;; 霧に覆われた街の夜空。シーンを囲む大きなドームの内側に貼る発光シェーダー。
;;; 色は視線の方向だけで決まる。horizon = 地平近くの街明かりの色、zenith = 真上の色、gain = 全体の明るさ。
;;; 星も月も雲も描かない (霧の夜は見えない)。霧そのものは (volume ..) と enohaze.lisp で作る。

(setq krnight-shader
(make-shader krnight :keyword :surface
  (
   ((zenith color) (make-color 0.010 0.0095 0.009))
   ((horizon color) (make-color 0.030 0.027 0.025))
   ((gain float) 1)
  )
  (enter (
    ((d0 point) (normalize I)) ((k float) 0)
    )
    (setvar k (smoothstep 0 0.6 (zcomp d0)))
    (setvar Oi Os)
    (setvar Ci (* gain (mix horizon zenith k)))
)))

(compile-shader krnight-shader)
(append-shader krnight-shader)
