# dr_sbcl のシェーダーを Alaya で使う

`dr_sbcl` の `.lisp` サーフェスシェーダーを、Alaya の材質に指定できます。

```lisp
(material "wood"    (color .9 .9 .9) (shader "wood" (ring-scale 14)))
(material "stripes" (color .9 .85 .7) (shader "stripes.lisp" (frequency 3)))
```

- `"wood"` のような名前だけの指定は、`dr_sbcl` のシェーダーです。
- `.lisp` で終わる指定は、シーンファイルから見た相対パスです。
- 括弧の中はシェーダーの引数です。色と点は数値を3つ書きます。

## シェーダーコア (CPU)

CPU の描画は SQM と同じく、ビルド済みの**シェーダーコア**を実行時に読み込みます。
コアはレンダラーと別のファイルなので、コアだけを渡したり、入れ替えたりできます。
描画には SBCL も `.lisp` のソースも要りません。

コアを探す順番は次のとおりです。先に見つかったシェーダーを使います。

1. シーンが指定した `.lisp` と同じ場所の `.core` (`stripes.lisp` なら `stripes.core`)
2. 環境変数 `DR_CORE` (`:` 区切りで複数指定可)。未指定なら `$DR_HOME/lib/shader.core`

コアを作るコマンドです。SBCL と `dr_sbcl` が必要です。

```sh
./alaya core examples/lisp/stripes.core examples/lisp/stripes.lisp   # .lisp から
./alaya core build/mine.core wood marble brick                        # dr_sbcl の名前から
```

`dr_sbcl` の全シェーダーのコア (`lib/shader.core`) は、`dr_sbcl` で
`sbcl --script build-all.lisp` を実行して作ります。SQM 用にビルドしたコアも、そのまま使えます。

- シーンの `.lisp` にコアがまだないときは、最初の描画で自動的に作ります。
- `.lisp` を書き換えたら、上のコマンドでコアを作り直してください。古いときは警告が出ます。
- コアは OS と CPU ごとに別です。リポジトリには入れていません (`.gitignore`)。
- 呼び出し規約のヘッダーは [dr_abi](../../dr_abi/README.md) にあります。SQM のインストールは不要です。

## CUDA と Metal

GPU は CPU 用のコアを読み込めません。`BACKEND=cuda` または `BACKEND=metal` のときは、`.lisp` を C に変換して
レンダラーと一緒にコンパイルします。SBCL と `dr_sbcl` のソースが毎回必要で、
`.lisp` の変更は次の描画に反映されます。Metal は、変換結果を MSL のソースに組み込みます。
文字列の引数や文字列ベースのフックを持つシェーダーは、Metal 用の変換でエラーになります。
この経路はサーフェスシェーダーが対象です。`:volume` は引き続き CPU で描画します。

## 実行

```sh
./alaya examples/lisp/Shaders.alaya build/Shaders.png
BACKEND=cuda ./alaya examples/lisp/Shaders.alaya build/Shaders-cuda.png
BACKEND=metal ALAYA_STRICT_GPU=1 ./alaya examples/lisp/Shaders.alaya build/Shaders-metal.png
python3 test_metal_dr.py
python3 test_metal_dr.py reference
```

`dr_sbcl` の場所は `DR_HOME` (既定は `~/Projects/dr_sbcl`)、SBCL は `SBCL` で指定できます。

## 共通の指定

どのシェーダーにも次の二つを指定できます。模様が読む座標 `Pg` を変えます。

- `(space-scale 2.1)`: 座標の倍率。大きいほど模様が細かくなります。
- `(space-axes 2 0 1)`: 座標の並べ替え。木目やレンガの向きを変えます。

横長の画像は `(render (height 750) (spp 128) (depth 3) (aspect 1.333333))` のように
`aspect` (幅 / 高さ) を指定します。省略すると 3:4 の縦長です。

## SQM との違い

- `diffuse` と `specular` は Alaya の点光源と平行光で計算します。
- `ambient` の係数はパストレースの間接光に、`trace` の係数は鏡面反射になります。
  シェーダーがこの二つに対して線形であることを前提にします。
- ノイズは SQM と同じ Perlin ノイズです。CUDA の `vnoise` と `vfbm` だけは近似です。
- 透過 (`Oi`) と屈折、テクスチャ、`links`、`pbr`、`occlusion` には対応していません。
  ガラスは材質の `(ior 1.5)` を使ってください。
- `:displacement`、`:light` シェーダーは使えません。`:volume` は `./alaya clouds` で使います。
- 座標変換はすべてワールド座標です。メッシュの UV はありません。
