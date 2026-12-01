#!/usr/bin/env python3
"""Single-command CLI for Muse `exec` integration with unspoken-heart.

Examples:
  python3 scripts/affect.py turn -e yearning -f intimacy -w "もっと近くで声が聞きたい" -a 1
  python3 scripts/affect.py turn --tag "⟦AD:e=jealous;f=closeness;w=こっちだけ見て⟧"
  python3 scripts/affect.py status                  # read-only / autonomous wake (no turn consumed)
  python3 scripts/affect.py status --touch          # advance 1 quiet user turn & print snapshot
  python3 scripts/affect.py decay                   # explicit quiet user-turn relaxation
  python3 scripts/affect.py history --limit 10
  python3 scripts/affect.py reset
"""

from __future__ import annotations

import argparse
import json
import pathlib
import sys
from datetime import datetime, timezone

SCRIPT_DIR = pathlib.Path(__file__).resolve().parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

from engine import (  # noqa: E402
    background,
    detect_lang,
    parse,
    protocol,
    validate_event_dict,
)
from store import (  # noqa: E402
    DEFAULT_SCOPE,
    AffectStore,
    default_db_path,
    file_lock,
)


def _resolve_lang(lang_arg: str, text_hint: str | None, fallback: str) -> str:
    if lang_arg in ("ja", "zh"):
        return lang_arg
    return detect_lang(text_hint, fallback=fallback)


def _parse_now_ms(now_ms_arg: float | None) -> float:
    if now_ms_arg is not None:
        return float(now_ms_arg)
    return datetime.now(timezone.utc).timestamp() * 1000


def _build_turn_event(args: argparse.Namespace) -> dict[str, str]:
    event: dict[str, str] = {}
    if args.tag:
        parsed = parse(args.tag)
        if not parsed:
            raise ValueError(f"Invalid ⟦AD:...⟧ tag: {args.tag!r}")
        event.update(parsed)
    flag_map = {
        "e": args.mood,
        "f": args.focus,
        "w": args.want,
        "o": args.open_loop,
        "a": args.afterglow,
    }
    for key, val in flag_map.items():
        if val is not None:
            event[key] = val
    return validate_event_dict(event)


def _emit_snapshot(
    snapshot: dict,
    *,
    now_ms: float,
    lang: str,
    explicit: bool,
    as_json: bool,
) -> None:
    if as_json:
        out = {
            "snapshot": snapshot,
            "rendered": background(
                snapshot,
                now_ms=now_ms,
                lang=lang,
                explicit_desire_language=explicit,
            ),
        }
        print(json.dumps(out, ensure_ascii=False, indent=2))
    else:
        print(
            background(
                snapshot,
                now_ms=now_ms,
                lang=lang,
                explicit_desire_language=explicit,
            )
        )


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="affect.py",
        description="Japanese-first bilingual affect & desire state CLI for Muse.",
    )
    parser.add_argument("--db", default=None, help="Override SQLite DB path")
    parser.add_argument("--scope", default=DEFAULT_SCOPE, help="State scope key (default: global)")
    parser.add_argument("--now-ms", type=float, default=None, help="Optional UTC epoch ms override (for tests)")

    sub = parser.add_subparsers(dest="cmd", required=True)

    # turn: single-call tick + event settlement + snapshot render
    p_turn = sub.add_parser("turn", help="Settle time decay + mood/desire shift and print snapshot")
    p_turn.add_argument("-e", "--mood", default=None, help="Mood enum or 'resolved'")
    p_turn.add_argument("-f", "--focus", default=None, help="none|closeness|intimacy|conversation|action")
    p_turn.add_argument("-w", "--want", default=None, help="Concrete want (<=32 chars) or '-' to clear")
    p_turn.add_argument("-o", "--open-loop", default=None, help="Open loop (<=48 chars) or '-' to clear")
    p_turn.add_argument("-a", "--afterglow", default=None, help="'1' to start 2.5h afterglow, '0' to end")
    p_turn.add_argument("--tag", default=None, help="Optional compact '⟦AD:...⟧' tag string")
    p_turn.add_argument("--autonomous", action="store_true", help="Do not count as a user interaction turn")
    p_turn.add_argument("--lang", choices=["ja", "zh", "auto"], default="ja")
    p_turn.add_argument("--text", default=None, help="User text hint when using --lang auto")
    p_turn.add_argument("--no-explicit", action="store_true", help="Disable explicit desire guidance")
    p_turn.add_argument("--json", action="store_true")

    # status: read-only / autonomous wake peek (default), or --touch to consume 1 quiet turn
    p_status = sub.add_parser("status", help="Show time-decayed snapshot (read-only by default)")
    p_status.add_argument(
        "--touch",
        action="store_true",
        help="Also settle one quiet user interaction turn (default is read-only / autonomous safe)",
    )
    p_status.add_argument("--lang", choices=["ja", "zh", "auto"], default="ja")
    p_status.add_argument("--text", default=None, help="User text hint when using --lang auto")
    p_status.add_argument("--no-explicit", action="store_true")
    p_status.add_argument("--json", action="store_true")

    # decay: settle 1 quiet user turn
    p_decay = sub.add_parser("decay", help="Settle one quiet user turn without new shift")
    p_decay.add_argument("--lang", choices=["ja", "zh", "auto"], default="ja")
    p_decay.add_argument("--text", default=None)
    p_decay.add_argument("--no-explicit", action="store_true")
    p_decay.add_argument("--json", action="store_true")

    # history
    p_hist = sub.add_parser("history", help="Show recent recorded shifts")
    p_hist.add_argument("--limit", type=int, default=10)
    p_hist.add_argument("--json", action="store_true")

    # reset
    p_reset = sub.add_parser("reset", help="Reset state back to calm baseline")
    p_reset.add_argument("--lang", choices=["ja", "zh"], default="ja")
    p_reset.add_argument("--json", action="store_true")

    # protocol
    p_proto = sub.add_parser("protocol", help="Print stable protocol instructions")
    p_proto.add_argument("--lang", choices=["ja", "zh"], default="ja")
    p_proto.add_argument("--no-explicit", action="store_true")

    return parser


def main(argv: list[str] | None = None) -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    if hasattr(sys.stderr, "reconfigure"):
        sys.stderr.reconfigure(encoding="utf-8")

    parser = build_parser()
    args = parser.parse_args(argv)

    if args.cmd == "protocol":
        print(protocol(lang=args.lang, explicit_desire_language=not args.no_explicit))
        return 0

    db_path = pathlib.Path(args.db).expanduser() if args.db else default_db_path()
    lock_path = db_path.with_suffix(".lock")
    now_ms = _parse_now_ms(args.now_ms)

    try:
        with file_lock(lock_path), AffectStore(db_path) as store:
            if args.cmd == "turn":
                event = _build_turn_event(args)
                existing = store.get(args.scope)
                prev_lang = existing["affect"].get("lastLang", "ja") if existing else "ja"
                lang = _resolve_lang(args.lang, args.text, prev_lang)
                snap = store.apply(
                    event,
                    scope_id=args.scope,
                    interaction=not args.autonomous,
                    now_ms=now_ms,
                    lang=lang,
                )
                _emit_snapshot(
                    snap,
                    now_ms=now_ms,
                    lang=lang,
                    explicit=not args.no_explicit,
                    as_json=args.json,
                )
                return 0

            if args.cmd == "status":
                existing = store.get(args.scope)
                prev_lang = existing["affect"].get("lastLang", "ja") if existing else "ja"
                lang = _resolve_lang(args.lang, args.text, prev_lang)
                if args.touch:
                    snap = store.apply(
                        {},
                        scope_id=args.scope,
                        interaction=True,
                        now_ms=now_ms,
                        lang=lang,
                    )
                else:
                    snap = store.peek(args.scope, now_ms=now_ms, lang=lang)
                _emit_snapshot(
                    snap,
                    now_ms=now_ms,
                    lang=lang,
                    explicit=not args.no_explicit,
                    as_json=args.json,
                )
                return 0

            if args.cmd == "decay":
                existing = store.get(args.scope)
                prev_lang = existing["affect"].get("lastLang", "ja") if existing else "ja"
                lang = _resolve_lang(args.lang, args.text, prev_lang)
                snap = store.apply(
                    {},
                    scope_id=args.scope,
                    interaction=True,
                    now_ms=now_ms,
                    lang=lang,
                )
                _emit_snapshot(
                    snap,
                    now_ms=now_ms,
                    lang=lang,
                    explicit=not args.no_explicit,
                    as_json=args.json,
                )
                return 0

            if args.cmd == "history":
                items = store.recent_events(limit=args.limit, scope_id=args.scope)
                if args.json:
                    print(json.dumps(items, ensure_ascii=False, indent=2))
                elif not items:
                    print("履歴はまだありません。")
                else:
                    for item in items:
                        print(
                            f"[{item['created_at']}] {item['mood_tag_ja']}({item['mood']}) "
                            f"強度:{item['intensity']} 欲望:{item['desire']} 自制:{item['restraint']} "
                            f"event={json.dumps(item['event'], ensure_ascii=False)}"
                        )
                return 0

            if args.cmd == "reset":
                snap = store.reset(scope_id=args.scope, lang=args.lang)
                if args.json:
                    print(json.dumps(snap["affect"], ensure_ascii=False, indent=2))
                else:
                    print("心境を平静ベースライン（calm / 40）へリセットしました。")
                return 0
    except ValueError as err:
        print(f"ERROR: {err}", file=sys.stderr)
        return 2
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
