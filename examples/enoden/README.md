# enoden — 夕方の海辺と踏切の質感 (Alaya 用 .lisp シェーダー 17 本)

鎌倉高校前の踏切の絵で使った質感 (元は `enoden.h` の C++) を、`dr_sbcl` のシェーダーに書き直したもの。
材質用 (`:surface`) が 16 本、霞用 (`:volume`) が 1 本。CPU と CUDA で動作を確認した。
`enohaze` だけは `(volume ..)` に対応した Alaya (2026-12-17 追加) が必要。1 本ずつ独立していて、`.lisp` だけを渡して使える。

```lisp
(material "guardrail" (color .66 .645 .60) (roughness .6) (metallic 0)
  (shader "enopaint.lisp" (rust .35) (salt .3)))
```

| シェーダー | 用途 | よく使う引数 |
|---|---|---|
| `enosky` | 夕空と雲 (ドームの内側に貼る) | `sun-dir` `gain` `cloud` `cloud-offset` |
| `enosea` | 海と砕け波 | `shore-angle` `wave` `surf` `surf-amount` |
| `enoasphalt` | 舗装、ひび、擦れた路面標示 | `lane` `edge` `crack` `gator` `paint` `wear` |
| `enoconcrete` | 擁壁、電柱 | `streak` `moss` `stain` `angle` |
| `enostone` / `enoballast` | 石積み / 砕石 | `moss` `lichen` / `rust` |
| `enopaint` | 錆びた塗装、黄黒の縞 (色は `color`) | `rust` `rust-scale` `salt` `streak` `band` |
| `enogalva` / `enorail` | 亜鉛めっき / レール | `rust` `metal` / `angle` |
| `enolivery` | 電車の車体 (色は `color`) | `skirt` `mud` `grime` |
| `enowindow` | 灯りのついた車窓 | `floor-z` `ceiling-z` `angle` `interior` `people` |
| `enowood` / `enofoliage` / `enosoil` | 木 / 草と葉 / 土・砂・遠景 | `grain` / `glow` / `grow` `scale` |
| `enolamp` | 警報灯、前照灯、LED | `glow` `power` `led` |
| `enomirror` | カーブミラー | `cloudy` |
| `enohaze` (`:volume`) | 物の影が落ちる霞、光の筋 | `density` `base` `falloff` `patchy` |

全引数と既定値は各ファイルの先頭にある。`enosky` 以外には共通で **霞** の引数がある。
`haze` は 1 m あたりの濃さ (既定 0 = なし、踏切のシーンは .00045)、`haze-away` / `haze-sun` は霞の色。

## 霞は 2 種類

- **遠くの霞**: 各材質の `haze`。目からの距離で色を混ぜるだけなので速い。光の筋は出ない。
- **近くの霞**: `(volume ..)` に付ける `enohaze`。霞の各点から光源へ影の光線を飛ばすので、光の筋が出る。
  材質と同じ絵で使える。書き方は Alaya の `DR_README.md`、見本は `Shafts.alaya`。

踏切のシーンは両方を使う。`make_crossing.py --mist 0` で近くの霞を外せる。描画時間はおよそ 4 分の 1 になる。
`--bodycam` を付けると、体に付けたカメラ風のレンズの歪み、わずかなピンぼけ、現像の効果が加わる
（書き方は [ASL.md](../../ASL.md) の「レンズと現像」）。

## 使い方の注意

- 座標は z が上、単位は m。模様はワールド座標で決まる。
- **空**: 大きなドーム (`sky.obj`、半径 15.5 km) の内側に `enosky` を貼る。ドームは平行光を遮るので、
  太陽は `(direction ..)` でなく、ドームの内側の遠くに `(position ..)` の点光源として置く。
  強さは「地上での明るさ × 距離の 2 乗」。例は `Materials.alaya`。
- 太陽の向きを変えるときは、点光源の位置と、各シェーダーの `sun-dir` を一緒に変える。
- **露出**: Alaya の露出は固定なので、明るさは `gain` と光源の `intensity` で合わせる。
- **灯り**: `enolamp` は光って見えるだけ。周りを照らす分は点光源を近くに置く。
- **路面標示**: 標示の形をした薄い面を路面の数 mm 上に置き、`enoasphalt` に `(paint 1)` を付ける。

## 試す

Alaya の `examples/enoden/` に置いてある場合:

```sh
BACKEND=cuda ./alaya examples/enoden/Materials.alaya build/Materials.png   # 見本帳
BACKEND=cuda ./alaya examples/enoden/Shafts.alaya build/Shafts.png         # 窓から差す光の筋
```

`BACKEND=cuda` を外すと CPU で描く (初回だけ `.core` を自動で作る)。`dr_sbcl` と SBCL が必要。
Metal では試していない。

踏切のシーンは `make_crossing.py` が作る。形の OBJ は別フォルダ (`enoden_crossing_alaya/scene`) にある。

```sh
python3 make_crossing.py <OBJ のフォルダ> <出力フォルダ> --height 1080 --spp 256   # numpy と Pillow が必要
BACKEND=cuda ./alaya <出力フォルダ>/Crossing.alaya build/Crossing.png
```

## 元の `enoden.h` 版との違い

- **窓は本当には透けない**。車内は面の奥に仮想の箱を計算して描く。透けるガラスが要る所は
  `(ior 1.5)` の材質と厚みのある板を使う。
- 太陽が点光源なので、影の縁はぼけない。
- 草を透ける光は影を見ない。日陰では `glow` を下げる。
- 近距離のレンズの歪み、ピンぼけ、現像 (にじみ・粒子) は無い。どれも材質ではなくカメラ側の処理。
- ノイズは Alaya / SQM 共通の Perlin に替えたので、錆や雲の位置は元の絵と一致しない。
