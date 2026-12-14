# 夕暮れの山稜

AlayaにCPUのボリューム雲を追加する試作です。Alayaのメッシュと雲は同じ視線で
描画されます。手前の山に当たった視線では、雲の積分を山の表面までで止めます。

```sh
python3 examples/clouds/make_ridges.py
./alaya clouds examples/clouds/EveningRidges.alaya examples/clouds/EveningRidges.json build/EveningRidges.png --height 720 --spp 8
```

カメラ、山の形状、山の照明はAlayaシーンにあります。
JSONの `lobes` で楕円体の中心と半径を、`seed` で細部の形状を調整できます。
`sun` は雲から見た光源方向です。山を照らす方向光には逆向きのベクトルを指定します。

密度場はシード付きの3Dノイズで楕円体の輪郭を削って生成し、太陽方向の光学的厚さを
事前に計算します。描画時は視線方向に透過率と散乱を積分します。山の表面には
Alayaの直接照明と距離に応じた霞を使います。雲の散乱は近似で、雲が地形に落とす
影や風による時間変化は試作の対象外です。

着想元はLovis Odinの [Cloud Lab](https://github.com/lovisdotio/cloud-lab) の公開READMEです。
実装とシーン素材はこの試作用に新規作成したものです。

## CUDA

`--backend cuda` を付けると、視線方向の積分を GPU で実行します。密度と太陽光の
グリッドは CPU で作ります。`nvcc` と 3 GiB 以上の空き VRAM が必要です。

```sh
./alaya clouds examples/clouds/EveningRidges.alaya examples/clouds/EveningRidges.json build/EveningRidges.png --height 2160 --spp 32 --backend cuda
```

対応するのは組み込みの単一の雲 (god rays を含む) だけです。DR シェーダと
複数ボリュームのシーンは CPU で描画してください。
