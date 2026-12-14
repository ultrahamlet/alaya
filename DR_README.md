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

## ボリュームシェーダー (雲、煙、炎)

`./alaya clouds` の DR ボリュームは、ビルド済みのコアを読み込みます (CPU のみ)。
コアは環境変数 `DR_CORE`、`~/Projects/dr_sbcl/lib/shader-cloud.core`、
`~/Projects/dr_sbcl/lib/shader.core` の順で選択します。

## SQM との関係

SQM のインストールは不要です。コアとの呼び出し規約に必要なファイルは
[dr_abi](dr_abi/README.md) に写しがあります。
