#ifndef SQM_DR_SHADER_ABI_H
#define SQM_DR_SHADER_ABI_H

/*
 * Binary interface shared by sqm and shader.core.
 *
 * Field order and field types are ABI. Append-only changes to DRSTF are
 * permitted when both sides are rebuilt; reordering, insertion, and C++
 * library types are forbidden.
 */

typedef double   DRFloat;
typedef DRFloat  DRPoint[3];
typedef DRFloat  DRColor[3];

typedef struct {
    DRColor  Cs, Os;
    DRPoint  P, Pg, dPdu, dPdv, N, Ng;
    DRFloat  u, v, s, t;
    DRPoint  L;
    DRColor  Cl;
    DRPoint  I;
    DRColor  Ci, Oi;
    DRPoint  E;
    DRFloat  pi, ncomps;
    int      enter;
    DRFloat  TEMP_FLOAT;
    DRPoint  TEMP_POINT0, TEMP_POINT1;
    DRFloat **lightArgs;
    DRFloat **surfaceArgs;
    DRFloat **displacementArgs;
    DRFloat **volumeArgs;
    DRColor  constantAmbient;
    void    *theLight;
    void    *thePrimitive;
    /* ── 末尾追加 (既存 .o のオフセットを動かさない) ──────────────
     * dispOut: :displacement クラスの出力 (変位の高さ)。DSL からは `disp`。
     * 2026-07-27 追加。 */
    DRFloat  dispOut;
    /* Object-local hit position.  Append-only ABI extension (2026-08-09).
     * Surface shaders use this for animation-stable solid/triplanar mapping. */
    DRPoint  Po;
    /* :imager クラス (後処理シェーダー)。末尾追加 2026-08-09。
     * imagerArgs: パラメータ配列 / alpha: 画素の被覆率 (DSL 名 `alpha`)。 */
    DRFloat **imagerArgs;
    DRFloat   alpha;
} DRSGV;

typedef struct {
    void    (*ambient)    (DRColor);
    void    (*diffuse)    (DRColor, DRPoint);
    void    (*phong)      (DRColor, DRPoint, DRPoint, DRFloat);
    void    (*specular)   (DRColor, DRPoint, DRPoint, DRFloat);
    void    (*links)      (DRColor, DRPoint, DRPoint, DRColor, DRColor);
    void    (*trace)      (DRColor, DRPoint, DRPoint, DRFloat *);
    int     (*texture)    (DRColor, char *, DRFloat, DRFloat);
    int     (*bump)       (DRPoint, char *, DRPoint, DRPoint, DRPoint);
    int     (*environment)(DRColor, char *, DRPoint);
    int     (*illuminate) (DRPoint, DRPoint, DRFloat);
    int     (*solar)      (DRPoint, DRFloat);
    DRFloat (*shadow)     (DRPoint);
    DRFloat (*sin)        (DRFloat);
    DRFloat (*asin)       (DRFloat);
    DRFloat (*cos)        (DRFloat);
    DRFloat (*acos)       (DRFloat);
    DRFloat (*tan)        (DRFloat);
    DRFloat (*atan)       (DRFloat);
    DRFloat (*radians)    (DRFloat);
    DRFloat (*degrees)    (DRFloat);
    DRFloat (*sqrt)       (DRFloat);
    DRFloat (*pow)        (DRFloat, DRFloat);
    DRFloat (*exp)        (DRFloat);
    DRFloat (*log)        (DRFloat);
    DRFloat (*mod)        (DRFloat, DRFloat);
    DRFloat (*abs)        (DRFloat);
    DRFloat (*sign)       (DRFloat);
    DRFloat (*min)        (DRFloat, DRFloat);
    DRFloat (*max)        (DRFloat, DRFloat);
    DRFloat (*clamp)      (DRFloat, DRFloat, DRFloat);
    DRFloat (*ceiling)    (DRFloat);
    DRFloat (*floor)      (DRFloat);
    DRFloat (*round)      (DRFloat);
    DRFloat (*step)       (DRFloat, DRFloat);
    DRFloat (*smoothstep) (DRFloat, DRFloat, DRFloat);
    DRFloat (*fnoisef)    (DRFloat);
    void    (*pnoisef)    (DRPoint, DRFloat);
    void    (*cnoisef)    (DRColor, DRFloat);
    DRFloat (*fnoisep)    (DRPoint);
    void    (*pnoisep)    (DRPoint, DRPoint);
    void    (*cnoisep)    (DRColor, DRPoint);
    DRFloat (*turbulence) (DRPoint, DRFloat);
    void    (*makecolor)  (DRColor, DRFloat, DRFloat, DRFloat);
    DRFloat (*xcomp)      (DRPoint);
    DRFloat (*ycomp)      (DRPoint);
    DRFloat (*zcomp)      (DRPoint);
    void    (*setxcomp)   (DRPoint, DRFloat);
    void    (*setycomp)   (DRPoint, DRFloat);
    void    (*setzcomp)   (DRPoint, DRFloat);
    DRFloat (*comp)       (DRColor, DRFloat);
    void    (*setcomp)    (DRColor, DRFloat, DRFloat);
    DRFloat (*dot)        (DRPoint, DRPoint);
    void    (*cross)      (DRPoint, DRPoint, DRPoint);
    DRFloat (*length)     (DRPoint);
    DRFloat (*distance)   (DRPoint, DRPoint);
    void    (*normalize)  (DRPoint, DRPoint);
    void    (*faceforward)(DRPoint, DRPoint, DRPoint);
    void    (*reflect)    (DRPoint, DRPoint, DRPoint);
    void    (*refract)    (DRPoint, DRPoint, DRPoint, DRFloat);
    void    (*transform)  (DRPoint, char *, DRPoint);
    void    (*camera)     (DRPoint, DRPoint);
    void    (*world)      (DRPoint, DRPoint);
    void    (*object)     (DRPoint, DRPoint);
    DRFloat (*depth)      (DRPoint);
    void    (*mix)        (DRColor, DRColor, DRColor, DRFloat);
    DRFloat (*vnoise)     (DRPoint);
    DRFloat (*vfbm)       (DRPoint, DRFloat);
    void    (*pbr)        (DRColor, DRPoint, DRPoint, DRFloat, DRFloat,
                          DRColor, DRFloat, DRFloat);
    void    (*pbrenv)     (DRColor, DRPoint, DRPoint, DRFloat, DRColor);
    /* 末尾追加 2026-07-27: DSL の atan2 (既存 atan は1引数のみだった) */
    DRFloat (*atan2)      (DRFloat, DRFloat);
    /* 末尾追加 2026-08-03: DSL の occlusion(P, axis, samples, coneangle, maxdist)
     * — axis まわり半角 coneangle(rad, 上限π/2) の円錐に samples 本の遮蔽レイ
     * (届く距離 maxdist)。返り値 = 遮蔽率 [0,1] (RSL occlusion() 相当)。 */
    DRFloat (*occlusion)  (DRPoint, DRPoint, DRFloat, DRFloat, DRFloat);
    /* 末尾追加 2026-08-03: occlusion の trace-set 選別版 (RSL "subset" 相当)。
     * 第6引数 = カンマ/空白区切りの set 名リスト。scene 側は surface ブロックの
     * (trace-set <name>) で所属を宣言。リスト内の set に属する面だけが遮蔽に
     * 数えられ、他は透過して継続レイが飛ぶ。 */
    DRFloat (*occlusion_set)(DRPoint, DRPoint, DRFloat, DRFloat, DRFloat, char *);
    /* 末尾追加 2026-08-09: RSL の illuminance 相当 = **光源反復を .lisp に開く**。
     * lightcount() = 有効なライト数。
     * lightsel(i)  = i 番のライトを選び sgv->L (面→光源, 単位) と sgv->Cl
     *                (可視度を掛け込み済み) を書いて可視度を返す。
     * DSL 側は (repeat (j (lightcount)) .. (lightsel j) ..) で任意の BRDF を
     * 自前積分できる (Ward 異方性など)。 */
    DRFloat (*lightcount)(void);
    DRFloat (*lightsel)   (DRFloat);
    /* 末尾追加 2026-10-25: 曲率 = 角の擦れ・窪みの汚れのための「近くの形」の問い合わせ。
     * curvature(r) = 現在のヒット点で、半径 r の 6 点の SDF 値から取った距離場の
     * ラプラシアン / 2 (= 平均曲率。半径 R の球で 1/R、凸で正・凹で負)。r が大きいほど
     * 広く均した値。SDF の面でなければ (blob / mesh) 0 を返す。 */
    DRFloat (*curvature)  (DRFloat);
} DRSTF;

#endif
