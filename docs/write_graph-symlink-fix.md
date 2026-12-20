# Alaya-Mac: write_graph の相対パス不一致 (2026-12-20)

- 場所: /Users/user/Alaya-Mac/graph.py `write_graph`
- 症状: `python3 test_volume.py metal` の最後 (test_volume.py:132) で AssertionError。
  .alaya を書き出して読み直すと `volumes` が一致しない。
- 原因: macOS の `/var` -> `/private/var` シンボリックリンク。
  読み込み時のシェーダ/メッシュのパスは `.resolve()` 済み (`/private/var/...`) だが、
  `write_graph` は未解決の `path.parent` (`/var/...`) を基準に `os.path.relpath` していた。
  結果 `../../../../private/var/...` が書かれ、再読み込みで `/private/private/var/...` になった。
- 修正: `write_graph` の先頭に `path = Path(path).resolve()` を追加。
- 確認: `test_volume.py metal` が `PASS volumes`、`test_graph.py` も PASS。
- 注意: 一時ディレクトリ (/var/folders/...) を使うテストで再発しやすい。
