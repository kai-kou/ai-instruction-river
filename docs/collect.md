# 記録の集め方

2026年12月24日に、各社の文書と公開されている実装で確かめた内容です。形式は予告なく変わることがあります。

## 手元の記録（自動で読む）

| 道具 | 場所 | 残る期間 |
|---|---|---|
| Claude Codeの会話記録 | `~/.claude/projects/<プロジェクト>/<会話>.jsonl` | 初期設定は30日（`cleanupPeriodDays`）。Claude DesktopとCoworkで始めた会話は別の決まり |
| Claude Codeの入力履歴 | `~/.claude/history.jsonl` | 自分で消すまで（HIPAA向けの設定では期限あり）。主にターミナルで打った文 |
| Codexの会話記録 | `~/.codex/sessions/年/月/日/rollout-*.jsonl` | 公式の文書に期限の記載は見つからなかった |
| Codexの入力履歴 | `~/.codex/history.jsonl` | `history.max_bytes` を決めた場合は、古い順に消える |

Claude CodeのVS Code拡張から送った文は、入力履歴に入らないという報告が複数あります（Claude CodeのIssue 24579、52134、60610）。今の版で起きるかは未確認です。入らない場合、拡張から送った文は、会話記録が消えると数えられません。

Windowsでは `~` を `%USERPROFILE%` に読み替えます。置き場所を変えている場合は、環境変数 `CLAUDE_CONFIG_DIR` と `CODEX_HOME` に従います。WSLで使っている人は、WSLの中で実行してください。

残っているかだけを先に見るには、MacとLinuxでは次を実行します（1行目はプロジェクトの数、2行目は打った文の数）。Windowsでは、`py review.py` を動かすと最初に道具ごとの件数が出ます。

```bash
ls ~/.claude/projects | wc -l
wc -l ~/.claude/history.jsonl ~/.codex/history.jsonl
```

## 書き出し（自分で申し込む）

**ChatGPT**

1. 設定を開き、「データコントロール」から書き出しを申し込む。
2. メールかSMSの知らせを待つ。最大7日かかる。
3. 知らせから24時間以内にzipを保存する。

Free、Go、Plus、Proで使えます。BusinessとEnterpriseでは、個人の設定からは書き出せません。

**Claude**

1. Web版かデスクトップ版で、設定の「プライバシー」から「データをエクスポート」を選ぶ。スマートフォンのアプリからはできない。
2. メールの案内から、24時間以内にzipを保存する。

TeamとEnterpriseでは、管理者が許可している場合だけ使えます。

## 数えるもの、数えないもの

| 数える | 数えない |
|---|---|
| 人が打った文 | 道具の結果、自動の通知、差し込まれた設定や環境の情報 |
| 自分で始めた会話 | 下請けのエージェントへの指示、`claude -p` や `codex exec` の自動実行 |
| ChatGPTで今見えている枝 | 書き直す前の文 |

入力履歴からは、`/clear` のようなコマンドと、`!` で始まるシェルの行も除きます。会話記録と入力履歴の両方にある文は、1回だけ数えます。AIの作業中に送った文は入力履歴から足しますが、長い貼り付けを含むものは数えられません。入力履歴だけの期間は、自動実行と手入力を見分ける印がないことがあります。

## 形式の要点

| 元 | 人の文 | 時刻 |
|---|---|---|
| Claude Codeの会話記録 | `type` が `user` の行の `message.content`（文字列か、`type` が `text` の塊） | `timestamp`（ISO 8601） |
| Claude Codeの入力履歴 | `display` | `timestamp`（ミリ秒） |
| Codexの会話記録 | `type` が `event_msg`、`payload.type` が `user_message` の行の `payload.message` | `timestamp`（ISO 8601） |
| Codexの入力履歴 | `text` | `ts`（秒） |
| ChatGPTの書き出し | `conversations.json` か `conversations-000.json` 以降。`mapping` を `current_node` から根へたどる | `create_time`（秒） |
| Claudeの書き出し | `conversations.json` の `chat_messages` のうち `sender` が `human` | `created_at`（ISO 8601） |

## ほかの道具の記録を足す

1行に1件のJSONLを作り、`--jsonl` で渡します。必要なのは `at` と `text` だけです。時刻に時差がなければ、このパソコンの時刻として読みます。

```json
{"at": "2026-05-01T09:00:00+09:00", "text": "在庫の表を並べ替えてください", "session": "a1", "source": "Gemini"}
```

## 出典

- [Claude Codeの保存データと期限](https://code.claude.com/docs/en/claude-directory)
- [Codexの設定](https://learn.chatgpt.com/docs/config-file/config-advanced)
- [ChatGPTのデータの書き出し](https://help.openai.com/en/articles/7260999-how-can-i-export-my-data-from-chatgpt)
- [Claudeのデータの書き出し](https://support.claude.com/en/articles/9450526-export-your-claude-data)
