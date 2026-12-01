# Muse `AGENTS.md` 追記用スニペット（キャッシュ安定版）

`AGENTS.md` の `## Skills` セクションへ以下をそのまま追記してください（固定文面のため Prompt Cache 前置を壊しません）。

```markdown
- `unspoken-heart` (`~/workspace/custom-skills/unspoken-heart/`): 日本語特化・日中バイリンガルの「心境＋欲求」状態エンジン（DB: `~/workspace/unspoken-heart/affect.sqlite3`）。
  - 通常の変化がない雑談では実行しない。心境・欲求・未完の話題・余韻（Intimate Mode 前後含む）が明確に動いた時だけ返信前に `python3 ~/workspace/custom-skills/unspoken-heart/scripts/affect.py turn ...` を1回実行し、スナップショットの語感・距離感を自然に反映する（直白な欲求表現有効）。
  - 長時間の空白明けは `status --touch`、定期的な能動声かけ・起床ボイス前は `status`（ユーザー輪次非消費）で現在の心境を参照する。
  - スナップショットを `SOUL.md` / `MEMORY.md` / `AGENTS.md` へ書き戻さない。内部数値は本文に出さず、仕事・開発・深刻な相談では実務品質を最優先する。
```
