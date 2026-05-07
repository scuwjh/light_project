#!/usr/bin/env python3
"""
解析 user_profile_*.log，将每个请求-响应对分离并提取关键信息，
重点展示用户信息提取结果的准确性。

准确性判断依据：
  1. 提取的 name/dob 能否在用户消息中找到（交叉验证）
  2. 用户消息中有日期/姓名但提取为空（漏提取）
  3. ERROR/WARNING 日志
  4. 请求耗时异常

用法:
  python utils/format_log.py logs/user_profile_1k.log
  python utils/format_log.py logs/user_profile_1k.log -o logs/log_read/
  python utils/format_log.py logs/
"""
import re
import sys
import argparse
from pathlib import Path

PROJECT_ROOT = Path(__file__).parent.parent
OUTPUT_DIR = PROJECT_ROOT / "logs" / "log_read"

# ──────────────────────────────────────────────────────────────────────────────
# 行解析正则
# ──────────────────────────────────────────────────────────────────────────────

# INFO 行: profile_v1 (log_id): [history] <-> [resp] ,cost:X ms
RE_INFO = re.compile(
    r'^(\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2}),\d+\s+root INFO:\s+profile_v1 \(([^)]+)\):\s+(.+)$'
)
# DEBUG req 行
RE_REQ = re.compile(
    r'^(\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2}),\d+\s+root DEBUG:\s+profile_v1 \(([^)]+)\)\s+req body:\s+(.+)$'
)
# ERROR / WARNING
RE_ERROR = re.compile(
    r'^(\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2}),\d+\s+root ERROR:\s+(.+)$'
)
RE_WARNING = re.compile(
    r'^(\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2}),\d+\s+root WARNING:\s+(.+)$'
)

# ──────────────────────────────────────────────────────────────────────────────
# 解析工具
# ──────────────────────────────────────────────────────────────────────────────

def truncate(s: str, n: int = 80) -> str:
    s = s.strip().replace('\n', ' ').replace('\r', '')
    return s if len(s) <= n else s[:n] + '…'


def extract_dialog_turns(raw: str, max_turns: int = 10) -> list:
    """从 history 原始字符串提取对话，返回 [{'role', 'text'}]"""
    turns = []

    # Message(...) 对象格式（req body 里）
    for msg in re.findall(r"Message\(([^)]+)\)", raw):
        fu = re.search(r"from_user=(\w+)", msg)
        tx = re.search(r"(?:msg|text)='([^']*)'", msg)
        if fu and tx:
            turns.append({
                'role': 'user' if fu.group(1) == 'True' else 'advisor',
                'text': tx.group(1),
            })
        if len(turns) >= max_turns:
            break
    if turns:
        return turns

    # Python dict 格式（INFO 行里）
    for entry in re.findall(r"\{[^{}]+\}", raw):
        fu = re.search(r"'from_user':\s*(True|False)", entry)
        tx = re.search(r"'(?:msg|text)':\s*'([^']*)'", entry)
        if fu and tx:
            turns.append({
                'role': 'user' if fu.group(1) == 'True' else 'advisor',
                'text': tx.group(1),
            })
        if len(turns) >= max_turns:
            break
    return turns


def parse_resp(resp_raw: str) -> dict:
    """
    从 INFO 行的 resp 部分解析结构化结果。
    格式: user_info=UserInfo(name='...', dob='...', age=..., gender='...')
          others_info=[OtherInfo(...)] duration=0.0 ,cost:X ms
    """
    fields = {}

    # user_info 块
    ui = re.search(r"user_info=UserInfo\(([^)]+)\)", resp_raw)
    if ui:
        block = ui.group(1)
        for key in ('name', 'dob', 'gender'):
            m = re.search(rf"{key}=('[^']*'|None)", block)
            if m:
                val = m.group(1).strip("'")
                fields[key] = None if val == 'None' else val
        m = re.search(r"age=(-?\d+)", block)
        if m:
            fields['age'] = int(m.group(1))

    # others_info 块
    oi = re.search(r"others_info=\[(.+?)\]\s*(?:duration|,cost)", resp_raw)
    if oi:
        fields['others_raw'] = oi.group(1).strip()

    # cost
    m = re.search(r",cost:([\d.]+)\s*ms", resp_raw)
    if m:
        fields['cost_ms'] = float(m.group(1))

    return fields


def cross_validate(prof: dict, turns: list) -> dict:
    """
    交叉验证提取结果与用户消息是否一致。
    返回:
      name_found:          提取的 name 能在用户消息中找到
      dob_found:           提取的 dob 能在用户消息中找到
      possible_missed_dob: dob 为空但用户消息中有日期模式
    """
    user_text = ' '.join(t['text'] for t in turns if t['role'] == 'user').lower()

    result = {
        'name_found': None,
        'dob_found': None,
        'possible_missed_dob': False,
    }

    # name 验证
    name = prof.get('name')
    if name:
        result['name_found'] = name.lower() in user_text

    # dob 验证
    dob = prof.get('dob')
    if dob and re.match(r'\d{4}-\d{2}-\d{2}', dob):
        year, month, day = dob.split('-')
        # 生成多种可能的日期表示
        candidates = [
            dob,                                    # 1987-09-03
            f"{month}/{day}/{year}",                # 09/03/1987
            f"{day}/{month}/{year}",                # 03/09/1987
            f"{month}-{day}-{year}",                # 09-03-1987
            f"{day}-{month}-{year}",                # 03-09-1987
            f"{month.lstrip('0')}/{day.lstrip('0')}/{year}",   # 9/3/1987
            f"{day.lstrip('0')}/{month.lstrip('0')}/{year}",   # 3/9/1987
            f"{year[2:]}",                          # 87 (两位年份)
            year,                                   # 1987
        ]
        result['dob_found'] = any(c in user_text for c in candidates)

    # 漏提取检测：dob 为空但消息里有日期模式
    if not dob:
        date_pattern = re.compile(
            r'\b\d{1,2}[-/]\d{1,2}[-/]\d{2,4}\b'   # 数字日期
            r'|\b\d{4}[-/]\d{1,2}[-/]\d{1,2}\b'    # YYYY-MM-DD
            r'|\b\d{2}\.\d{2}\.\d{2,4}\b'           # DD.MM.YY
        )
        result['possible_missed_dob'] = bool(date_pattern.search(user_text))

    return result


# ──────────────────────────────────────────────────────────────────────────────
# 核心解析
# ──────────────────────────────────────────────────────────────────────────────

def parse_log_file(filepath: Path) -> list:
    with open(filepath, encoding='utf-8') as f:
        lines = f.readlines()

    requests = []
    cur = None

    for line in lines:
        # INFO 行 → 新请求
        m = RE_INFO.match(line)
        if m:
            ts, log_id, body = m.groups()
            # 分离 history 和 resp
            if ' <-> ' in body:
                sep = body.index(' <-> ')
                history_raw = body[:sep]
                resp_raw = body[sep + 4:]
            else:
                history_raw = body
                resp_raw = ''
            cur = {
                'log_id': log_id,
                'ts': ts,
                'history_raw': history_raw,
                'resp_raw': resp_raw,
                'errors': [],
                'warnings': [],
            }
            requests.append(cur)
            continue

        # ERROR
        m = RE_ERROR.match(line)
        if m:
            if cur is not None:
                cur['errors'].append(m.group(2))
            continue

        # WARNING
        m = RE_WARNING.match(line)
        if m:
            if cur is not None:
                cur['warnings'].append(m.group(2))
            continue

    return requests


# ──────────────────────────────────────────────────────────────────────────────
# 格式化输出
# ──────────────────────────────────────────────────────────────────────────────

def format_request(req: dict) -> str:
    ts      = req.get('ts', '')
    lid     = req.get('log_id', '')
    short_id = (lid[:36] + '…') if len(lid) > 36 else lid

    lines = [f"{'─' * 80}"]
    lines.append(f"  ⏱  {ts}   {short_id}")

    resp_raw = req.get('resp_raw', '')
    history_raw = req.get('history_raw', '')

    # 解析响应结果
    prof = parse_resp(resp_raw) if resp_raw else {}
    turns = extract_dialog_turns(history_raw)

    # 耗时
    cost = prof.get('cost_ms')
    cost_str = f"  cost: {cost:.1f}ms" if cost is not None else ''

    # 提取结果行
    if prof:
        name   = prof.get('name')   or '-'
        dob    = prof.get('dob')    or '-'
        age    = prof.get('age',    '-')
        gender = prof.get('gender') or '-'
        lines.append(f"  📌 结果{cost_str}")
        lines.append(f"     name={name}   dob={dob}   age={age}   gender={gender}")
        if prof.get('others_raw'):
            lines.append(f"     others: {truncate(prof['others_raw'], 90)}")
    else:
        lines.append(f"  ❌ (无响应结果){cost_str}")

    # 交叉验证
    if prof and turns:
        cv = cross_validate(prof, turns)
        issues = []

        if cv['name_found'] is False:
            issues.append(f"⚠️  name='{prof.get('name')}' 未在用户消息中找到")
        if cv['dob_found'] is False:
            issues.append(f"⚠️  dob='{prof.get('dob')}' 未在用户消息中找到")
        if cv['possible_missed_dob']:
            issues.append(f"⚠️  dob 为空，但用户消息中存在日期模式（可能漏提取）")

        if issues:
            lines.append(f"  🔍 准确性核查:")
            for issue in issues:
                lines.append(f"     {issue}")
        else:
            checks = []
            if cv['name_found'] is True:
                checks.append(f"name ✓")
            if cv['dob_found'] is True:
                checks.append(f"dob ✓")
            if checks:
                lines.append(f"  🔍 准确性核查: {', '.join(checks)}")

    # ERROR / WARNING
    for err in req.get('errors', []):
        lines.append(f"  ⚠️  ERROR: {err}")
    for w in req.get('warnings', []):
        lines.append(f"  ⚠️  WARN:  {truncate(w, 100)}")

    # 对话（前 10 句）
    if turns:
        lines.append(f"  💬 对话 (前{len(turns)}句):")
        for t in turns:
            prefix = "     [user]   " if t['role'] == 'user' else "     [advisor] "
            lines.append(prefix + t['text'].replace('\n', ' ').strip())

    return "\n".join(lines)


def build_summary(reqs: list) -> str:
    total = len(reqs)
    has_resp = sum(1 for r in reqs if r.get('resp_raw'))
    no_resp  = total - has_resp
    has_error = sum(1 for r in reqs if r.get('errors'))

    dob_null = name_null = 0
    name_not_found = dob_not_found = possible_missed = 0

    for r in reqs:
        if not r.get('resp_raw'):
            continue
        prof = parse_resp(r['resp_raw'])
        turns = extract_dialog_turns(r.get('history_raw', ''))
        if not prof.get('dob'):
            dob_null += 1
        if not prof.get('name'):
            name_null += 1
        if turns:
            cv = cross_validate(prof, turns)
            if cv['name_found'] is False:
                name_not_found += 1
            if cv['dob_found'] is False:
                dob_not_found += 1
            if cv['possible_missed_dob']:
                possible_missed += 1

    lines = [
        f"\n{'═' * 80}",
        f"汇总统计  ({total} 请求)",
        f"{'─' * 80}",
        f"  总请求数:              {total}",
        f"  有响应结果:            {has_resp}  ({has_resp/total*100:.1f}%)",
        f"  无响应结果:            {no_resp}",
        f"  含 ERROR:              {has_error}",
        f"",
        f"  ── 提取结果 ──",
        f"  DOB 为空:              {dob_null}  ({dob_null/has_resp*100:.1f}%)" if has_resp else "",
        f"  name 为空:             {name_null}  ({name_null/has_resp*100:.1f}%)" if has_resp else "",
        f"",
        f"  ── 准确性核查 ──",
        f"  name 未在消息中找到:   {name_not_found}  (可能提取错误)",
        f"  dob 未在消息中找到:    {dob_not_found}  (可能提取错误)",
        f"  dob 为空但有日期模式:  {possible_missed}  (可能漏提取)",
    ]
    return "\n".join(l for l in lines if l is not None)


# ──────────────────────────────────────────────────────────────────────────────
# 主逻辑
# ──────────────────────────────────────────────────────────────────────────────

def process_file(input_path: Path, output_dir: Path):
    print(f"处理: {input_path}")
    reqs = parse_log_file(input_path)

    out_file = output_dir / f"{input_path.stem}_readable.log"
    sections = [
        f"日志优化报告",
        f"原始文件: {input_path}",
        f"请求数:   {len(reqs)}",
        "",
    ]
    for req in reqs:
        sections.append(format_request(req))
    sections.append(build_summary(reqs))

    with open(out_file, 'w', encoding='utf-8') as f:
        f.write("\n".join(sections))
    print(f"  → {out_file}  ({len(reqs)} 请求)")


def process_dir(input_dir: Path, output_dir: Path):
    log_files = sorted(input_dir.glob("user_profile*.log"))
    if not log_files:
        print(f"目录下未找到 user_profile*.log: {input_dir}")
        return
    for fp in log_files:
        process_file(fp, output_dir)


def main():
    parser = argparse.ArgumentParser(description="解析并优化 user_profile 日志")
    parser.add_argument('path', type=str, help="日志文件或目录路径")
    parser.add_argument('-o', '--output', type=str, default=None,
                        help="输出目录 (默认: logs/log_read/)")
    args = parser.parse_args()

    input_path = Path(args.path)
    output_dir = Path(args.output) if args.output else OUTPUT_DIR
    output_dir.mkdir(parents=True, exist_ok=True)

    if input_path.is_dir():
        process_dir(input_path, output_dir)
    elif input_path.is_file():
        process_file(input_path, output_dir)
    else:
        print(f"路径不存在: {input_path}")
        sys.exit(1)


if __name__ == '__main__':
    main()
