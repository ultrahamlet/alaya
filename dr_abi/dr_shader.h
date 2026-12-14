#ifndef DR_SHADER_H
#define DR_SHADER_H

#ifdef __cplusplus
extern "C" {
#endif

/*
 * dr_shader.h  — DynamicRender shader bridge for SQM
 *
 * Stable struct layouts shared with shader.core live in dr_shader_abi.h.
 */

#include "dr_shader_abi.h"

#ifdef __cplusplus
#define SQM_THREAD_LOCAL thread_local
#else
#define SQM_THREAD_LOCAL _Thread_local
#endif

/* ── DR Light instance ───────────────────────────────────────────── */
#define DR_MAX_LIGHTS    20
#define DR_MAX_LIGHT_ARGS 32  /* ライト shader 1本あたりの引数上限。uberlight フル版
                                 * (23) で 20→32。**旧コードは lightArgs を
                                 * DR_MAX_LIGHTS(=ライトの本数!) で切っていた**ので
                                 * 名前の取り違えごと分離した。超えると配列外書き込み
                                 * = 即 segfault (DR_MAX_SURF_ARGS と同じ壊れ方)。 */
#define DR_MAX_SURF_ARGS 40   /* donut(19)で16→24、bsdfraku(25)で24→32、
                                 * superplank(33: groove-units ほか末尾6つ追加, 2026-11-08)で32→40。
                                 * **超えると配列外書き込みで即 segfault** し、
                                 * ログは「途中まで描いて落ちる」だけで理由が出ない。
                                 * sqm側配列のみでcore ABI不変。 */

typedef void (*DRShaderFn)(void);

typedef struct {
    char       name[64];
    DRShaderFn shader_fn;
    /* arg storage: intensity, light_color[3], from[3], to[3]        */
    double     intensity;
    double     light_color[3];
    double     from[3];
    double     to[3];
    /* extra args for slideprojector */
    double     up[3];
    double     fov;          /* field of view radians */
    char       slide_name[256];
    /* spotlight params */
    double     cone_angle;       /* radians */
    double     cone_delta;       /* radians */
    double     beam_dist;        /* beam-distribution exponent */
    /* arealight params */
    double     falloff;          /* 距離減衰の指数 (2=逆二乗, 0=減衰なし) */
    /* windowlight params */
    double     dark_color[3];    /* 桟に遮られた側の色 */
    double     center[3];        /* 窓の中心 (world) */
    double     in_dir[3];        /* 窓の内向き法線 */
    double     hpanes, vpanes;           /* 桟割り (横×縦の枚数) */
    double     panewidth, paneheight;    /* 1枚のガラスの寸法 */
    double     framewidth, frameheight;  /* 桟の太さ */
    double     fuzz;                     /* 桟の縁のぼけ幅 */
    /* string pointer storage for lightArgs (slide-name etc.)        */
    double    *str_ptr_storage[2];  /* holds (double*)(char*) for str args */
    /* lightArgs[i] → above storage (set once at init)               */
    double    *lightArgs[DR_MAX_LIGHT_ARGS];
} DRLight;

/* ── API ─────────────────────────────────────────────────────────── */
int  init_dr_shader(const char *core_path);   /* call once in main() */
void cleanup_dr_shader(void);
void ShadeRay_DR(void *hit, void *ray, void *pcol, int depth);
int  dr_shader_available(void);               /* 1 if init succeeded */
void dr_gi_pixel_serial_reset(void);
void dr_gi_pixel_serial_advance(void);

/* Exported symbols resolved by shader.core                          */
extern SQM_THREAD_LOCAL DRSGV *sgv; /* 並列DRシェーディング: スレッド毎に &my_sgv(TLS) を束縛 */
extern DRSTF  stf;
DRSGV *sqm_dr_sgv_get(void);
void sqm_dr_sgv_set(DRSGV *value);

#ifdef __cplusplus
} /* extern "C" */
#endif

#endif /* DR_SHADER_H */
