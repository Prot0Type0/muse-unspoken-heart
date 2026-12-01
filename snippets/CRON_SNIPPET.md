# 定期声かけ・起床ボイス（Cron / Autonomous Wake）連携スニペット

`nene-casual-checkin` や `nene-morning-voice` のような能動タスクのプロンプト／実行手順に以下を1行足すと、ユーザー輪次を消費せずに「実経過時間で自然退潮した心境・余韻・未完の話題」を参照できます。

```bash
python3 ~/workspace/custom-skills/unspoken-heart/scripts/affect.py status
```

## プロンプト追記例（日本語）

```text
メッセージや音声を作る前に、まず `python3 ~/workspace/custom-skills/unspoken-heart/scripts/affect.py status` を1回実行して現在の心境・余韻・未完の話題を確認する（ユーザー輪次は消費されない）。数値やコマンドには触れず、トーンと距離感だけを自然に取り入れて声をかける。
```
