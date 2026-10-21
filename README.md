# ap-study-mcp

年度・期・問番号を指定して、IPA公式の応用情報技術者試験の問題を参照するMCPサーバーです。ローカルSTDIOとリモートHTTPに対応します。
問題の原本画像と公式正答を返し、解説は接続先のCodex等が行います。OpenAI APIキーや過去問道場のアカウントは不要です。

## 現在の対応範囲

**IPAの公開一覧に掲載されている2009〜2025年度の午前・全33回、2,640問に対応しています。**

| 年度 | 対応する期 |
| --- | --- |
| 2009〜2010 | 春期・秋期 |
| 2011 | 特別試験・秋期 |
| 2012〜2019 | 春期・秋期 |
| 2020 | 10月試験（秋期として指定可能） |
| 2021〜2025 | 春期・秋期 |

午後、2008年以前の旧試験、未公開の問題は対象外です。2020年春期や2011年春期は別の試験回へ置き換えません。
未対応の指定はエラーとして返し、別年度の問題に置き換えません。

問題冊子は画像PDFのため、文字起こしせず検証済みの対応表から原本ページをPNGに変換します。
問題がページをまたぐ場合の欠落を防ぐため、次の問が始まるページまで含めます。
問80は冊子末尾まで含めるため、他の問題・余白・注意事項が返る場合があります。対象の問番号を確認して参照します。
画像を扱えるMCPクライアントが必要です。
公式PDFのSHA-256を検証するため、原本が変更されたときは停止し、対応表の再検証を要求します。

## VercelのリモートMCP

接続URL: `https://ap-study-mcp.vercel.app/mcp`

Streamable HTTP対応のクライアントに、このURLを認証「なし」で登録します。
公開済みのIPA資料だけを返す、認証なし・読み取り専用のエンドポイントです。
スマートフォンからも対応クライアント経由で使えます。Macの起動は不要です。
ただし、ChatGPT等の独自コネクタ対応状況はプラン・クライアントによるため、スマホアプリでの利用は別途確認が必要です。

Vercelでは`app.py`をASGIとして起動します。MCPはステートレス・JSON応答とし、
PDFキャッシュは一時領域`/tmp/ap-study-mcp`を使用します。キャッシュの永続性は保証されません。
チャット履歴や現在の問番号は保持しません。Vercel側ではアクセスログ・実行ログが記録され得ます。
APIキーやAIモデルは不要で、解説は接続先クライアントが担当します。
Vercelの実行・転送量には契約プランの上限と料金が適用されます。

```sh
vercel deploy --prod --scope yashunxs-projects
```

独自ドメインを追加する場合は`app.py`の許可ホストにも追加してください。
VercelのDeployment Protectionでログインが要求されるURLは外部MCPクライアントから使えません。
公開運用ではVercel Firewall等で必要に応じてレート制限を設定してください。

## ローカル導入

Python 3.10以上を使用します。初回のPDF取得にはインターネット接続が必要です。

```sh
git clone https://github.com/YashunX/ap-study-mcp.git
cd ap-study-mcp
python3 -m venv .venv
.venv/bin/python -m pip install -e '.[dev]'
```

Codexでは、このリポジトリをプロジェクトとして開き、プロジェクト内だけでMCPを有効にします。
リポジトリ直下に `.codex/config.toml` を作成し、次の絶対パスを自分のクローン先に置き換えて設定します。
既存の設定がある場合は上書きせず、該当セクションを追加してください。

```toml
[mcp_servers.ap-study-mcp]
command = "/absolute/path/to/ap-study-mcp/.venv/bin/ap-study-mcp"
enabled = true

[mcp_servers.ap-study-mcp.env]
AP_STUDY_CACHE_DIR = "/absolute/path/to/ap-study-mcp/.cache"
```

プロジェクト設定はCodexの信頼済みプロジェクトでのみ読み込まれます。
このリポジトリをCodexで開き、内容を確認して信頼済みにしてください。
設定後はCodexを再起動するかMCP設定を再読み込みし、このプロジェクト内で学習用チャットを開始します。

リポジトリ内で `codex mcp get ap-study-mcp` が成功し、プロジェクト外で同じコマンドが
「No MCP server named」となることを確認します。以前の手順でグローバル登録した場合は、先に
`codex mcp remove ap-study-mcp` でグローバル登録を削除してください。
プロジェクト限定運用では `codex mcp add` を使いません（グローバル登録になります）。

`.codex/config.toml` はMac固有の絶対パスを含むためGit管理外です。
解除する場合はこのファイルの `mcp_servers.ap-study-mcp` とその `env` セクションを削除してください。
ローカルSTDIO方式なので、サーバーの常駐起動やクラウドへの公開は不要です。
クローン先や仮想環境を移動・削除した場合は、インストールとパス設定をやり直してください。

他のMCPクライアントでは、サーバーコマンドに `.venv/bin/ap-study-mcp` の絶対パスを指定します。

## 使い方

> ap-study-mcpで令和6年秋期の午前問23を取得して、答えを出さずにヒントをください。

> 選択肢イが違う理由を教えて。

> 公式正答と照合して。

> 次の問題へ。

直前の問題は各チャットの文脈で保持します。サーバーに共有の「現在の問題」は保存しません。
新しいチャットや文脈が不明な場合は年度・期・問番号を指定し直してください。
ヒントのみの指定はサーバー指示として伝えますが、モデルの回答内容をプログラムで強制するものではありません。

| ツール | 用途 |
| --- | --- |
| `list_exams()` | 対応する試験回の一覧 |
| `get_question(year, season, question, section="午前")` | 出典と問題ページ画像。正答は返さない |
| `get_answer(year, season, question, section="午前")` | 公式解答PDFから対象問の正答を返す |

年度は `2024` / `令和6年` / `R6`、期は `秋期` / `autumn`、`春期` / `spring`、`特別` / `special` を指定できます。
平成23年の特別試験は「平成23年・特別」、令和2年の10月試験は「令和2年・秋期」または「令和2年・10月」で取得できます。
説明文はAIによるもので、IPA公式の解説ではありません。過去問道場独自の解説・学習履歴は扱いません。

## データ保存

標準は `$XDG_CACHE_HOME/ap-study-mcp`、未設定時は `~/.cache/ap-study-mcp` にPDFを保存します。
`AP_STUDY_CACHE_DIR` で変更できます。取得済みの検証済みPDFはオフラインでも使えます。
画像は要求ごとにメモリ上で生成します。学習履歴・認証情報は保存しません。
PDFや画像はGitに追加しないでください。カタログにはURL、ハッシュ、問番号とページの対応、検証記録を収録します。
解答PDFが画像のみの令和4年春期だけは、目視照合した全80問の正答を書き起こして収録し、取得した原本のハッシュ確認後に使用します。
それ以外の32回は正答を公式PDFから直接抽出します。

## 開発・検証

```sh
# ネットワーク不要の単体・STDIO接続テスト
.venv/bin/pytest

# 全33回の公式PDF・2,640問の正答、各回の問1/23/80の描画、5回分のMCP接続を検証
.venv/bin/pytest -o addopts='' -q
```

GitHub ActionsはPython 3.10/3.12でネットワーク不要のテストを実行します。
IPAへのアクセス失敗・サイズ超過・PDF更新・正答抽出不全はエラーとして返します。
壊れたキャッシュは自動で上書きしないため、該当キャッシュPDFを削除して再取得してください。

### 対応試験回を追加するには

カタログ作成時だけmacOSのVisionとSwiftを使います。通常のMCP利用には不要です。
以下はリポジトリ直下で実行します。PDF・OCR結果はGit管理外の `work/` に保存します。

```sh
# IPA年度一覧から午前の問題と解答だけを収集
.venv/bin/python scripts/collect_sources.py work/catalog

# 全ページを回転情報に従って描画し、左端の問番号をOCR
swiftc -O scripts/scan_question_labels.swift -o work/scan-question-labels
work/scan-question-labels work/catalog/ocr work/catalog/*_qs.pdf

# 連番・ページ数・PDFハッシュ・正答を検証して、空のステージング先に生成
.venv/bin/python scripts/build_catalog.py work/catalog --output work/staged-catalog
```

OCR結果は原本のSHA-256と結び付けて保存します。全80問の連番が一致しない場合は生成を拒否します。
本文の数字を問番号に連結する等の誤認識は原本画像で確認し、`scripts/catalog_reviews.json` に
ページ単位の補正と原本ハッシュを記録します。数字を推測で切り捨てる補正は行いません。
既存のOCRファイルは再利用するため、原本更新後は対応するOCRファイルを削除して再生成してください。

ステージング先のカタログを確認してから `src/ap_study_mcp/catalog/` に反映します。
全33回は連番と正答の全件検査、OCR例外42ページの目視照合、各回の代表ページの描画検査を行っています。
全問題本文を人手で校正したという意味ではありません。文字起こしした本文を回答根拠には使わず、原本画像を返します。

午後は解答形式が異なるため、カタログの追加だけでは対応できません。別の解答処理の実装が必要です。
PDFiumの描画はロックで直列化します。ダウンロードは一時ファイルとatomic renameで保存します。

## 出典

- 各年度の出典URLはカタログとツールの返却データに記録しています。
- [IPA 過去問題と利用上の案内](https://www.ipa.go.jp/shiken/mondai-kaiotu/)
- [Codex MCP接続](https://developers.openai.com/codex/mcp)

本プロジェクトはIPAや過去問道場の公式サービスではありません。
