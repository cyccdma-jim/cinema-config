#!/usr/bin/env python3
# 严口径体检：必须能取到真实分片才算存活（只看 HTTP 200 会高估）
import json
import re
import os
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from urllib.parse import urljoin

TIMEOUT = 12
SAMPLE = 30
MIN_COUNT = 450
MIN_RATIO = 0.60
TOLERANCE = 0.10
MIN_SEG_BYTES = 1000
UA = ("Mozilla/5.0 (Linux; Android 13) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/120.0 Mobile Safari/537.36")


def get(url, rng="0-20000", timeout=TIMEOUT):
    """返回 (http_code, body_bytes)"""
    try:
        r = subprocess.run(
            ["curl", "-sS", "-L", "--max-time", str(timeout), "-A", UA,
             "-r", rng, "-w", "\n%{http_code}", url],
            capture_output=True, timeout=timeout + 8)
        raw = r.stdout
        if b"\n" not in raw:
            return "000", b""
        body, code = raw.rsplit(b"\n", 1)
        return code.decode("ascii", "ignore").strip()[-3:], body
    except Exception:
        return "000", b""


def playlist_lines(text):
    return [l.strip() for l in text.splitlines() if l.strip() and not l.strip().startswith("#")]


def pick_segment(text):
    """直播取最新分片（列表末尾），点播取首个分片"""
    lines = playlist_lines(text)
    if not lines:
        return None
    if "#EXT-X-ENDLIST" in text:
        return lines[0]
    return lines[-1]


def probe_once(url):
    # 播放列表必须整份取（Range 截断会把最新分片切掉，导致误判为死链）
    code, body = get(url, rng="0-")
    if code not in ("200", "206") or not body:
        return False

    if b"#EXTM3U" in body or b"#EXT-X" in body:
        text = body.decode("utf-8", "ignore")
        # 主播放列表：往下跟一层变体
        if "#EXT-X-STREAM-INF" in text or re.search(r"#EXT-X-MEDIA:\s*TYPE=", text):
            variants = [urljoin(url, l.strip()) for l in text.splitlines()
                        if l.strip() and not l.strip().startswith("#")][:3]
            text = None
            for v in variants:
                c2, b2 = get(v, rng="0-")
                if c2 in ("200", "206") and (b"#EXT-X" in b2 or b"#EXTM3U" in b2):
                    url, text = v, b2.decode("utf-8", "ignore")
                    break
            if text is None:
                return False
        seg = pick_segment(text)
        if not seg:
            return False
        seg_url = urljoin(url, seg)
        c3, b3 = get(seg_url, rng="0-4000")
        return c3 in ("200", "206") and len(b3) >= MIN_SEG_BYTES

    # 非 m3u8：直连流，拿到足够字节即算活
    return len(body) >= MIN_SEG_BYTES


def probe(url):
    if probe_once(url):
        return True
    time.sleep(1.0)
    return probe_once(url)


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


def sample_urls(urls):
    n = len(urls)
    if n == 0:
        return []
    if n <= SAMPLE:
        return urls
    step = n // SAMPLE
    return [urls[i * step] for i in range(SAMPLE)]


def main():
    cand_path, cur_path, report_path = sys.argv[1], sys.argv[2], sys.argv[3]
    cand, cur = parse(cand_path), parse(cur_path)

    with ThreadPoolExecutor(max_workers=4) as pool:
        cand_urls = sample_urls(cand)
        cur_urls = sample_urls(cur)
        cand_res = list(pool.map(probe, cand_urls))
        cur_res = list(pool.map(probe, cur_urls))

    cand_ratio = (sum(cand_res) / len(cand_res)) if cand_res else 0.0
    cur_ratio = (sum(cur_res) / len(cur_res)) if cur_res else 0.0
    uniq_ratio = (len(set(cand)) / len(cand)) if cand else 0.0

    reasons = []
    if len(cand) < MIN_COUNT:
        reasons.append("频道数 %d < %d" % (len(cand), MIN_COUNT))
    if uniq_ratio < 0.90:
        reasons.append("重复链接过多 唯一率 %.0f%%" % (uniq_ratio * 100))
    if cand_ratio < MIN_RATIO:
        reasons.append("分片存活率 %.0f%% < %.0f%%" % (cand_ratio * 100, MIN_RATIO * 100))
    if cur_res and cand_ratio < cur_ratio - TOLERANCE:
        reasons.append("比现有源差 %.0f 个点（现 %.0f%% vs 新 %.0f%%）"
                       % ((cur_ratio - cand_ratio) * 100, cur_ratio * 100, cand_ratio * 100))

    report = {
        "checked_at": time.strftime("%Y-%m-%d %H:%M:%S UTC", time.gmtime()),
        "mode": "segment",  # 取分片判定
        "upstream_channels": len(cand),
        "current_channels": len(cur),
        "sampled": len(cand_res),
        "upstream_ok": sum(cand_res),
        "current_ok": sum(cur_res),
        "upstream_ratio": round(cand_ratio, 3),
        "current_ratio": round(cur_ratio, 3),
        "unique_ratio": round(uniq_ratio, 3),
        "decision": "accept" if not reasons else "reject",
        "reason": "；".join(reasons) if reasons else "全部检查通过",
        "upstream_dead": [u for u, ok in zip(cand_urls, cand_res) if not ok],
    }
    open(report_path, "w", encoding="utf-8").write(
        json.dumps(report, ensure_ascii=False, indent=2) + "\n")
    print(json.dumps({k: report[k] for k in
                      ("mode", "upstream_channels", "sampled", "upstream_ok",
                       "current_ok", "upstream_ratio", "current_ratio",
                       "decision", "reason")}, ensure_ascii=False))
    sys.exit(0 if not reasons else 1)


if __name__ == "__main__":
    main()
