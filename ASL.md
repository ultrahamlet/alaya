# Alaya Scene Language v0.1 — Phase 2A

## 再現手順

Alaya-Mac 直下で実行する。Python 3.9 以降と C++17 コンパイラが必要。
五重塔の build/tower.obj がない場合は先に Node.js を用意し
`BACKEND=cpu ./alaya build 96 1` で生成する。

```sh
./alaya examples/Hybrid.alaya build/Hybrid31.png
```

カエルの形状はシーンに含まれる。元の SSQ と SQM 実行ファイルは不要。
五重塔の OBJ は外部参照なので、配布時は一緒に渡す。

## 最小例

```lisp
(scene (version 0.1)
  (camera (yaw 8) (elevation 8) (target 5.3) (span 18.6))
  (sun 42)
  (render (height 480) (spp 4) (depth 2))
  (object "ball"
    (offset 0 0 5.2) (scale 1) (radius 9) (color 0.1 0.42 0.22)
    (sdf (sphere (radius 3)))))
```

## ガラス

`material` に `(ior 1.5)` を加えると透明になり、屈折率に従って反射と屈折を
します。`color` はガラスを通る光の色です。`roughness` と `metallic` は使いません。
物体は面の向きが外向きの閉じた立体にします。屈折率は外側に対する比で、水中の
気泡は `(ior 0.75)` です。影のレイは色が付くだけで曲がりません。

## 仕様

UTF-8 の S 式。セミコロンから行末まではコメント。文字列は JSON 形式の
二重引用符とエスケープを使う。最上位は scene 1 個。version は 0.1。
mesh 以外は必須で、同名フィールドの重複は不可。数値は有限値を使う。
関数呼び出し、変数、任意コードの実行は扱わない。

| フィールド | 意味 |
|---|---|
| camera | 原点上の高さ target を注視。yaw と elevation は度。span は正の画角制御値で、カメラ距離はその 2.2 倍 |
| sun | 太陽の方位角（度） |
| render | height は 32〜4096 px、幅は高さの 3/4 を切り捨てる。spp は 1〜4096、depth は 0〜12 の整数 |
| mesh | 任意の OBJ 1 個。`(mesh "../build/tower.obj")` のようにシーンの場所を基準に解決する |
| object | 名前付き SDF 1 個。ローカル座標 (x,y,z) を (-x,-z,y) に変換し、正の scale を掛けてワールド座標の offset を加算する |
| radius | オブジェクトのローカル原点を中心とする境界球半径。形状全体が入る正の値を指定する。小さいと形状が欠ける |
| color | 非負の線形 RGB。SDF 全体で 1 色 |
| sdf | 形状木 1 個。対応演算と引数は README の Phase 1 一覧を参照 |

## SSQ から変換

```sh
./alaya sdf /Users/user/sqm/sdfmodeler/examples/frog.ssq build/converted.alaya \
  --object frog --mesh build/tower.obj --offset 1 12 4.7 --scale .8 \
  --target 14 --span 41 --yaw 20 --sun -35 --height 960 --spp 48
./alaya build/converted.alaya build/converted.png
./alaya build/converted.alaya build/copy.alaya
```

CLI の相対パスはプロジェクト直下を基準とする。SSQ からは選択した
オブジェクトの SDF 形状のみを読む。カメラ、色、ライト、配置は Phase 1 の
既定値または変換時の引数を使う。既存 SSQ の水面、シェーダー、他オブジェクト
は移行されない。.alaya 入力ではファイル内の設定を編集する。

## 実装と確認

scene_ir.py の不変データクラス Scene、Shape、Camera、Render が両形式の
共通中間表現。SDF は演算、数値パラメータ、子ノードを保持する。
sdf_render.py が CPU 用の C++ 距離関数を生成する。シーンの再保存では
コメントと元の字下げは保存しない。GPU と MCP 対応は範囲外。

```sh
python3 test_scene.py
python3 test_sdf.py
```

## v0.2 — Phase 2B（CPU）

```sh
./alaya examples/Studio.alaya build/Studio.png
./alaya examples/Studio.alaya build/copy.alaya
python3 test_graph.py
```

先頭を `(scene (version 0.2) …)` にする。v0.1 と SSQ の従来経路も利用可能。
v0.2 は Z 上向き。カメラと render は各1個、light と描画対象は各1個以上。
名前はシーン全体で一意にする。完全な作例は [Studio.alaya](examples/Studio.alaya)。

| 要素 | 意味 |
|---|---|
| camera | from は視点、at は注視点、up は上方向、fov は垂直画角（度）。up と視線は平行にしない。任意でレンズの指定（後述） |
| grade | 任意、1個まで。描いたあとの現像（後述） |
| render | v0.1 と同じ height、spp、depth。縦横比は幅 3 対 高さ 4 |
| light | direction は光が進む向き。position を指定すると距離の二乗に反比例する点光源。どちらか一方と color、intensity を指定。position には大きさも付けられる（「[面光源](#面光源)」）。既存の天空光も有効 |
| material | color は線形 RGB、roughness は 0.02〜1、metallic は 0〜1 |
| object | sdf または mesh を1個指定。SDF は material が必須。境界球 radius は既定 9。OBJ は material を省くと従来の m 番号を使う |
| group | children に子の名前を列挙。親を複数持つ配置とループは禁止 |
| instance | source に object か group の名前を指定。元の形状と材質を参照し、配置は独立（元の offset、rotate、scale は使わない）。object なら material を上書き可能。元の object や group 自体も描画する。OBJ と毛は共有する（「[インスタンス](#インスタンス)」） |

object、instance、group はローカル座標で正の一様 scale、rotate（度、X→Y→Z）、
offset の順に適用し、親の変換を合成する。SDF 内部は v0.1 と同じ軸変換を先に適用。
同じ SDF には共通の C++ 評価関数を生成する。SDF は配置ごとに境界球を検査する。
光源とカメラはワールド座標。SSQ の全シーン自動変換、GPU、MCP は未対応。

## v0.3 — Alaya 3.2 Phase 3（CPU）

v0.2 の全要素に加え、object の形状として blob を指定できる。
[作例](examples/Fusion.alaya) は台座が OBJ、リングが SDF、青緑の部分が Blob。

```sh
./alaya examples/Fusion.alaya build/Fusion.png
python3 test_blob.py
```

```lisp
(object "flow" (material "aqua")
  (blob (iso 1)
    (ball (pos 0 0 1) (scale 2 2 1) (super 4 4 2) (weight 3))
    (ball (pos 0 0 2) (scale 1 1 1.8) (weight 3))))
```

- 同じ blob 内で各 ball の密度を加算し、正の iso に等しい面を描く。
  object や instance を分けると相互に融合しない。材質は object 単位。
- pos はローカル Z 上向き座標。scale は密度の影響が及ぶ各軸の正の半径で、
  見える表面の半径とは異なる。weight は負でもよい。super は軸ごとの指数
  （2〜16、既定 2 2 2）。回転と一様拡縮は object / group 単位で適用する。
- q を各軸の正規化距離の絶対値を指数乗した総和とすると、q が 1 未満で
  weight × (1−q)² × (1−4q/9)、それ以外で 0 になる。
- 八分木で候補を絞り、レイ区間の密度の上下限を使って交差を探索する。
  交差の幅がワールド座標で 0.000025 より薄い場合や接線では取りこぼし得る。
  法線は密度勾配から求める。旧 SQM の blob、threshold、group、no-blend、
  deform の自動インポートは未対応。

## Phase 4C の凸多面体変換

SDF に `(plane (normal 1 0 0) (distance 1))` を追加。
法線を正規化した後の内積から distance を引き、負側を内部とする。
凸多面体は複数の半空間の intersection で表す。辺や頂点の外側では
距離の下界となる。単独の無限平面はオブジェクト境界球で切れるため、
この形式は閉じた多面体の構成要素として利用する。

Sculta の履歴は OBJ 冒頭の `# AlayaSculta1` コメントに JSON で保持する。
通常の描画は頂点と面を使用し、明示的な再編集時に生成式を評価する。

## Phase 7A · SQM packed fields

Local CLI, Alaya scene v0.3. Use a material and a single field per object.

```
(object "wave" (material "aqua")
  (blob-bulk (file "spiral0.f32") (format xyzs)
             (weight 6) (threshold .42) (group 1)))
```

Paths are relative to the scene. The renderer reads a headerless little-endian float32
stream at runtime. Record count is inferred from file size. Each file must have
1 to 200,000,000 complete records. This guard is not a tested capacity.
Coordinates use the scene's Z-up space. Scale components must be positive and all
values finite. Each bulk is an independent Wyvill field at iso 1.

| format | floats | bytes |
|---|---|---|
| xyzs (default) | x y z radius | 16 |
| xyzsw | x y z radius weight | 20 |
| xyzs3r3 | x y z sx sy sz rx ry rz (XYZ degrees) | 36 |

Default weight 2. Record weight overrides it in xyzsw. SQM threshold is a
superquadric ratio, not the Alaya iso level. It cancels for quadratic axes.
Threshold and group are retained on round trip. Separate objects never fuse,
even with equal group numbers.

One field of 87,158,171 records loads and renders. On a 36-core Linux CPU at
760 x 800, 48 spp and depth 2, that hair field took 53.0 seconds to build and
16.3 seconds to shade as a single object, against 44.3 and 45.9 seconds when
the same records were split across six files. Shading is 2.8 times faster
because each ray walks one octree instead of six, and one field wins overall,
1:24 against 1:45. Peak RSS was 26.5 GB merged and 22.7 GB split. The two
images differ only inside the hair, where strands a file boundary had kept
apart now fuse. No deform, full SSQ import, MCP file uploads or browser editing.
GPU bulk buffers are available starting with Phase 7C. Only open trusted local scenes.

Run from the project root.

```bash
python3 examples/bulk50k.py
./alaya examples/Bulk50k.alaya build/Bulk50k.png
python3 test_bulk.py
```

## Phase 7B · CPU octree

CPU fields now use a contiguous leaf-index pool. Subdivision can exceed six levels
for fields above 32,768 balls. The tree retains the overlap cutoff. Leaf support
tests discard noncontributing balls after subdivision. Ray signs order children
front to back. Each interval passes a reduced candidate set to its subintervals.
If more than 48 supports overlap, the full list remains available.

Run `python3 test_blob.py` for the unsplit reference, mixed signed fields,
overflow and 100,000-ball spatial checks. Run `python3 test_bulk.py` for binary
formats. Reproduce the 50,000-ball CPU measurement with `python3 bench_blob.py`
after generating the example files. This compiles once and compares three PPMs.

Mac CPU, Bulk50k, 288 × 384, 32 spp, depth 2, C++17 -O3. Shading seconds
exclude compilation, input, tree construction and PNG encoding.

| Version | Three runs (s) | Median (s) | Octree storage (bytes) |
|---|---|---:|---:|
| 7A | 15.8493, 15.7994, 17.9999 | 15.8493 | 9,302,264 |
| 7B | 3.83145, 4.01777, 4.08319 | 4.01777 | 3,741,376 |

All six raw PPMs matched. Storage sums the capacity of the cell vector
and all leaf/internal index vectors or pooled indices for 48,450 cells.
It excludes ball records, allocator overhead and build temporaries.
It does not measure peak RSS. GPU traversal is unchanged.

The build runs on worker threads. A serial pass descends to depth three and
hands each node's eight children, and everything below them, to a job with its
own cell and index arrays. Jobs are appended in the depth-first order they were
created, so the finished layout does not depend on the thread count. The
shallow nodes are few and hold the largest lists, so they instead split their
eight child classifications across threads. Fields under one million balls stay
serial. Every leaf keeps its balls in ascending id order either way, so the
density sums in the same order: an 87-million-ball field and an 8.7-million-ball
one both produced byte-identical images against the serial build. On a 36-core
Linux CPU the larger field built in 53.0 seconds against 375.5, and the same
records split across six files in 44.3 against 207.8. Eight times finer jobs
returned 5 percent for 12 percent more peak RSS, so the depth stays at three.
What remains is bandwidth into the ball records, not imbalance.

The image and the build both take their worker count from workerCount() in
geometry.hpp, which follows the host and honours ALAYA_THREADS. The image used
to be capped at twelve threads. On a 36-core host that cap cost the hair field
30.5 seconds of shading against 16.3, and 3.23 against 1.73 on the 8.7-million
-ball one. Rows and jobs are handed out the same way at any count, so the
images do not change.

## Phase 7C · Device octrees

The native renderer builds the same octree for CPU, Metal and CUDA. Three
device buffers hold 80-byte balls (including local rotation axes), 28-byte cells
and 32-bit indices. The index prefix lists field roots in host order, inline
then file-backed. Each field starts at its root followed by aligned groups of
eight children. A per-ray stack tracks pending sibling blocks up to the host
depth limit. Leaf intervals use signed density bounds and normals use the
containing leaf. CUDA includes all three buffers in its allocation check.
The test scripts use strict GPU selection and preserve existing MCP services.

- CUDA builds all Blob octrees on the GPU if every field uses only per-axis
  exponents 2 or 4. If any field is unsupported, all trees are built on the host
  and uploaded. `ALAYA_HOST_TREE=1` forces that same host path while preserving
  CUDA rendering. CPU, Metal and reference backends do not change.
- A `GPU octree` log line reports build time, cells, references and final
  device tree bytes. With device construction, `BENCH` reports host staging
  before the GPU build, so use the `GPU octree` line for the final tree.
- Generate the inputs with `python3 examples/bulk50k.py`.
- `python3 test_phase7c.py reference` runs the device algorithm on the host.
- `python3 test_phase5.py reference` runs the five previous scene checks.
- `bash Verify7C_Metal.command` tests the actual Mac GPU.
- `bash Verify7C_CUDA183.command` tests GPU 0 in a fresh folder on 183 over SSH,
  including device/host tree parity and the unsupported-field fallback.
  The preflight requires at least 3072 MiB free. It does not unload a model.
- Each hardware script compares two small renders against CPU then renders the
  complete Bulk50k example at 288 × 384 and 32 spp. Check the reported backend.

### CUDA Blob sample batching

On an RTX 3080 with CUDA 12.9, the original 500,000-Blob galaxy fly-through
showed transient dark horizontal streaks near the core (frame 25 at about
1.04 s, and frame 72). They were present before MP4 encoding, including when
the octrees were built on the host. Tightening the Blob crossing tolerance did
not remove them. With identical PTX and 128 threads per block, optimized
assembly reproduced the artifact while `ptxas -O0` did not; the driver JIT
reproduced the optimized result. The same optimized binary rendered the
affected row correctly at one thread per block. Compute Sanitizer memcheck
reported zero errors on the reproduction. The precise instruction responsible
has not been identified.

The workaround in `cuda.cu` keeps optimization enabled but launches one sample
per pixel at a time for CUDA graph scenes containing inline or file-backed
Blobs. It accumulates the same sample indices in order without changing
`depth` or `spp`. Other CUDA scenes and Metal keep the four-sample batch. The
workaround applies regardless of where the tree is constructed.

## Phase 7D · Scaling experiment

Run `python3 bench7d.py cpu` from the repository root. For a single case add
`--only 1000000` or `--only 10000000`. Each run replaces that backend's CSV.
The two interleaved spirals carry equal numbers of xyzs records. Radii shrink
as sqrt(50000/N) to keep the sampled surface coverage roughly constant.
This is a surface distribution test, not a single dense cloud or an upper limit.
Each field is loaded in full and independently accelerated. Files under
build/7d include the .alaya scenes, .f32 inputs, PPM, PNG and CSV.

Mac CPU, 288 × 384, 32 spp, depth 2. One instrumented run per case.
The separate initial run produced byte-identical PPMs for all three sizes.

| Balls | Input MB | Read s | Tree s | Shading s | Peak process RSS MB |
|---:|---:|---:|---:|---:|---:|
| 50,000 | 0.8 | 0.0022 | 0.0359 | 3.872 | 13.83 |
| 1,000,000 | 16 | 0.0198 | 0.3585 | 4.701 | 202.72 |
| 10,000,000 | 160 | 0.1888 | 5.4398 | 5.621 | 2626.14 |

Read includes record conversion. Timings exclude generating the files, compilation
and image export. GPU shading includes packing, device setup and transfers,
and includes device tree construction when it is enabled. In that case the
CSV takes the tree counters, byte size and build time from the `GPU octree`
line; do not add the build time to shading again.
RSS refers to the native renderer on the host, not VRAM. The Mac and CUDA
hardware checks are `bash Verify7D_Metal.command` and
`bash Verify7D_CUDA183.command`. The latter uses a new remote folder and
a conservative 6144 MiB free GPU preflight. The benchmark rejects CPU fallback.

## レンズと現像（v0.2 / v0.3、全バックエンド共通）

```lisp
(camera (from 0 -20 2) (at 0 0 1) (up 0 0 1) (fov 36)
  (aperture .05) (focus 19) (distortion .085 .03))
(grade (auto .2) (exposure .1) (balance .94 1 1.10) (bloom .07) (vignette .16)
  (saturation 1.12) (fringe .0006) (grain .013) (despeckle 4))
```

どれも省略できる。省略した効果はかからず、両方とも書かなければ絵は以前と同じになる。

| camera の指定 | 意味 |
|---|---|
| aperture | レンズの半径（シーンの長さの単位）。大きいほど、ピントの外がぼける。0 でぼけなし |
| focus | ピントが合う距離。視線方向に測る。省くと at の点に合う。aperture が必要 |
| distortion a b | 歪み。画面の中心からの距離 r（画面の高さを 1 とする）を r(1 + a r² + b r⁴) の方向に写す。正で樽形、負で糸巻き形。b は省略可。正の値では写る範囲が広がるので、戻すなら fov を小さくする |

| render の指定 | 意味 |
|---|---|
| aspect | 幅 ÷ 高さ（0.25〜4）。省くと 3:4 |
| clamp | 1 サンプルの明るさの上限（0 より大きく 10⁶ 以下）。最も明るい色成分がこの値を超えたサンプルを、色合いを保ったまま上限まで縮める。霧（volume）の中の点光源のすぐ脇を通った光線が白い点として残るのを抑える。値は現像前の線形の明るさで、白（1）の数倍、たとえば 6 が目安。上限より明るい所は暗くなるので、平均はわずかに暗い側へずれる。低くしすぎると灯りのにじみが弱くなる。省くと上限なしで、絵は以前と同じ。CPU、CUDA、Metal で共通 |

| grade の指定 | 意味 | 効果なし |
|---|---|---|
| exposure | 明るさ（段）。1 で 2 倍 | 0 |
| auto | 自動露出。中央を重く見た平均の明るさをこの値に合わせる。.2 前後が標準。exposure も足される | 0 |
| balance | 赤・緑・青の倍率 | 1 1 1 |
| bloom | にじみの割合（0〜1） | 0 |
| vignette | 周辺減光の強さ | 0 |
| saturation | 彩度 | 1 |
| fringe | 色のずれ。赤を広げ、青を縮める割合 | 0 |
| grain | 粒子の強さ | 0 |
| despeckle | 周り 3×3 画素の中央値よりこの倍数以上明るい孤立点を消す。4 前後が標準 | 0 |

現像だけを変えるときは、描き直さなくてよい。

```sh
./alaya SCENE.alaya build/picture.pfm                 # 現像前のデータを書き出す
./alaya grade SCENE.alaya build/picture.pfm out.png   # grade の値を変えて何度でも
python3 test_lens.py cuda                             # 検査
```

`.pfm` は明るさを丸める前の 32 ビット画像で、OpenCV などでも読める。
`./alaya clouds` にもレンズと現像が効く。動画で auto を使うと、コマごとに明るさが揺れることがある。
ブラウザの編集画面の速い表示には、レンズも現像も反映されない。

## 毛 — curves（CPU / CUDA / Metal）

髪や毛皮を、太さのある曲線のまま描く。ポリゴンには変換しない。v0.3 の object の形状として指定する。

```lisp
(material "brown fur" (color .30 .105 .032) (roughness .38) (metallic 0))
(object "fur" (material "brown fur") (curves (file "body.hair") (variation .35)))
```

| curves の指定 | 意味 |
|---|---|
| file | `.hair` ファイル（Cem Yuksel の HAIR 形式）。シーンからの相対パス。点と太さ（直径）を読み、色と透明度は使わない。座標は OBJ と同じくローカル Z 上向き |
| width | 太さの倍率。省くと 1 |
| variation | 1 本ごとの色の濃さのばらつき（0〜1）。省くと 0 |

- material の color は、毛がたくさん集まったときのおよその色。roughness はつやの広がりで、髪は .2〜.35、
  ぬいぐるみは .35〜.5 が目安。metallic は無視する。ior、shader、bump、displacement は併用できない。
- 反射は Chiang ほか 2016 の式（表面の反射、透過、内部反射）。明るい色の毛は光が何度も抜けるので、
  render の depth を 8 以上にする。小さいと暗くなる。
- offset、rotate、scale、group、instance が使える。scale は太さにもかかる。instance は毛を共有する。
- 物体の表面から出た光線は 0.00045 だけ離れた所から始まる。毛の半径がこれより十分大きくなる長さの単位を選ぶ
  （人の髪ならセンチメートル。メートルでは根元の影が抜ける）。
- CPU、CUDA、OptiX、Metal で使える。
- 未対応: `./alaya clouds`、MCP。

`./alaya fur` は OBJ の表面に毛を生やして `.hair` を作る。面の向きは外向きにそろえておく。

```sh
./alaya fur body.obj body.hair --count 80000 --length .25 --radius .005 --curl .03 --clump .5
python3 examples/teddy/make.py                                   # クマの形と毛を作る
BACKEND=cuda ./alaya examples/teddy/Teddy.alaya build/Teddy.png
python3 test_hair.py cuda                                        # 検査。Mac では metal
```

## インスタンス

同じ形を何度も置くときは instance を使う。OBJ、毛（curves）、球（spheres）は 1 つだけメモリに置き、コピーごとには
位置、向き、大きさだけを持つ。group も指定できるので、幹、葉、雪からなる木を 1 行で植えられる。

```lisp
(group "fir" (children "bark" "needles" "snow"))
(instance "fir 1" (source "fir") (offset 4 9 0) (rotate 0 0 130) (scale .8))
(instance "fir 2" (source "fir") (offset -6 12 0) (rotate 2 0 40))
```

- コピーごとに変えられるのは配置と、source が object のときの material。毛の本数や濃さのばらつきは全部同じになる。
- 共有するのは OBJ、毛、球（spheres）だけ。group の中の SDF と Blob は、これまでどおりコピーの数だけ 1 つずつ調べるので、
  何百個も置く物には使わない。
- instance に指定された group の中にある instance は、その group の中では展開する。
- Metal と `./alaya clouds` は、絵は同じだが共有せずに展開する。Modeler の表示は group の instance に未対応。
- `ALAYA_DRAW_OUT=1` を付けると共有せずに描く（比較用）。

`examples/xmas/forest.py` は樅の木を 1,500 本植える。1 本に約 330 万本の線分と 200 万枚の三角形があるが、
RTX 3080 での GPU メモリの使用は全体で 2 GB（複製すると 1 本ごとに約 0.5 GB 増える）。

```sh
python3 examples/teddy/make.py && python3 examples/xmas/make.py && python3 examples/xmas/forest.py
BACKEND=optix ./alaya examples/xmas/Forest.alaya build/Forest.png
python3 test_instances.py cuda optix                             # 検査
```

## 球 — spheres（CPU / CUDA / OptiX）

雪、水しぶき、朝露、ビーズなど、小さな球を大量に描く。球 1 個は中心と半径だけなので、三角形の球よりずっと軽く、
どれだけ近づいても丸い。v0.3 で使う。

```lisp
(material "water" (color .98 .99 1) (roughness .02) (metallic 0) (ior 1.333))
(object "dew" (material "water") (spheres (file "dew.f32")))
(object "snow" (material "white") (spheres (file "snow.f32") (format xyz) (radius .01)))
```

| spheres の指定 | 意味 |
|---|---|
| file | リトルエンディアンの float32 を並べたファイル。見出しは無い |
| format | `xyzr`（既定）は x y z 半径 の 4 個で 1 球。`xyz` は 3 個で 1 球 |
| radius | xyzr では半径に掛ける倍率（既定 1）。xyz では半径そのもので、省略できない |

- 材質は物体ごとに 1 つ。ior（ガラス、水）、metallic、DR の shader が使える。displacement は使えない。
- offset、rotate、scale、group、instance が使える。instance は球を共有する。
- 水滴やガラス玉どうしは重ねない。重なった所に内側の境目が見える。球が接する程度なら問題ない。
- ガラスの球を続けて 64 個より多く通る光は暗くなる。
- 半径は .001 以上を目安にする。小さい場面は全体を大きく作る。
- Metal、`./alaya clouds`、Modeler は未対応。

OBJ の表面に水滴や粒を散らすには次を使う。`--up` は法線の z がこの値以上の所だけに置く指定。

```sh
./alaya spheres LEAF.obj dew.f32 --count 4000 --radius .004 .03 --sink .3 --up .2
```

Python からは `np.concatenate([xyz, r[:, None]], 1).astype('<f4').tofile('snow.f32')` で書ける。

## 面光源

position の光に大きさを付けると、影の縁が柔らかくなり、金属やガラスに光源の形が映る。

```lisp
(light "window" (position -4 -3 7) (color 1 .95 .9) (intensity 200) (rect 4 3) (at 0 0 .6))
(light "lamp"   (position 2 0 5) (color 1 .7 .4) (intensity 60) (disk .4) (at 2 0 0))
(light "bulb"   (position 0 1 3) (color 1 .6 .3) (intensity 20) (sphere .15) (visible 0))
```

| light の指定 | 意味 |
|---|---|
| rect 幅 高さ | 四角。at の側だけが光る |
| disk 半径 | 円。at の側だけが光る |
| sphere 半径 | 球。全方向に光る。at は使わない |
| at x y z | 光る面を向ける点。rect と disk では必須 |
| up x y z | rect の上の向き（既定は 0 0 1、真下や真上を向くときは 0 1 0） |
| visible | 0 にするとカメラから直接は見えない。金属、ガラス、水滴には映る |

- intensity は同じ位置の点光源と同じ意味。遠くから正面で見た明るさは、大きさを変えても変わらない。
  大きくするほど、面そのものの輝きは暗くなる。
- 光る面は不透明な板として扱い、後ろの空の光をさえぎる。裏側からは見えず、何もさえぎらない。
- 影の柔らかい部分にはノイズが出る。spp を増やすと減る。
- 毛、volume、DR shader も照らす。DR shader で鏡のように映る材質では、specular のハイライトと光源の映り込みの両方が出る。
- Metal と `./alaya clouds` は未対応。

`examples/spheres/make.py` は朝露の付いたクモの巣、水しぶき、雪の森を作る。`examples/lights` には、
同じ場面を点光源で照らしたものと面光源で照らしたものがある。

```sh
python3 examples/spheres/make.py dew splash        # numpy が必要。snow は先に examples/xmas/forest.py が必要
BACKEND=optix ./alaya examples/spheres/Dew.alaya build/Dew.png
BACKEND=optix ./alaya examples/lights/Softbox.alaya build/Softbox.png
python3 test_spheres.py cuda optix; python3 test_lights.py cuda optix        # 検査
```
