# 申し送り: DR シェーダーの考え方を Metal に引き継ぐ

作成日 2026-12-15。対象コミット `a814b67`。

Mac の GPU (Metal) でも、`.lisp` のシェーダーを使えるようにするための方向性です。
Metal 側は未着手で、この文書の Metal に関する部分は**実機で確認していません**。
Linux (CPU と CUDA) で動いている仕組みと、そこから読み取れる注意点をまとめます。

## 実装と検証の追記

組み込み方式のサーフェス経路を追加しました。`accelerator.py` が Lisp からコードを生成し、
`metal.mm` がランタイムと一緒に MSL ソースへ展開します。ボリュームと独立した
`.metallib` への対応は、今回の変更には含みません。

Mac の CPU で DR コアの読み込みを確認しました。Metal 用の変換結果を CPU のデバイス参照
経路で動かすと、wood、marble、stripes は CPU コアの描画と平均 0.01735/255 の差でした。
Metal の GPU を取得できなかったため、MSL コンパイルと GPU 描画は未検証です。
実機の Terminal で `python3 test_metal_dr.py` を実行すると、CPU と Metal の画像を
比較できます。GPU のない環境では `python3 test_metal_dr.py reference` が使えます。

## 引き継ぎたい考え方

1. **シェーダーの元は1つの `.lisp`**。CPU 用、GPU 用に別のコードを書かない。
2. **シェーダーはレンダラー本体から切り離す**。本体を変えずに、シェーダーだけを
   デザインし、コンパイルし、渡し、入れ替えられること。
3. **`dr_sbcl` と SQM の資産をそのまま使う**。シェーダー言語も呼び出し規約も変えない。
4. **どのバックエンドでも同じ絵になる**。ノイズや光の計算を揃える。

## 現在の仕組み

| | シェーダーの形 | 切り離し | 状態 |
|---|---|---|---|
| CPU (Linux、Mac) | コア (`.core`) を実行時に `dlopen` | できている | Linux で確認済み。Mac は未確認 |
| CUDA | `.lisp` を C に変換し、描画ごとに組み込む | できていない | 確認済み |
| Metal | なし。シェーダーを使うシーンはエラーで止まる | — | 未着手 |

関係するファイルです。

| ファイル | 役割 |
|---|---|
| `dr_lisp.py` | コアの作成 (`build_core`)、コアの検索 (`core_paths`)、材質の表 (`core_table`)、C への変換と書き換え (`translate`、`rewrite`、`header`) |
| `dr_build.lisp` | SBCL でコアを作る |
| `dr_export.lisp` | SBCL で `.lisp` を C に変換する (コアは作らない) |
| `dr_surface.hpp` | シェーダーが呼ぶ関数の実装 (光、ノイズ、ベクトル)。CPU と CUDA で共通 |
| `dr_host.hpp` | CPU 専用。コアを読み込み、SQM の関数表 `stf` を `dr_surface.hpp` につなぐ |
| `dr_abi/` | コアとの呼び出し規約 (SQM からの写し) |
| `path.h` | `#ifdef ALAYA_LISP` の2か所でシェーダーを呼ぶ |
| `accelerator.py` | バックエンドごとのビルド。Metal でシェーダーを拒否しているのもここ |

## Metal でまず目指す形: CUDA と同じ「組み込み」

GPU は CPU 用のコアを読み込めません。最初の一歩は CUDA と同じ方式が現実的です。

Metal のバックエンドは、すでにこの方式と相性のよい作りになっています。
`metal.mm` は `path.h` を**文字列として読み**、`#include "device.inc"` をシーンの
コードに置き換えて、`newLibraryWithSource` で実行時にコンパイルしています。
同じ場所に、変換したシェーダーを差し込めます。

### 作業の順番

1. **差し込み口を作る。** `metal.mm` は `#include "device.inc"` しか置き換えません。
   `path.h` の `#include "dr_surface.hpp"` と、その中の `#include "drshaders.inc"` も
   文字列で展開し、`ALAYA_LISP` を定義する必要があります
   (`MTLCompileOptions.preprocessorMacros`、または先頭に `#define` を足す)。
2. **`accelerator.py` を直す。** `chosen=='metal'` でも `dr_lisp.header(scene)` を
   呼んで `drshaders.inc` を作り、ファイルの場所を `metal.mm` に渡します
   (今の `ALAYA_METAL_SCENE` と同じやり方)。あわせて
   `DR shaders need the cpu or cuda backend` の制限を外します。
3. **`dr_surface.hpp` を Metal の言語で通す。** 下の「要注意」を参照。
4. **変換した C を Metal の言語で通す。** `dr_lisp.rewrite` に Metal 用の書き換えを足します。
5. **CPU と比べる。** `examples/lisp/Shaders.alaya` を CPU と Metal で描き、差を測ります。
   CUDA では平均 0.0001、最大 5/255 でした。これを目安にします。

### 要注意: Metal の言語 (MSL) で通らない可能性があるもの

`path.h` は C++、CUDA、MSL の3つで通る書き方に揃えてあります (`FN`、`LOCAL`、`DEV`
のマクロ)。`dr_surface.hpp` と変換後の C は、**CUDA までしか考えていません**。
次の点は MSL で問題になる可能性が高いので、最初に確かめてください。

- **ポインター。** `Context` に `Float *surfaceArgs[32]` と `const Scene *scene` があり、
  関数の引数も `Float *` や `Context *` です。MSL はポインターにアドレス空間の指定
  (`thread` など、`path.h` の `LOCAL`) を求め、構造体の中のポインターには制限があります。
  `surfaceArgs` は添字で `store` を直接読む形に、`Context *` は参照に変えるのが
  よさそうです。変換後の C は `sgv->surfaceArgs[i][k]` と書くので、`rewrite` で
  置き換えます。
- **`float` 用の関数名。** `sqrtf`、`sinf`、`floorf`、`fabsf` などを使っています。
  MSL には `f` 付きの名前がありません。`path.h` は `sqrt` などを使っています。
- **関数内の `static const` 配列。** Perlin ノイズの順列表 (`perm`) です。
  MSL ではファイルの先頭に `constant` で置く必要があるかもしれません。
- **`double`。** MSL にはありません。変換後の C の型は `typedef float Float` に
  揃えてありますが、数値リテラルに `f` がないものが混じると問題になります。
- **文字列。** `typedef const char *String` があります。文字列引数を取る関数
  (`texture`、`transform`) は MSL では使えません。今も実質未対応なので、
  Metal ではそのシェーダーを拒否するのが安全です。
- **再帰と関数ポインター。** MSL では使えません。今のコードには無いはずですが、
  シェーダーの `trace` を本物のレイに変えるときは注意してください
  (今は係数を測るだけで、レイは `pathSample` のループが飛ばします)。

### 変えてはいけないところ

- **ノイズ。** `dr_surface.hpp` の `perlin` は、SQM の `shade_dr.cpp` と同じ順列表と式です。
  ここを変えると、SQM とも CPU とも模様が合わなくなります。
- **光の測り方。** シェーダーを4回呼び、発光、直接光、`ambient` の係数、`trace` の係数を
  別々に測っています。`ambient` は間接光に、`trace` は鏡面反射になります。
  Metal でも同じ手順にしてください。
- **`.lisp` と `dr_sbcl`。** Metal のために `.lisp` の書き方を変えない。
  足りないものは Alaya 側の変換 (`rewrite`) で吸収します。

## その先: GPU でも切り離す

組み込み方式は「元は1つの `.lisp`」は満たしますが、「切り離し」は満たしません。
描画のたびに SBCL と `dr_sbcl` のソースが必要です。次の段階の案です。

- **Metal:** シェーダーごとに `.metallib` を作り、これを GPU 用のコアとして配る。
  Metal には、実行時に別のライブラリの関数をつなぐ仕組み
  (dynamic library、`MTLLinkedFunctions`) があります。これが使えれば、
  CPU の `.core` と同じように、ファイルを差し替えるだけで入れ替えられます。
  対応する OS とハードウェアの条件は未調査です。
- **CUDA:** 同じ考えで、シェーダーごとの中間コードを実行時にリンクする (nvJitLink)。未検証です。
- **つなぎの案:** 変換後のシェーダーのコード (`drshaders.inc` 相当) をファイルとして配る。
  受け取る側に SBCL は要らなくなります。バイナリではありませんが、
  「シェーダーだけを渡して入れ替える」は実現できます。

どの案でも、コアの形式を1つに決めておくと扱いやすくなります。たとえば
`stripes.core` (CPU)、`stripes.metallib` (Metal) を同じ場所に置き、
`core_paths` と同じ順番で探す、という形です。

## 未確認のこと

- Mac では、CPU のコア方式も含めて、今回の変更を一度も動かしていません。
  `accelerator.py` は Mac で `-Wl,-export_dynamic` を使います。コアが `sgv` と `stf` を
  本体から解決できるかを、最初に確かめてください (Linux では `-rdynamic` が必要でした)。
- `dr_sbcl` の245本のうち、描画を確かめたのは wood、marble、brick、ceramic、stripes の5本です。
- CUDA で変換できるのは292本中167本でした (テクスチャ、`pbr`、`links` などは対象外)。
  Metal でも同じか、それより少なくなります。
- ボリュームシェーダー (雲、煙、炎) は CPU 専用です。密度を CPU で焼いてから積分するので、
  Metal に移すなら積分だけを GPU に載せる形になります (CUDA の `cloud_volume.hpp` が参考)。

## 確認に使うコマンド

```sh
./alaya core examples/lisp/stripes.core examples/lisp/stripes.lisp
BACKEND=cpu   ./alaya examples/lisp/Shaders.alaya build/Shaders_cpu.png
BACKEND=metal ./alaya examples/lisp/Shaders.alaya build/Shaders_metal.png
python3 test_dr.py
```

説明は [examples/lisp/README.md](examples/lisp/README.md) と [DR_README.md](DR_README.md) にあります。
