# Lisp シェーダー (dr_sbcl 連携)

`dr_sbcl` の `:surface` シェーダーを、Alaya のパストレーサー (CPU / CUDA) で使います。
`.lisp` を SBCL で C に変換し、描画のたびに一緒にコンパイルします。SQM と
`shader.core` は不要です。

## 準備

- SBCL (`SBCL` で場所を指定できます)
- `dr_sbcl` の checkout。既定は `~/Projects/dr_sbcl`、別の場所は `DR_HOME`

```sh
BACKEND=cuda ./alaya examples/lisp/Shaders.alaya build/Shaders.png
DR_HOME=/Users/user/dr_sbcl ./alaya examples/lisp/Shaders.alaya build/Shaders.png
```

## 材質への指定

```lisp
(material "wood" (color .5 .3 .1) (roughness .5) (metallic 0)
  (shader "wood" (ring-scale 6)))
(material "mine" (color .8 .8 .8) (roughness .4) (metallic 0)
  (shader "stripes.lisp" (frequency 2.5)))
```

名前だけなら `DR_HOME/shader/名前.lisp`、`.lisp` で終わるならシーンからの相対パスです。
`color` はシェーダーの `Cs` になります。パラメータは float、point、color に対応します。
`.lisp` を書き換えると、次の描画に反映されます。

どのシェーダーにも次の二つを指定できます。模様が読む座標 `Pg` を変えます。

- `(space-scale 2.1)`: 座標の倍率。大きいほど模様が細かくなります。
- `(space-axes 2 0 1)`: 座標の並べ替え。木目やレンガの向きを変えます。

横長の画像は `(render (height 750) (spp 128) (depth 3) (aspect 1.333333))` のように
`aspect` (幅 / 高さ) を指定します。省略すると 3:4 の縦長です。

## SQM との違い

- `diffuse` と `specular` は Alaya の点光源と平行光で計算します。
- `ambient` の係数はパストレースの間接光に、`trace` の係数は鏡面反射になります。
  シェーダーがこの二つに対して線形であることを前提にします。
- ノイズは Alaya 独自の実装なので、模様の細部は SQM と一致しません。
- 透過 (`Oi`) と屈折、テクスチャ、`links`、`pbr` には対応していません。
  `:volume`、`:displacement`、`:light` シェーダーも使えません。
- 座標変換はすべてワールド座標です。メッシュの UV はありません。
