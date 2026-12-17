;;; enosky.lisp
;;; 夕空。シーンを囲む大きなドームの内側に貼る発光シェーダー。
;;; 色は視線の方向だけで決まるので、ドームの大きさや位置は絵に影響しない。
;;; 太陽の光そのものは出さない。シーン側に、同じ方向の点光源をドームの内側の遠くに置く。
;;; (ドームは平行光を遮るので、direction の光源は使えない)
;;; 太陽の円盤はカメラから直接見たときだけ描く (反射に入れると白い点のノイズになる)。

(setq enosky-shader
(make-shader enosky :keyword :surface
  (
   ((sun-dir point) (make-point 0.3773 0.91997 0.10626))
   ((gain float) 1)
   ((zenith color) (make-color 0.115 0.25 0.56))
   ((mid-away color) (make-color 0.30 0.42 0.64)) ((mid-sun color) (make-color 0.66 0.62 0.62))
   ((horizon-away color) (make-color 0.50 0.43 0.47)) ((horizon-sun color) (make-color 1.42 0.80 0.40))
   ((cloud float) 0.78)                                    ; 0 = clear sky
   ((cloud-scale float) 1)
   ((cloud-offset point) (make-point 3.1 1.7 4.2))
   ((cloud-lit color) (make-color 1.75 0.92 0.48)) ((cloud-dark color) (make-color 0.40 0.33 0.38))
   ((glow float) 1)                                        ; aureole around the sun
   ((disc color) (make-color 420 300 170)) ((disc-size float) 0.0066)   ; radius in radians
   ((below color) (make-color 0.05 0.05 0.05))             ; under the horizon
  )
  (enter (
    ((d0 point) (normalize I)) ((sd point) (normalize sun-dir)) ((off point) (make-point 0 0 0))
    ((ca float) 0) ((hgt float) 0) ((flat float) 0) ((side float) 0) ((t1 float) 0) ((t2 float) 0)
    ((ck float) 0) ((cx float) 0) ((cy float) 0) ((cw float) 0) ((cf float) 0) ((dens float) 0) ((thin float) 0)
    ((hor color) (make-color 0 0 0)) ((mid color) (make-color 0 0 0)) ((sky color) (make-color 0 0 0))
    ((lit color) (make-color 0 0 0)) ((dark color) (make-color 0 0 0))
    ((fq point) (make-point 0 0 0)) ((fa float) 0) ((fs float) 0) ((fw float) 0) ((fo float) 0)
    )
    (setvar ca (dot d0 sd)) (setvar hgt (max 0 (zcomp d0)))
    (setvar flat (/ (+ (* (xcomp d0) (xcomp sd)) (* (ycomp d0) (ycomp sd)))
                    (max 0.0001 (sqrt (* (+ (* (xcomp d0) (xcomp d0)) (* (ycomp d0) (ycomp d0)))
                                         (+ (* (xcomp sd) (xcomp sd)) (* (ycomp sd) (ycomp sd))))))))
    (setvar side (+ 0.5 (* 0.5 flat)))
    ;; --- three bands: horizon, mid sky, zenith
    (setvar t1 (exp (* hgt -8.5))) (setvar t2 (exp (* hgt -2.7)))
    (setvar hor (mix horizon-away horizon-sun (* side side side)))
    (setvar mid (mix mid-away mid-sun (* side side)))
    (setvar sky (+ (* zenith (- 1 t2)) (* mid (- t2 t1)) (* hor t1)))
    ;; --- thin stratus, stretched along the horizon
    (if (and (> cloud 0) (> (zcomp d0) 0.015))
      (progn
        (setvar ck (/ cloud-scale (+ (zcomp d0) 0.07)))
        (setvar cx (+ (* (xcomp d0) ck 0.55) (xcomp cloud-offset)))
        (setvar cy (+ (* (ycomp d0) ck 1.15) (ycomp cloud-offset)))
        ;; cw = fBm, 3 octaves, 0..1
        (setvar fq (make-point (+ (* 1.1 cx) 8) (+ (* 1.1 cy) 3) (+ 1 (* 1.1 (zcomp cloud-offset))))) (setvar fa 0.5) (setvar fs 0) (setvar fw 0)
        (repeat (fo 3)
          (setvar fs (+ fs (* fa (noise fq)))) (setvar fw (+ fw fa))
          (setvar fa (* fa 0.5)) (setvar fq (+ (* fq 2.03) (make-point 17.3 5.1 9.7))))
        (setvar cw (+ 0.5 (* 1.37 (- (/ fs fw) 0.5))))
        ;; cf = fBm, 6 octaves, 0..1
        (setvar fq (make-point (+ cx (* 1.5 cw)) (+ cy (* 0.9 cw)) (zcomp cloud-offset))) (setvar fa 0.5) (setvar fs 0) (setvar fw 0)
        (repeat (fo 6)
          (setvar fs (+ fs (* fa (noise fq)))) (setvar fw (+ fw fa))
          (setvar fa (* fa 0.5)) (setvar fq (+ (* fq 2.03) (make-point 17.3 5.1 9.7))))
        (setvar cf (+ 0.5 (* 1.37 (- (/ fs fw) 0.5))))
        (setvar dens (* cloud (smoothstep 0.50 0.76 cf) (smoothstep 0.015 0.10 (zcomp d0))))
        (setvar thin (- 1 (smoothstep 0.58 0.80 cf)))
        (setvar lit (* cloud-lit (+ 0.42 (* 0.95 (exp (* 5 (- ca 1)))))))
        (setvar dark (* cloud-dark (+ 0.6 (* 0.5 side))))
        (setvar sky (mix sky (mix dark lit (+ 0.25 (* 0.75 thin))) dens))))
    ;; --- aureole and disc
    (setvar sky (+ sky (* glow (+ (* (make-color 1.15 0.62 0.25) (* 0.40 (exp (* 9 (- ca 1)))))
                                  (* (make-color 2.2 1.25 0.55) (exp (* 70 (- ca 1))))
                                  (* (make-color 9 6 3) (exp (* 1100 (- ca 1))))))))
    (setvar off (- (normalize (- Pg E)) d0))                 ; zero only for a ray straight from the eye
    (if (and (> ca (cos disc-size)) (< (length off) 0.00004)) (setvar sky (+ sky disc)))
    (if (< (zcomp d0) 0) (setvar sky below))
    (setvar Oi Os)
    (setvar Ci (* sky gain))
)))

(compile-shader enosky-shader)
(append-shader enosky-shader)
