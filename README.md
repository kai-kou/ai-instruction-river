# ai-instruction-river

[![1年分の指示が輪になった図（架空のデータ）](docs/media/fig-year.jpg)](https://kai-kou.github.io/ai-instruction-river/)

**今年、AIに何を何回頼んだか。** 手元に残った記録から、1年分の指示を数えて川の図にする道具です。

- Claude Code、Codex、ChatGPT、Claudeの記録を、1つの年表にまとめます。
- Python 3.10以上だけで動きます。追加のライブラリも、外部との通信もありません。
- 共有用の画像に入るのは数字だけです。指示の文は入りません。

同梱のデータはすべて架空です。3Dで流れる見本は [紹介ページ](https://kai-kou.github.io/ai-instruction-river/) にあります（仕組みは `docs/scene.js`）。

## 1分で試す

```bash
git clone --depth 1 https://github.com/kai-kou/ai-instruction-river.git
cd ai-instruction-river
python3 review.py --demo --open
```

結果は `out-demo/river.html` に出ます。Windowsでは `python3` を `py` に読み替えてください。

## 自分の1年を見る

**1. パソコンに残っている記録だけで見る**（Claude CodeかCodexを使っている人）

```bash
python3 review.py --open
```

**2. ChatGPTとClaudeの会話も足す**

設定画面からデータを書き出し、届いたzipをそのまま渡します。

```bash
python3 review.py --export ~/Downloads/chatgpt.zip --export ~/Downloads/claude.zip --open
```

書き出しは早めに申し込んでください。ChatGPTは届くまで最大7日かかり、どちらもダウンロードの期限は24時間です。手順は [docs/collect.md](docs/collect.md) にあります。

**3. AIエージェントに任せる**

このフォルダでClaude CodeやCodexを開き、次のように頼みます。手順と注意は [AGENTS.md](AGENTS.md) に書いてあります。

> AGENTS.mdを読んで、私の今年のAIの使い方を振り返ってください。

## Claude Codeの記録は、30日で消えます

Claude Codeは、会話の記録を初期設定では30日で消します。一方、自分が打った文の履歴（`~/.claude/history.jsonl`）は残ります。この道具は、消えた期間をその履歴から補います。戻せるのは、主にターミナルで打った文です（[限界](#限界)）。

来年のために残すなら、`~/.claude/settings.json` の `cleanupPeriodDays` を延ばしてください。記録は暗号化されずに残るので、共用のパソコンでは注意が必要です。

日付と時刻は、パソコンの時差の設定で数えます。設定が違うと頼んだ日数などが変わるので、そろえるときは `--utc-offset 9`（日本時間）を付けてください。見本はいつも日本時間です。

## できるもの

| ファイル | 中身 | 共有 |
|---|---|---|
| `out/river.html` | 川の図、連続日数、時間帯、前半と後半の比較、共有用の画像 | 数字だけ。中を見てから |
| `out/candidates.md` | 3回以上くり返した文と、直し・念押し・確認の指示 | しない |
| `out/instructions.jsonl` | 伏せ字つきの指示の一覧と、その直前のAIの返事（最後の500字） | しない |
| `out/summary.json` | 集計の数字 | 数字だけ。中を見てから |

`out/` はGitの対象から外してあります。

## 使い方の細かい指定

```bash
python3 review.py --year 2025                        # 別の年を見る（省くと今年。1月と2月は前の年）
python3 review.py --mark 2026-10-01=担当が替わった日   # 図に印を付ける
python3 review.py --jsonl notes.jsonl                # ほかの道具の記録を足す
python3 review.py --utc-offset 9                     # 時差を決める
```

図の色は、指示の言い回しを次の5つの型に分けたものです。

| 型 | 当たる文の例 |
|---|---|
| 先へ進める合図 | 続けて、はい、進めてください |
| 同じ文の使い回し | 12字以上の同じ文を、24時間以内に2つ以上の会話へ送ったもの |
| 直しのお願い | 日付が違います。直してください |
| 念押し | 今後は必ず税込みで書いて |
| 確認のお願い | テストしてから渡して |

型は `src/patterns.json` にある一般的な例です。自分がよく使う言い回しに書き換えると、結果が近づきます。

## 読み方

- **件数は成績ではありません。** 少ない指示で済むのは、任せ方がうまくなった結果かもしれません。
- **くり返しは、仕組みに移せるかもしれない所です。** 同じ念押しが続くなら、ルール、手順書、自動の検査に移せます。
- **前半と後半の差は、原因を示しません。** 仕事の中身も、道具も、モデルも変わっています。

## 限界

- 入力履歴から戻せるのは、主にターミナルで打った文です。VS Code拡張から送った文は入力履歴に入らない、という報告が複数あります（Claude CodeのIssue 24579、52134、60610）。今の版で起きるかは確かめていません。拡張から送った文も、会話の記録が残っている間は数えます。
- 数えられるのは残っている記録だけです。クラウドで動かしたClaude Codeの会話は手元に残りません。
- 型は言い回しで拾うので、言い換えは漏れ、別の意味の文が混じることがあります。
- 伏せ字は機械的な置き換えです。よくある鍵、メール、電話、長い番号だけが対象で、漏れることがあります。人の名前や会社名は消えません。
- 記録の形式は、各社の更新で変わることがあります。2026年12月の形式で作りました。

## 図と動画

`docs/media/` に、紹介用の図4枚と、30秒の動画（[横](docs/media/river-wide-720.mp4)、[縦](docs/media/river-vertical-720.mp4)）があります。どれも架空のデータから、`docs/scene.js` の場面を描いて作りました。動画の音は、この動画のためにプログラムで合成したものです。利用条件は、コードと同じMITライセンスです。

## テスト

```bash
python3 -m unittest discover tests
```

追加のライブラリは要りません。最後に `OK` と出れば合格です。自動の実行は置いていないので、変更したら手元で動かしてください。Python 3.11から3.13までのLinuxで確かめています。

## In English

Counts the prompts you gave Claude Code, Codex, ChatGPT and Claude over a year and draws them as a river. Runs locally with Python 3.10+, no dependencies and no network access. The screen text is in Japanese. The phrase patterns cover Japanese and a few common English phrases.

```bash
python3 review.py --demo --open   # fictional data
python3 review.py --open          # your own records
```

Claude Code deletes transcripts after 30 days by default. Older prompts are recovered from `~/.claude/history.jsonl`, which mainly covers prompts typed in the terminal. Several reports say that prompts sent from the VS Code extension are not written there. This has not been tested on the current version.

## ライセンス

MIT
