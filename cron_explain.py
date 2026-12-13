#!/usr/bin/env python3
"""cron-explain —— 把 cron 表达式翻译成人话，并算出接下来 N 次执行时间。

  python cron_explain.py "*/15 9-18 * * 1-5"
  python cron_explain.py "0 3 * * *" --count 5 --from "2026-12-13 00:00"

零依赖，只用标准库。
"""
from __future__ import annotations

import argparse
import sys
from datetime import datetime, timedelta

ALIASES = {
    "@yearly": "0 0 1 1 *",
    "@annually": "0 0 1 1 *",
    "@monthly": "0 0 1 * *",
    "@weekly": "0 0 * * 0",
    "@daily": "0 0 * * *",
    "@midnight": "0 0 * * *",
    "@hourly": "0 * * * *",
}
WEEKDAYS = ["日", "一", "二", "三", "四", "五", "六"]


def fix_stdout() -> None:
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8")
        except (AttributeError, ValueError):
            pass


def parse_field(spec: str, low: int, high: int, name: str) -> set[int]:
    values: set[int] = set()
    for part in spec.split(","):
        part = part.strip()
        if not part:
            continue
        step = 1
        if "/" in part:
            part, step_text = part.split("/", 1)
            try:
                step = int(step_text)
            except ValueError:
                raise SystemExit(f"{name}字段步长不合法：{spec}")
            if step <= 0:
                raise SystemExit(f"{name}字段步长必须大于 0：{spec}")
        if part in ("*", "?"):
            start, end = low, high
        elif "-" in part.lstrip("-"):
            pieces = part.split("-")
            if len(pieces) != 2:
                raise SystemExit(f"{name}字段区间不合法：{spec}")
            try:
                start, end = int(pieces[0]), int(pieces[1])
            except ValueError:
                raise SystemExit(f"{name}字段区间必须是数字：{spec}")
        else:
            try:
                single = int(part)
            except ValueError:
                raise SystemExit(f"{name}字段含有非数字：{spec}")
            start, end = single, (high if step > 1 else single)
        if start < low or end > high or start > end:
            raise SystemExit(f"{name}字段超出范围 {low}-{high}：{spec}")
        values.update(range(start, end + 1, step))
    if not values:
        raise SystemExit(f"{name}字段没有任何取值：{spec}")
    return values


def day_matches(day: datetime, doms: set[int], months: set[int], dows: set[int],
                dom_star: bool, dow_star: bool) -> bool:
    if day.month not in months:
        return False
    dom_ok = day.day in doms
    dow_ok = (day.weekday() + 1) % 7 in dows  # cron：0 = 周日
    if dom_star and dow_star:
        return True
    if dom_star:
        return dow_ok
    if dow_star:
        return dom_ok
    return dom_ok or dow_ok


def upcoming(mins: set[int], hours: set[int], doms: set[int], months: set[int], dows: set[int],
             dom_star: bool, dow_star: bool, start: datetime, count: int) -> list[datetime]:
    results: list[datetime] = []
    first_day = start.replace(hour=0, minute=0, second=0, microsecond=0)
    for offset in range(0, 366 * 4):
        day = first_day + timedelta(days=offset)
        if not day_matches(day, doms, months, dows, dom_star, dow_star):
            continue
        for hour in sorted(hours):
            for minute in sorted(mins):
                moment = day.replace(hour=hour, minute=minute)
                if moment <= start:
                    continue
                results.append(moment)
                if len(results) >= count:
                    return results
    return results


def describe(spec: str) -> str:
    minute_spec, hour_spec, dom_spec, month_spec, dow_spec = spec.split()
    pieces: list[str] = []

    if month_spec != "*":
        months = sorted(parse_field(month_spec, 1, 12, "月"))
        pieces.append("、".join(f"{m} 月" for m in months))
    if dom_spec != "*":
        days = sorted(parse_field(dom_spec, 1, 31, "日"))
        pieces.append("每月 " + "、".join(str(d) for d in days) + " 日")
    if dow_spec != "*":
        dows = sorted(parse_field(dow_spec, 0, 7, "周") if "7" in dow_spec else parse_field(dow_spec, 0, 6, "周"))
        pieces.append("每周" + "、".join(WEEKDAYS[d % 7] for d in dows))

    if hour_spec.startswith("*/"):
        pieces.append(f"每 {hour_spec.split('/')[1]} 小时，")
    elif hour_spec != "*":
        hours = sorted(parse_field(hour_spec, 0, 23, "时"))
        pieces.append("在 " + "、".join(f"{h} 点" for h in hours) + "，")

    if minute_spec == "*":
        pieces.append("每分钟")
    elif minute_spec.startswith("*/"):
        pieces.append(f"每 {minute_spec.split('/')[1]} 分钟")
    else:
        minutes = sorted(parse_field(minute_spec, 0, 59, "分"))
        pieces.append("第 " + "、".join(str(m) for m in minutes) + " 分")

    if not pieces:
        return "每分钟执行一次"
    return "".join(pieces) + "执行一次"


def main() -> int:
    fix_stdout()
    parser = argparse.ArgumentParser(description="cron 表达式翻译 + 下次执行时间")
    parser.add_argument("expression", help='cron 表达式，例如 "*/15 9-18 * * 1-5"，也支持 @daily 等别名')
    parser.add_argument("--count", type=int, default=5, help="预测接下来几次，默认 5")
    parser.add_argument("--from", dest="start", metavar="TIME",
                        help='起算时间，格式 "2026-12-13 10:00"，默认当前时间')
    args = parser.parse_args()

    expression = ALIASES.get(args.expression.strip().lower(), args.expression.strip())
    fields = expression.split()
    if len(fields) != 5:
        print("cron 表达式必须是 5 段：分 时 日 月 周", file=sys.stderr)
        return 2

    minute_spec, hour_spec, dom_spec, month_spec, dow_spec = fields
    mins = parse_field(minute_spec, 0, 59, "分")
    hours = parse_field(hour_spec, 0, 23, "时")
    doms = parse_field(dom_spec.replace("?", "*"), 1, 31, "日")
    months = parse_field(month_spec, 1, 12, "月")
    dow_max = 7 if "7" in dow_spec else 6
    dows = {value % 7 for value in parse_field(dow_spec.replace("?", "*"), 0, dow_max, "周")}
    dom_star = dom_spec in ("*", "?")
    dow_star = dow_spec in ("*", "?")

    start = datetime.now()
    if args.start:
        try:
            start = datetime.strptime(args.start, "%Y-%m-%d %H:%M")
        except ValueError:
            print('--from 格式应为 "YYYY-MM-DD HH:MM"', file=sys.stderr)
            return 2

    print(f"表达式：{expression}")
    print(f"含义：{describe(' '.join(fields))}")
    print(f"接下来 {args.count} 次（从 {start:%Y-%m-%d %H:%M} 起）：")
    runs = upcoming(mins, hours, doms, months, dows, dom_star, dow_star, start, args.count)
    if not runs:
        print("  四年内没有匹配的时间，请检查表达式。")
        return 0
    for moment in runs:
        print(f"  {moment:%Y-%m-%d %H:%M}  周{WEEKDAYS[(moment.weekday() + 1) % 7]}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
