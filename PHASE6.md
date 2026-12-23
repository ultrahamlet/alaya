# Phase 6 · Alaya 4.0 preview

Alaya v0.2 / v0.3 のS式を利用。既存の五重塔用3ツールも維持。

| MCP | 操作 |
|---|---|
| alaya_scene_create | template に Radio、Studio、Fusion または source にシーン全文を指定 |
| alaya_scene_read | id でソースを取得。省略すると直近20件のIDを取得 |
| alaya_scene_edit | id と changes または source で別の版を作成 |
| alaya_solid | Bob-Pipe または Sculta-Pipe で部品を追加、変更 |
| alaya_scene_render | PNGと色の統計を返す。compare に同じ解像度の render_id を指定すると平均絶対差も返す |
| alaya_status | 使えるバックエンド、描画の上限、DRシェーダー名。shader を指定するとその引数の一覧 |
| alaya_scene_volumes | 雲、霧、煙、炎、光芒、陽炎をシーンに設定、削除 |
| alaya_scene_export | サーバー上の build/agent/シーンID/Scene.zip に保存 |

変更後は返された新しいidを使う。旧版を再編集して分岐できる。例は以下の通り。

Linux x86-64 の `alaya_solid` は、標準で Bob を使用する。既存の Sculta レシピを実行する場合は、MCP サーバーの起動時に `ALAYA_MODELER=sculta` を指定する。Bob の導入手順と Landlock の要件は [README の Solid editing](README.md#solid-editing) を参照。

```json
{"id":"0123456789abcdef","changes":[{"target":"enamel","field":"color","values":[0.87,0.73,0.49]}]}
```

changes の各項目は values（数値1〜3個）、expression（フィールド全体のS式）、remove（true で削除）のどれか1つを持つ。
ガラス、DRシェーダー、変位、画像の縦横比、SDF、メタボールも編集できる。

```json
{"id":"0123456789abcdef","changes":[
  {"target":"render","field":"aspect","values":[1.5]},
  {"target":"enamel","field":"shader","expression":"(shader \"wood\" (ring-scale 14))"},
  {"target":"brass","field":"ior","values":[1.5]}]}
```

物体、光源、材質の追加と削除は source で行う。構文は alaya_scene_create の説明に含まれる。
シェーダーはホストのコアにある名前だけを受け付け、.lisp のパスは拒否する。
blob-bulk と連番描画はMCPから使えない。サービスは ALAYA_CPU_ONLY=1 のためCPUだけを提示する。

### 雲・霧・煙・炎

alaya_scene_volumes に id と volumes を渡すと、以後の alaya_scene_render がボリュームも描画する。
設定は版ごとにシーンと一緒に保存され、編集しても引き継がれる。形式は `./alaya clouds` の複数ボリューム用JSONと同じ。
bounds は lobes から、sun は最初の平行光から補う。削除は `"remove":true`。

```json
{"id":"0123456789abcdef","volumes":[{"name":"cloud",
  "lobes":[{"center":[-9,45,17],"radius":[9,6,4]},{"center":[-3,46,20],"radius":[7,6,5]}],
  "dr_volume":{"shader":"volumetriccloud","params":{"scale":0.65,"coverage":0.59,"density-gain":2.4}},
  "motion":{"phase":[0.6,0.1,0]}}]}
```

- シェーダーは volumetriccloud、volumetricfog、volumetricsmoke、volumetricsmokepuffs、volumetricfire。引数は alaya_status の shader で調べる。
- alaya_scene_render の time（秒）で motion に沿って動く。grid_scale（0.35〜1）を下げると速い。
- 作例は template の MixedValley（雲・霧・煙）、Kiln（煙）、Furnace（炎）。
- 夕空になり、地面は自動では描かれない。間接光はなく、DRシェーダー、bump、変位は単色で描かれて warnings に出る。CPU専用。
- 書き出したZIPの Volume.json は `./alaya clouds Scene.alaya Volume.json out.png` で描画できる。

### アニメーション

3つのツールで、MP4を作る。描画は裏で進み、呼び出しはすぐ戻る。

1. alaya_animation_create … 動きを用意し、animation の ID を返す。方法は2つ。
   - `{"folder":"名前"}`：用意済みフォルダの `data/Scene.alaya` と `data/frames/0000.json`〜をそのまま読む。引数なしで呼ぶとフォルダの一覧。`scene_at`（秒）でその瞬間を編集できるシーンにする。
   - `{"id":"シーンID","seconds":4,"tracks":[...]}`：ボリューム、物体、カメラをキーフレームで動かす。
2. alaya_animation_render … `preview`（秒、最大8個）で確認用の1枚を描く。なければMP4の描画を始め、job の ID を返す。同じ設定で呼び直すと、途中からの続きになる。
3. alaya_animation_status … 進み具合、残り秒数、完成したMP4の場所。`"cancel":true` で中止。

```json
{"id":"0123456789abcdef","seconds":4,"tracks":[
  {"targets":["body","eyes"],"wave":{"move":[0,0,0.12],"period":2},"keys":[{"t":0,"move":[6,0,0]},{"t":1.5,"move":[0,0,0]}]},
  {"targets":["eyes"],"keys":[{"t":2,"scale":[1,1,1]},{"t":2.1,"scale":[1,1,0.1]},{"t":2.2,"scale":[1,1,1]}]}]}
```

- キーの項目は move（元の位置からのずれ）、rotate（度）、scale、tint、params、カメラは from、at、fov。`名前#0` で1つの lobe だけを動かせる。
- 最大60秒・1440コマ。同時に描画するのは1本。全コマのPNGは `build/agent/<job>` に残り、自動削除されない。
- `data/Animation.json`（任意）に fps、height、spp、depth、grid_scale の既定値を書ける。
- フォルダの中のスクリプトは実行しない。読むのは Scene.alaya、Animation.json、frames の番号付きJSON、同じ階層のOBJだけで、外へのリンクは拒否する。
- サービスの環境変数 `ALAYA_IMPORT` が読み込み元の親フォルダ、`ALAYA_EXPORT` が完成したMP4のコピー先。未設定なら、その機能は使わない。既存のファイルは上書きしない。
- ワーカーを再起動すると描画は止まる。同じ設定で alaya_animation_render を呼べば続きから進む。ffmpeg が必要。

## ローカル

Python 3.10以降、C++17、Node.jsを使用。リポジトリ直下で実行する。

```bash
./alaya mcp
```

llamAmpere が同じホストの 127.0.0.1:8080 で起動中の場合は次のコマンドで自動操作できる。

```bash
./alaya agent 'Radioのenamelをアイボリーに編集して描画し、ZIPに保存'
```

最大12操作、CPU描画3回、各640px高・16sppまで。通常は数値で評価する。画像入力対応モデルのみ agent の後に --vision を追加する。MCPで直接接続する場合はこの回数制限は適用されない。信頼するローカル利用者に限定する。履歴と画像は自動削除されない。

## 183番

Mac側で build/tower.obj がなければ BACKEND=cpu ./alaya build 96 1 を先に実行する。
bash VerifyPhase6_183.command は新規ディレクトリで検証する。--agent を加えると実際のロード済みモデルでも試験する。各実行は別ディレクトリを使う。

bash VerifyPhase6_183.command --activate は検証後に既存のユーザーサービスのワーカーを切り替える。HTTPゲートウェイ、キー、SSHトンネルは維持する。切替時は処理中のジョブが終了するため、空いている時に行う。MacのMCP設定で再接続し13ツールを確認する。URL は http://127.0.0.1:8765/mcp 。既存 X-Alaya-Key を使用。proxy と Authorization はオフ。

元に戻す場合は183番で以下を実行する。

```bash
rm -f ~/.config/systemd/user/alaya-mcp.service.d/60-alaya-preview.conf
systemctl --user daemon-reload
systemctl --user restart alaya-mcp.service
```

## テスト

python3 test_agent.py --demo でラジオの変更前後を描画する。test_loop.py はモデル応答を模擬する。test_phase6_http.py はポートを開かずにHTTP処理を検証する。test_mcp.py は五重塔用。
test_scene_volumes.py は雲・煙・炎のツールを確認する（DRコアが必要）。
test_animation_tools.py はキーフレーム、フォルダの読み込み、MP4、中止と再開を確認する（DRコアとffmpegが必要）。
test_scene_tools.py は説明の作例、changes、シェーダーの検証を確認する（DRコアが必要）。
