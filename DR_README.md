# Alaya と DR シェーダー

## サーフェスシェーダー

`dr_sbcl` の `.lisp` を材質に指定して使います。CPU は SQM と同じシェーダーコアを
実行時に読み込み、CUDA は `.lisp` をレンダラーに組み込みます。
指定方法は [examples/lisp/README.md](examples/lisp/README.md) を参照してください。

リビングのデモは wood / marble / brick / ceramic を使います。

```sh
python3 examples/dr-room/model.py
BACKEND=cuda ./alaya examples/dr-room/LivingRoom1970s.alaya build/room.png
python3 test_dr.py
```

model.py はデモの .alaya と、assets の OBJ を再生成します。材質ごとのシェーダー指定も
model.py にあります。ワールド座標の模様なので、オブジェクトを動かすとずれます。

## メタボール / SDF のバンプシェーダー

材質に `(bump (shader "dimpled") ...)` を指定すると、`dr_sbcl` の `:bump` シェーダーで
ヒット法線を変更します。UVがないため、法線の主軸に応じてワールド座標の2軸を
`s/t` として使います（箱型投影。z向きの面は x,y、y向きは x,z、x向きは y,z）。
球などの曲面では、主軸が切り替わる所に模様の継ぎ目が出ます。オブジェクト変形に追従する
UVではなく、現時点ではCPUレンダリング経路のみ対応します。`ior` を指定したガラスには
効きません。確認は `python3 test_bump.py` で実行できます。

```lisp
(material "bark" (color .58 .32 .13) (roughness .78) (metallic 0)
  (bump (shader "dimpled") (param s-frequency 3) (param t-frequency 3)))
```

`shader` に `.lisp` ファイルを指定する場合は、そのファイルをシーンからの相対パスで指定できます。
表面シェーダーとバンプシェーダーは同じ材質に併用できます。

## ディスプレイスメント指定（シーン記述）

材質に変位シェーダーと数値パラメーターを記述できます。

```lisp
(material "clay" (color .58 .32 .13) (roughness .78) (metallic 0)
  (displacement (shader "waterwave") (amplitude .035) (lipschitz 6.2)
    (param freq .9) (param phase 0) (param crest .35))
)
```

`amplitude`はローカル座標での最大変位幅、`lipschitz`はシェーダー出力の勾配上限です。
変位値は `[-1, 1]` に制限し、これらを使ってレイマーチの歩幅を制限します。
CPUは任意の変位シェーダー、CUDAとMetalは `waterwave` だけに対応しています。メタボールは変位面を
安定して拾うため、通常のレンダリングより処理時間が増えます。
メタボールの例は `examples/lisp/DisplacementMetaball.alaya` です。
高速な交差判定と全域スキャン参照版の比較は `python3 verify_displacement.py` で実行できます。
GPUとCPUの画像の比較は `python3 test_displacement_gpu.py metal` (または `cuda`、GPUなしなら `reference`) で実行できます。

## シーンの中の霧・霞 `(volume ...)` — 物の影が光の筋になる

`:volume` シェーダーを、サーフェスシェーダーと同じ絵の中で使います。CPU、CUDA、Metal に対応します。

```lisp
(volume "mist" (shader "enohaze.lisp" (density .02) (falloff 7))
  (min -10 -10 -1) (max 10 10 5)                    ; 霧のある範囲 (箱)
  (anisotropy .6) (ambient .04 .06 .11) (steps 16) (shadow-steps 4))
```

```sh
BACKEND=cuda ./alaya examples/enoden/Shafts.alaya build/Shafts.png   # 窓から差す光
python3 test_volume.py cuda                                          # 検査 (CPU と CUDA の比較)
```

- 視線上の各点から全部のライトへ影の光線を飛ばすので、物の影が霧に落ちます。ガラスを通った光には色が付きます。
- 霧は、床や壁に届く光も弱めます。映り込みと間接光の経路にも効きます。
- シェーダーは `t` に 1 単位長さあたりの濃さ、`Cl` に散乱の色、`Ci` に自分で光る色を書きます。
  `v` は箱の面で 0、中央で 1、`u` は箱の中の高さ (0–1) です。ライトを調べる関数は使えません。
- `anisotropy` は光源の方向を見たときの明るさの偏り (-0.95–0.95、0 は均等)、`ambient` は影の中の霧の明るさです。
- `steps` は視線上の点の数、`shadow-steps` は霧自身の影の細かさ (0 で計算しない) です。
  時間はおよそ「`steps` × ライトの数」に比例します。薄い霞は `steps` を減らし `spp` を増やす方が速く済みます。
- 複数置けます (8 個まで)。その場合の `steps` と `shadow-steps` は最大の値を全部に使います。
- 光の散乱は 1 回分の計算です。厚い雲の内側で光が回り込む明るさは、`ambient` か下の `./alaya clouds` で補います。
- Metal は未対応です。`./alaya clouds` の JSON とは別の機能で、1 つのシーンで同時には使えません。

## ボリュームシェーダー (雲、煙、炎)

デフォルトはCPUです。`./alaya clouds` の DR ボリュームは、ビルド済みのコアを読み込みます。
コアは環境変数 `DR_CORE`、`~/Projects/dr_sbcl/lib/shader-cloud.core`、
`~/Projects/dr_sbcl/lib/shader.core` の順で選択します。

### 単一の雲をMetalで描く

```bash
./alaya clouds examples/clouds/EveningRidges.alaya examples/clouds/EveningRidges.json \
  build/EveningRidges-metal.png --dr-volume --backend metal --height 360 --spp 4
python3 test_metal_cloud.py
python3 test_metal_cloud.py reference
```

CPUで密度と日照のグリッドを作り、Metalで不透明物との交差と雲のレイマーチを実行します。
`seconds volume bake` はグリッド生成、`seconds render after bake` は
レンダラーの準備・積分時間です。後者はMetalのカーネルコンパイル、転送、GPU実行も含みます。
`reference` は同じデバイス用コードをCPUで実行する検証モードです。
`--backend metal` では、GPUが使えない場合にエラーになります。

対象は組み込みの雲と `--dr-volume` の標準雲です。カスタムシェーダー、複数ボリューム、
発光、光芒、陽炎は、このMetal経路の対象外です。

## SQM との関係

SQM のインストールは不要です。コアとの呼び出し規約に必要なファイルは
[dr_abi](dr_abi/README.md) に写しがあります。
