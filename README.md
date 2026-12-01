# muse-unspoken-heart

Muse（Hook 非依存・VM `exec` 型エージェント環境）向けに最適化した、日本語特化・日中バイリンガルの軽量「心境＋欲求」双状態エンジン・カスタムスキルです。  
[`suki052/unspoken-heart`](https://github.com/suki052/unspoken-heart)（`affect-desire-engine`, MIT License）をベースにしています。

## 特長

- **Hook 不要・Prompt Cache 完全保護**：`SOUL.md` / `MEMORY.md` / `AGENTS.md` を書き換えず、感情や欲求が動いた時・空白明け・能動声かけ前だけ単一 CLI（`scripts/affect.py`）を呼ぶオンデマンド設計。
- **日本語特化＋中国語シームレス対応**：既定言語を日本語（`ja`）とし、20種感情ラベル・中/高強度トーン指針・親密表現ガイドを自然な日本語で整備。`--lang zh` / `--lang auto` で中国語にも即対応。
- **成人・直白欲求表現（Explicit Desire）を標準保持**：`f=intimacy` や Intimate Mode・2.5時間余韻（`a=1`）で欲求を淡白に薄めず自然な表現を許容。仕事・開発・深刻な相談との境界も明確に分離。
- **自律覚醒対応（`status`）**：定期声かけ・起床ボイス前の参照ではユーザー輪次を消費せず、実経過時間の自然退潮（`tick()`）のみを反映。
- **ゼロ外部依存・安全永続化**：Python 3.10+ 標準ライブラリのみ。SQLite DB は Git 管理外の `~/workspace/unspoken-heart/affect.sqlite3` にファイルロック付きで保存するため、`git pull` と競合しません。

## Muse VM への導入手順

```bash
git clone https://github.com/Prot0Type0/muse-unspoken-heart.git ~/workspace/custom-skills/unspoken-heart
chmod +x ~/workspace/custom-skills/unspoken-heart/scripts/affect.py
python3 ~/workspace/custom-skills/unspoken-heart/scripts/affect.py status
```

続けて以下を必要に応じて反映します：

1. `snippets/AGENTS_SNIPPET.md` の4行を Muse の `AGENTS.md`（`## Skills` 配下）へ追記。
2. 定期声かけ・起床ボイス連携をする場合は `snippets/CRON_SNIPPET.md` を参照。

## CLI クイックリファレンス

```bash
# 心境・欲求の変化を記録して最新スナップショットを表示
python3 scripts/affect.py turn -e yearning -f intimacy -w "もっと近くで触れたい" -a 1

# コンパクトなタグ形式での記録
python3 scripts/affect.py turn --tag "⟦AD:e=jealous;f=closeness;w=こっちだけ見て⟧"

# 現在の心境を時間減衰付きで確認（読取専用・定期声かけ向け）
python3 scripts/affect.py status

# 空白明けなど、新規変化なしで1ターン分の自然退潮を進める
python3 scripts/affect.py status --touch

# 和解・未完事項クリア / 履歴 / リセット
python3 scripts/affect.py turn -e resolved -o -
python3 scripts/affect.py history --limit 10
python3 scripts/affect.py reset
```

## テスト実行

```bash
python3 -m unittest discover -s tests -p "test_*.py" -v
```

## ライセンス

MIT License（上流 `suki052/unspoken-heart` のライセンス表記を継承）。
