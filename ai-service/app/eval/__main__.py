"""CLI оценки: python -m app.eval parse --mode llm|hybrid|fallback | python -m app.eval match"""

from __future__ import annotations

import argparse
import asyncio
import logging
import sys
from pathlib import Path

from app.config import SERVICE_DIR, get_settings
from app.eval.match_eval import print_match_report, run_match_eval
from app.eval.parse_eval import print_parse_report, run_parse_eval

CASES_DIR = SERVICE_DIR / "tests" / "eval"
OUT_DIR = SERVICE_DIR / "eval-results"


def main(argv: list[str] | None = None) -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    logging.basicConfig(level=logging.WARNING)
    parser = argparse.ArgumentParser(prog="python -m app.eval", description="Оценка интеллектуального компонента")
    sub = parser.add_subparsers(dest="command", required=True)
    p = sub.add_parser("parse", help="точность разбора текста в профиль")
    p.add_argument(
        "--mode",
        choices=["llm", "hybrid", "fallback"],
        required=True,
        help="llm — только модель; hybrid — модель + дополнение правилами (как в сервисе); fallback — только правила",
    )
    p.add_argument("--cases", type=Path, default=CASES_DIR / "parse_profile_cases.json")
    p.add_argument("--out", type=Path, default=OUT_DIR)
    m = sub.add_parser("match", help="качество семантического сопоставления")
    m.add_argument("--cases", type=Path, default=CASES_DIR / "match_cases.json")
    m.add_argument("--out", type=Path, default=OUT_DIR)
    args = parser.parse_args(argv)

    settings = get_settings()
    if args.command == "parse":
        print_parse_report(asyncio.run(run_parse_eval(settings, args.mode, args.cases, args.out)))
    else:
        print_match_report(asyncio.run(run_match_eval(settings, args.cases, args.out)))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
