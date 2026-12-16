# SQM と Alaya の blob displacement

**記録日:** 2026-12-16
**対象:** SQM の SDF `displace` / native blob `deform` と、Alaya に追加した material displacement

## 要約

「SQMではblobを変形できず、Alayaで初めて可能になった」という理解は正確ではない。SQMには、SDFの面を押し出す `displace` と、native blobの密度場を変える `deform` があり、blobの `deform` は `:displacement` DSL シェーダーも呼べる。

今回 Alaya に追加したのは、これらと同じ機能ではない。Alayaでは、**融合したblob全体の等値面をひとつの面として扱い、その面の距離関数から shader の高さを引いて交差位置を解く**。これにより、blobへ通常の材質指定として高さシェーダーを適用できる。違いは「できる／できない」より、どの場を変えるか、また交差判定をどこで行うかにある。

## 1. 3つの方式を区別する

記号を次のように置く。

- `ρ(P)`: blob 寄与の合計密度
- `ρiso`: blob 表面を決める密度しきい値
- `d(P)`: SDFの符号付き距離
- `h(P)`: displacement shader が返す高さ
- `a`: 変位振幅
- `Wᵢ(P)`: SQM の blob 変形で使う support 境界用の窓関数

| 方式 | 変更する量 | 表面の式 | 結果 |
|---|---|---|---|
| SQM SDF `displace` | SDFの距離値 | `d'(P) = d(P) − a·h(P)` | SDF面を高さに沿って押し出す |
| SQM blob `deform` | 各blobが足す密度 | `ρ'(P) = Σᵢ[ρᵢ(P) + Wᵢ(P)·aᵢ·gᵢ(P)]`; 表面は `ρ'=ρiso` | blobごとの変形密度が融合した等値面を変える |
| Alaya blob `displacement` | 融合blobの距離近似 | `d₀(P) = (ρiso−ρ(P))/|∇ρ(P)|`; `d'(P) = d₀(P) − a·h(P)` | 融合後のblob表面全体を高さ関数で押し出す |

SQMの `deform` は「密度場への変形」であり、`displace` は「距離場で表される面の変位」である。SQMではこの二つが別機能として実装されている。詳細はSQM側の既存文書 `~/sqm/docs/変位_displace_vs_deform.md` を参照。

## 2. SQMに既にあったblob変形

SQMのnative blobはWyvill型カーネルの密度を足し合わせ、等値面との交差を区間求根で調べる。SDFの `displace` は `dist/sdf.cpp` の距離評価に入り、`d − a·h(P)` を sphere tracing する。一方、blobでは `dist/intersect.cpp` が各blobの密度寄与に `deform` 項を加え、変形後の合計場 `ρ'` の等値面を区間求根する。

テキスト形式のblobには、解析パターンとDSLの両方を指定できる。DSL版の例は次のとおり。

```lisp
(blob (pos 0 0 0) (scale 1 1 1) (weight 2.6)
  (deform (mode dsl)
          (shader dfcrust)
          (amp 0.45)
          (lipschitz 160)
          (param freq 5.0)
          (param warp 0.45)))
```

SQM側での注意点は次のとおり。

- `deform` は各blobの密度寄与に加わる。したがって変形は各blobのローカル座標と寄与に結び付く。
- octreeのsupport境界で継ぎ目を出さないため、寄与量に応じた `deform_window` が必要。
- 融合部では各blobの変形密度が同じ合計場に入るため、模様が混ざり合う。
- DSL版は `lipschitz` を区間包囲に使う。小さく申告すると根を取りこぼし、輪郭が崩れる。
- 巨大な `blob-bulk` に対するDSL `deform` は、レコードごとの関数評価が高コストになるため、SQMの現行パーサでは無効化される。解析パターンは使える。

つまり、SQMにblob形状を変える方法がなかったわけではない。代替としての `deform` は既にあり、今回Alayaで扱う方式とは数式と適用単位が異なる。

## 3. Alayaで追加した経路

### 3.1 S式からshader callbackまで

Alayaでは、材質にシェーダー、振幅、Lipschitz上限、shaderパラメーターを書く。

```lisp
(material "bark"
  (color .58 .32 .13)
  (roughness .78)
  (metallic 0)
  (displacement
    (shader "waterwave")
    (amplitude .3)
    (lipschitz 6.2)
    (param freq .9)
    (param phase 0)
    (param crest .35)))

(object "metaball-form" (material "bark")
  (blob (iso 1)
    (ball (pos -.48 0 1.24) (scale .9 1.15 .93) (weight 2.6))
    (ball (pos .37 0 1.48) (scale .86 1.05 .88) (weight 2.4))))
```

処理は以下の順で進む。

1. `graph.py` が材質の `displacement` 宣言を読み、shaderとパラメーターを材質slotに結び付ける。
2. `dr_host.hpp` が `:displacement` クラスのDRシェーダーをロードし、任意のローカル座標 `P` で高さを評価するcallbackを用意する。
3. `BlobField` がblob密度と勾配を評価する。`blob.hpp` の距離近似は `d₀=(ρiso−ρ)/|∇ρ|` で、密度等値面 `ρ=ρiso` ではゼロになる。
4. `sdf.hpp` のレイ交差処理は、blob fieldの変位量込みの境界箱とレイの区間を求め、その区間で `d₀−a·h` がゼロになる箇所を探す。
5. ヒット位置の法線は、変位後の関数をworld空間で中心差分して求める。

このため変わるのは法線だけではない。レイが当たる位置そのものが動き、輪郭に現れる幾何変位になる。Alayaのpath tracerで交差関数を呼ぶレイに対して効果が出る。

### 3.2 なぜAlayaではこの方式が追加できたか

今回の鍵はshaderそのものではなく、Alayaのblob ray hit処理を拡張できたことにある。Alayaはblobを `BlobField` として保持し、レイ交差中に密度場を評価している。その評価をshader callbackと組み合わせて `d₀−a·h=0` を探せるようにした。

SQMのblob `deform` は、既存のdensity intersectionに per-blob の変形寄与と区間包囲を組み込む設計である。Alayaの新機能は、結合済みfieldの距離近似に材質heightを直接引く設計である。レンダラーが異なる交差経路を持ち、対象の値も「密度」と「距離近似」で異なるため、同じ `:displacement` シェーダーを呼べても演算結果は同じにならない。

Alayaではshader評価数がblob数そのものではなく、交差区間上のサンプル数に主に依存する。そのため、ひとつの結合fieldに対する材質displacementとして扱える。一方、ray sampleごとにDR shaderとfieldを再評価するので、変位なしのblobよりコストは高い。

## 4. 穴・亀裂の原因と修正

最初のAlaya版は、`d₀` の絶対値とdisplacementのLipschitz上限から適応的にステップを大きくしていた。しかし `d₀=(ρiso−ρ)/|∇ρ|` は等値面を共有する距離近似であり、空間全域で安全な下界を与える厳密SDFではない。特に斜めから見るレイでは、その距離近似を使った大きなステップが変位面との交差を飛び越え、黒い亀裂を作った。

修正後は、blobの境界箱でレイ区間を限定したうえで、区間全体を変位上限に応じた一定刻みで走査し、符号が変わる区間を22回の二分探索で詰める。今回の刻みは次の式で決まる。

```text
stepLocal = max(0.0001, min(0.05, 0.25 / (1 + amplitude·lipschitz)))
```

裂けが強く出た45度のフレームを通常経路と全域スキャン参照経路で比べると、通常経路だけに黒い裂けがあり、参照経路では消えた。原因を切り分けた後、一定刻みの探索に切り替え、その角度と48フレームのターンテーブル全体を再レンダリングして目視確認した。修正後は確認した全角度で裂けが見えなかった。

`verify_displacement.py` には標準・高周波・斜め入射のケースがある。ただし現行コードでは通常経路も参照経路も `scanDisplacedBlobUniform` を呼ぶため、この比較だけで二つの独立した交差アルゴリズムの正しさを証明するものではない。独立した確認材料は、修正前後での問題フレーム比較と、全ターンテーブルの目視である。一定刻みへの切替で、適応stepに比べて交差探索のコストが高くなった。

### 4.1 CUDA実装メモ

CUDAはデバイス側に `waterwave` の数式を実装し、材質slotの数値パラメーターを生成コードへ埋め込む。blobはGPU上で密度と勾配から距離近似を作り、SDFは既存の距離関数を使う。どちらも変位を含む有界区間を一定刻みで走査し、交差区間を22回の二分探索で詰める。法線は変位後の場を中心差分する。

作業コピーで `BACKEND=reference ALAYA_DISPLACEMENT_REFERENCE=1` による共有デバイスコードの低解像度レンダーを行い、CPU画像との差は平均0.025/255、最大9/255（1 spp）だった。これはCUDA実機での検証ではない。

その後、2026-12-16に223号機（RTX 3080）のCUDA実機で、メタボール動画 `render_displacement_wiggle.py` を使って確認した。条件は360×240、32 spp、depth 6。

| 項目 | 結果 |
|---|---|
| CPU画像との差（フレーム4） | 平均0.018/255、最大18/255 |
| 119フレームの描画（CUDAプロセス全体） | 16.6秒 |
| 動画の書き出し | 7.9秒 |
| コンパイルを含む全体 | 39.4秒 |

CPUとの画像比較は1フレームだけで、高い解像度の動画や大きなfieldでの所要時間は測っていない。一定刻み走査は高コストになり得るため、条件を変える場合は改めて測定する。

### 4.2 Metal実機の確認

2026-12-16にMacBook AirのMetal実機で `python3 test_displacement_gpu.py metal` を実行し、3ケースとも合格した。条件は360×240、8 spp、depth 6。差はCPU画像との比較。

| ケース | 平均 | 最大 | 5/255超 | Metal | CPU（同じMac） |
|---|---|---|---|---|---|
| メタボール | 0.029/255 | 21/255 | 0.012% | 0.11秒 | 0.58秒 |
| 鏡面のメタボール | 0.022/255 | 12/255 | 0.025% | 0.11秒 | 0.57秒 |
| SDFの球 | 0.082/255 | 183/255 | 0.090% | 0.11秒 | 0.76秒 |

この測定ではSDFの球のごく一部の画素に大きな差が出た（CUDAでも最大184/255）。次の4.3の修正後は、CUDAとMetalのどちらの実機でも最大37/255に減った。メタボール2ケースの差は、修正の前後で変わらなかった。

### 4.3 反射直後の自己交差

走査の最初の点で `|d₀−a·h|` が閾値 `0.000075` 未満なら命中とする判定があった。変位後の場の勾配が小さい場所（例では0.12〜0.14）では、面から0.00045離した反射光線の始点でもこの条件を満たす。光線は出発した面に当たり続け、`depth` を増やしても黒い画素が残った。

始点での判定をなくし、その後の走査で符号の変化か閾値を見るようにした。`depth` 不足による黒とは別の原因で、`depth` を上げて減らない黒はこちらを疑う。

### 4.4 動画の一括描画

`wave_batch.py` は最初に1回だけコンパイルし、カメラと波の値だけを替えて全フレームを続けて描く。`BACKEND=cuda` または `BACKEND=metal` で `render_displacement_wiggle.py` を実行すると使われる。出力先は `build/wave-<backend>/` の下。

2026-12-16の実測（360×240、32 spp、depth 6、119フレーム）:

| 処理 | Metal（MacBook Air） | CUDA（RTX 3080） |
|---|---|---|
| 描画プロセス | 26.1秒 | 16.2秒 |
| 動画の書き出し | 2.0秒 | 7.0秒 |
| コンパイルを含む全体 | 29.7秒 | 36.5秒 |

一括描画と1枚ずつの描画の差は `python3 test_wave_batch.py metal`（または `cuda`、`reference`）で確かめる。3フレームの比較で、平均差の最大はMetalが0.032/255、CUDAが0.001/255、参照モードは完全一致だった。

## 5. 解釈上の注意と制約

- **SQM `deform` の `amp` とAlaya `amplitude` は同じ意味ではない。** SQMでは密度の加算量で、面移動量は概ね `amp·g/|∇ρ|`。Alayaでは距離近似から引くheightのスケール。
- **Alayaの距離は近似値。** 分母に密度勾配の大きさを使うため、厳密なユークリッド距離ではない。`d₀−a·h=0` は変位表現として動作するが、常に元の面法線方向へ厳密距離 `a·h` だけ押すことや、体積を保つことを保証しない。
- **高さ関数は有界で、Lipschitz上限を正しく申告する必要がある。** Alayaはシェーダー値を `[-1,1]` にclampし、`amplitude·lipschitz` を交差刻みの制限に使う。過小な上限や非常に高い周波数は交差の取りこぼしにつながり得る。
- **現在の走査数には上限がある。** 1区間あたり最大32,768サンプル。大きなfieldや極端な高周波では、必要刻みを確保できない場合がある。
- **`waterwave` は `[0,1]` の高さを返す。** Alayaが `[-1,1]` にclampした後に振幅を掛けるため、このシェーダーの変位は0〜`amplitude`の範囲で、ゼロ中心の正負変位ではない。正負対称の凹凸が必要ならshader側で高さを `2h−1` に写す。
- **CUDAとMetalは限定対応。** GPU上で `waterwave` を評価し、blobと暗黙SDFの交差・法線に反映する。現段階では他の変位shaderは未対応で、明示エラーにする。Metalも同じ `device_fields.h` を使い、同じ範囲に対応する。動画の一括描画 `wave_batch.py` はCUDAとMetalで使える。
- **SQM `blob-bulk` と同じ制約ではない。** Alayaのbulk blobは同じ `BlobField` に入るため同じ材質経路を利用できるが、ray interval scanのコストは残る。

## 6. 実装と確認箇所

| Alaya | 役割 |
|---|---|
| `graph.py` | 材質DSLの解析、shader slotと振幅・Lipschitzの保持、field境界の余白 |
| `dr_host.hpp` | DR `:displacement` shaderのロード、パラメーターslot、座標評価 |
| `blob.hpp` | blob密度・勾配と `d₀=(ρiso−ρ)/|∇ρ|` |
| `sdf.hpp` | SDF/blobの変位交差探索、二分探索、変位後の法線 |
| `path.h` | displacement付きblobのray hit選択 |
| `device_fields.h` | CUDA/Metal共有のwaterwave評価、交差探索、法線 |
| `accelerator.py` | CUDAとMetalではwaterwaveのみ許可し、シーン値をデバイスコードへ渡す |
| `examples/lisp/DisplacementMetaball.alaya` | シーン例 |
| `examples/lisp/render_displacement_turntable.py` | 交差判定確認用ターンテーブル |
| `examples/lisp/render_displacement_wiggle.py` | shader parameterを動かすループアニメーション |
| `examples/lisp/wave_batch.py`、`wave_batch.hpp` | CUDA/Metalの一括描画と、フレーム値の入力・PPM出力 |
| `test_wave_batch.py` | 一括描画と1枚ずつの描画の比較 |
| `verify_displacement.py` | 通常・高周波・斜め入射ケースの比較 |
| `test_displacement_gpu.py` | CUDA/Metal/参照モードとCPUの画像比較 |

SQM側の対応箇所は `~/sqm/dist/sdf.cpp`（SDF `displace`）、`~/sqm/dist/intersect.cpp`（blob `deform` と区間求根）、`~/sqm/dist/sexp_input.cpp`（DSL解析）、既存解説 `~/sqm/docs/変位_displace_vs_deform.md`。
