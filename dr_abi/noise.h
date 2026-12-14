/****************************************************************************
 *  noise.h — システム共有の手続きノイズ。
 *
 *  以前は sdf.c(dhash/dnoise)・vol.c(vhash/vnoise/fbm) が同一実装を各々 static で
 *  重複保持し、fbmsdf の IQ 値ハッシュ(fbm_hash)も sdf.c に埋もれていた。それらを
 *  ここへ一本化し、全サブシステム(SDF/ボリューム/変位/将来のDR橋渡し)から共用する。
 *  値域はいずれも [0,1) 付近。整数格子ハッシュは旧 dhash==vhash と同一式(回帰なし)。
 ****************************************************************************/
#ifndef NOISE_H
#define NOISE_H

#ifdef __cplusplus
extern "C" {
#endif

/* 整数格子の値ハッシュ → [0,1)。トライリニア値ノイズ/voronoi のセル値に使う。 */
double noise_ihash3(int x, int y, int z);

/* トライリニア補間の値ノイズ (quintic フェード) → [0,1)。旧 dnoise/vnoise と同一。 */
double noise_value3(double x, double y, double z);

/* IQ式 fBm: lacunarity 2.02 + オクターブ毎ドメイン並進で格子相関を破壊 → [0,1) 正規化。
 * 旧 vol.c の fbm と同一 (ボリューム雲の既存の見た目を保つ)。 */
double noise_fbm3(double x, double y, double z, int octaves);

/* IQ の float 座標値ハッシュ → [0,1)。fbmsdf の球グリッド配置に使う (旧 fbm_hash)。 */
double noise_hash3f(double x, double y, double z);

#ifdef __cplusplus
} /* extern "C" */
#endif

#endif
