#!/usr/bin/env python3
# 上游 m3u 体检：候选流与现有流同口径抽样探测，合格才允许替换
# 退出码 0 = 接受候选；1 = 拒绝候选（保留现有文件）
import json
import os
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor

TIMEOUT = 8
SAMPLE = 20
MIN_COUNT = 450
MIN_RATIO = 0.55
TOLERANCE = 0.10
UA = "Mozilla/5.0 (Linux; Android 13) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0 Mobile Safari/537.36"


def parse(path):
    urls = []
    if not os.path.exists(path):
        return urls
    lines = open(path, encoding="utf-8", errors="ignore").read().splitlines()
    for i, line in enumerate(lines):
        if not line.startswith("#EXTINF"):
            continue
        for nxt in lines[i + 1:]:
            s = nxt.strip()
            if not s:
                continue
            if s.startswith("#"):
                break
            urls.append(s)
            break
    return urls


def probe(url):
    try:
        r = subprocess.run(
            ["curl", "-sS", "-L", "--max-time", str(TIMEOUT), "-A", UA,
             "-r", "0-3000", "-o", "/dev/null", "-w", "%{http_code}", url],
            capture_output=True, text=True, timeout=TIMEOUT + 6)
        return r.stdout.strip()[-3:] in ("200", "206")
    except Exception:
        return False


def probe_set(urls):
    n = len(urls)
    if n == 0:
        return []
    if n <= SAMPLE:
        picked = urls
    else:
        step = n // SAMPLE
        picked = [urls[i * step] for i in range(SAMPLE)]
    with ThreadPoolExecutor(max_workers=10) as pool:
        return list(pool.map(probe, picked))


def main():
    cand_path, cur_path, report_path = sys.argv[1], sys.argv[2], sys.argv[3]
    cand = parse(cand_path)
    cur = parse(cur_path)

    with ThreadPoolExecutor(max_workers=10) as pool:
        cand_res = list(pool.map(probe, ([cand[i * (len(cand) // SAMPLE)] for i in range(SAMPLE)] if len(cand) > SAMPLE else cand))) if cand else []
        cur_res = list(pool.map(probe, ([cur[i * (len(cur) // SAMPLE)] for i in range(SAMPLE)] if len(cur) > SAMPLE else cur))) if cur else []

    cand_ratio = (sum(cand_res) / len(cand_res)) if cand_res else 0.0
    cur_ratio = (sum(cur_res) / len(cur_res)) if cur_res else 0.0
    uniq_ratio = (len(set(cand)) / len(cand)) if cand else 0.0

    reasons = []
    if len(cand) < MIN_COUNT:
        reasons.append("频道数 %d < %d" % (len(cand), MIN_COUNT))
    if uniq_ratio < 0.90:
        reasons.append("重复链接过多 唯一率 %.0f%%" % (uniq_ratio * 100))
    if cand_ratio < MIN_RATIO:
        reasons.append("抽样可播率 %.0f%% < %.0f%%" % (cand_ratio * 100, MIN_RATIO * 100))
    if cur_res and cand_ratio < cur_ratio - TOLERANCE:
        reasons.append("比现有源差 %.0f%%（现 %.0f%% vs 新 %.0f%%）" % ((cur_ratio - cand_ratio) * 100, cur_ratio * 100, cand_ratio * 100))

    accept = not reasons
    report = {
        "checked_at": time.strftime("%Y-%m-%d %H:%M:%S UTC", time.gmtime()),
        "upstream_channels": len(cand),
        "current_channels": len(cur),
        "sampled": len(cand_res),
        "upstream_ok": sum(cand_res),
        "current_ok": sum(cur_res),
        "upstream_ratio": round(cand_ratio, 3),
        "current_ratio": round(cur_ratio, 3),
        "unique_ratio": round(uniq_ratio, 3),
        "decision": "accept" if accept else "reject",
        "reason": "；".join(reasons) if reasons else "全部检查通过",
    }
    open(report_path, "w", encoding="utf-8").write(json.dumps(report, ensure_ascii=False, indent=2) + "\n")
    print(json.dumps(report, ensure_ascii=False))
    sys.exit(0 if accept else 1)


if __name__ == "__main__":
    main()
