# Alaya DR 8A / 8B — macOS arm64

コアは環境変数 `DR_CORE`、`~/Projects/dr_sbcl/lib/shader-cloud.core`、
`~/Projects/dr_sbcl/lib/shader.core` の順で選択します。
SQMのビルド用ファイルは既定で `~/Projects/sqm/dist` を使います。
パス指定は DR_CORE と SQM_DIST。SQMの dr_shader.h、dr_shader_abi.h、
dr_shader_tls.c、shade_dr.cpp のPerlin実装がビルド時に必要です。
同一世代の信頼できるローカルのコアとヘッダーを組み合わせてください。

Alayaのルートから実行します。

```sh
python3 examples/dr-room/model.py
./alaya dr examples/dr-room/LivingRoom1970s.alaya examples/dr-room/room.json build/room.png --height 750 --grid 4
./alaya dr examples/dr-room/LivingRoom1970s.alaya examples/dr-room/plain.json build/plain.png --height 750 --grid 4
python3 test_dr.py
```

model.py はデモの .alaya とOBJを同じフォルダのassetsへ再生成します。
JSONのキーは .alaya の材質名です。未指定の材質にはAlayaの標準材質を使います。
shader は wood / marble / brick / ceramic。scale はワールド座標の倍率です。
木目の軸は axis 2 が Z、0 と 1 が X。レンガの axis は0がYZ、1がXZ、2がXYです。
木目・石・レンガはDRのCiを無照明の色として取り出し、Alayaで直接照明を計算します。
陶器はAlayaの拡散色にDRの光沢を加算します。Krは0です。
ワールド座標のためオブジェクトを動かすと模様がずれます。
画面は4:3、固定格子の一辺は1〜5。--grid 4 なら16サンプルです。
CPU直接照明専用の試作で、既存の通常レンダーは従来の経路を使います。
