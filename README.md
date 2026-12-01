# file-task-runner

選択したファイル／フォルダ内の各ファイルに対して、定義済みのコマンドを 1 ファイルずつ順番に実行するツール。

Windows のエクスプローラー「送る」、macOS の Finder クイックアクションから呼び出すことを想定している。Linux は対象外。

要件と決定事項の詳細は [docs/initial-requirements.md](docs/initial-requirements.md) を参照。

## 動作要件

- Python 3.11 以上
- [pipx](https://pipx.pypa.io/) または [uv](https://docs.astral.sh/uv/)
- 各タスクが利用する外部ツール（ffmpeg / ffprobe, claude CLI など）が PATH 上にあること。無い場合は実行前にインストール方法を表示して止まる
  - ffmpeg: Windows は `winget install Gyan.FFmpeg`（HAP 対応のフルビルド。essentials 版は HAP 非対応）、macOS は `brew install ffmpeg`
  - Windows で PATH を変えたあとは、サインアウト（またはエクスプローラーの再起動）をしないと「送る」から起動したときに反映されない

## インストール

```sh
pipx install git+https://github.com/Hidano-Dev/file-task-runner
# または
uv tool install git+https://github.com/Hidano-Dev/file-task-runner

runner install    # 「送る」/ クイックアクションを作成
```

開発時はリポジトリを clone して `pipx install -e .`（または `uv tool install -e .`）。

## 使い方

```
runner <task> <ファイル or フォルダ ...>
```

- フォルダは再帰的にファイルへ展開される
- タスクの `ext` に合わないファイルは無視される
- 1 ファイルずつ順に実行し、最後に成功 / 失敗 / スキップのサマリを表示して Enter 待ちになる
- 出力ファイルが既にある場合は、実行前に一覧を表示して `[O]上書き / [R]別名 / [S]スキップ / [C]キャンセル` を 1 回だけ聞く

| コマンド | 内容 |
|---|---|
| `runner <task> <path...>` | タスクを実行（`--on-exists overwrite\|rename\|skip\|cancel` で確認を省略、`--no-pause` で終了時に待たない、`--delete-source ask\|yes\|no` で元ファイル削除の扱い、`--rename-meta ask\|yes\|no` で Unity `.meta` リネームの扱い、`--param 名前=値` でタスクの入力値を指定） |
| `runner list` | タスク一覧 |
| `runner install` / `runner uninstall` | Windows「送る」/ macOS クイックアクションを作成・削除（タスクを追加したら `install` し直す） |
| `runner open-config` | ユーザー設定フォルダを開く |

## タスクを追加する

アプリ本体には触らず、ユーザー設定フォルダの `tasks/` に `*.toml` を置くだけで追加できる（`runner open-config` で開く）。組み込みタスクと同名なら上書きされる。

- Windows: `%APPDATA%\file-task-runner\tasks\`
- macOS: `~/Library/Application Support/file-task-runner/tasks/`

```toml
# tasks/my_tasks.toml
[convert_webm]
description = "WebM に変換"
cmd = ["ffmpeg", "-hide_banner", "-y", "-i", "{path}", "{output}"]
output = "{dir}/{stem}.webm"
ext = [".mp4", ".mov"]

[my_check]
script = "my_check.py"      # この toml と同じフォルダの my_check.py
pause = "on_error"
```

| キー | 内容 |
|---|---|
| `cmd` / `script` | どちらか必須。`cmd` はコマンドの配列（シェルを介さない）、`script` は Python スクリプト（`script.py <path> [<output>...]` として実行）。終了コード 3 は「対象外」としてスキップ扱い |
| `output` | 出力ファイル（文字列または配列）。衝突チェックに使い、`cmd` では `{output}` / `{output[1]}` で参照 |
| `stdout` | 標準出力を保存するファイル |
| `ext` | 対象拡張子 |
| `os` | `["windows"]` / `["macos"]` |
| `pause` | `"always"`（既定）/ `"on_error"` / `"never"` |
| `rename_meta` | `"never"`（既定）/ `"ask"`: 全ファイル処理後、成功したファイルの `<元ファイル>.meta` を `<出力>.meta` にリネームするか `[Y]/[S]` で確認（Unity の GUID 引き継ぎ）。出力が複数あるタスクは 1 つ目の出力から順に聞き、Skip すると次の出力について聞く。出力側に `.meta` が既にあれば触らない |
| `delete_source` | `"never"`（既定）/ `"ask"`: 全ファイル処理後、成功したファイルの元ファイルを削除するか `[Y]/[S]` で 1 回だけ確認。出力が全部できたものだけが対象（出力のないタスクでは削除しない）。残っている `<元ファイル>.meta` も一緒に削除。`rename_meta` と両方あるときはリネーム → 削除の順に聞く |
| `description` | 一覧・メニューに表示する名前 |
| `requires` | 必要な外部コマンドの配列（例: `["ffmpeg", "ffprobe"]`）。実行前に PATH 上にあるか確認し、無ければインストール方法を表示して止める |
| `params` | 実行時に 1 回だけ入力させる値。`[<task>.params.<名前>]` に `prompt`（質問文）/ `default`（空 Enter 時の値）/ `pattern`（受け付ける正規表現、全体一致）を書く。`cmd` / `output` では `{<名前>}`、`script` では環境変数 `RUNNER_PARAM_<名前の大文字>` で参照。`--param 名前=値` を渡すと聞かない |

```toml
[image_resize.params.size]
prompt = "Resize to (N or WxH)"
default = "1024"
pattern = '[1-9][0-9]*([xX][1-9][0-9]*)?'
```

プレースホルダ: `{path}` `{dir}` `{name}` `{stem}` `{ext}` `{output}` と `params` の各名前。

`script` からは `file_task_runner.colors`（ANSI 色、ハッシュカラー）を import できる。

## 組み込みタスク

| タスク | 内容 |
|---|---|
| `convert_mp4` | ffmpeg で MP4 に変換。完了後に `.meta` リネームと元ファイル削除を確認 |
| `convert_hap` | mov を HAP（Hap 1 / DXT1、アルファなし）に変換し `<名前>_hap.mov` で保存。解像度・FPS はそのまま、音声はコピー。縦横が 4 の倍数でないときは右下に黒を足す。HAP 対応の ffmpeg（libsnappy 入りのフルビルド）が必要。完了後に `.meta` リネームと元ファイル削除を確認 |
| `convert_flac` | wav / aiff を FLAC に変換（48kHz 超は 48k / 44.1k に、常に 16bit。精度が落ちるときだけディザ）。完了後に `.meta` リネームと元ファイル削除を確認 |
| `split_channels` | ステレオ音声を持つファイル（拡張子不問）の L/R を `_left.wav` / `_right.wav` に分割。元のサンプル形式のまま（劣化なし）。必要なチャンネルだけ `convert_flac` などにかける。完了後に `.meta` を `_left.wav.meta` → （Skip なら）`_right.wav.meta` にリネームするかと、元ファイル削除を確認 |
| `sha256` | SHA-256 を sha256sum 形式（`<hash> *<name>`）で `.sha256` に保存 |
| `claude_translate_jp` | claude CLI で日本語訳し `_jp` 付きで保存 |
| `image_resize` | 実行時に聞いたサイズ（`1024` で正方形、`1920x1080` で縦横指定、既定 1024）にリサイズし、同じフォルダに `<名前>_<サイズ>.<拡張子>` で保存。完了後に `.meta` リネームと元ファイル削除を確認 |
| `check_image_size` | 画像サイズを拡張子別の色で表示（2048 超は赤） |
| `ffprobe_simple` | codec / 解像度 / FPS / 音声有無を色付きで表示 |
| `docx2md` | docx を Markdown に変換。完了後に `.meta` リネームと元ファイル削除を確認 |

## 開発

```sh
uv run pytest
```

## ライセンス

MIT
