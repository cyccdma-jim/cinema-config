#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""把手机端 config.json 转成盒子（影视仓/TVBox）可用的 box_config.json。

三处差异：
1) 资源路径：手机包里的 assets:// 换成本仓库的远程地址，盒子不装定制 APK 也能跑同一套站点。
2) 直播：把「大吉直播」写成 config 的 lives，盒子类应用普遍只认接口里的 lives，
   通过 livePush 单推 json 包装的直播源会出现空列表。
3) 站源：把 sites_extra.json 里实测可用的苹果CMS采集站（type=1，不需要 jar/js）并入站点列表，
   原有 type=1 采集站整体替换，其余站点顺序不变（豆瓣┃搜索仍排第一，首页电影筛选依赖它）。
"""
import json
import pathlib

BASE = "https://raw.githubusercontent.com/cyccdma-jim/cinema-config/main/"
REPL = [
    ("assets://jar/fan.txt", BASE + "fan.jar"),
    ("assets://js/", BASE + "assets/js/"),
    ("assets://lib/", BASE + "assets/lib/"),
    ("assets://json/", BASE + "assets/json/"),
]


def merge_sites(data: dict) -> None:
    extra_path = pathlib.Path("sites_extra.json")
    if not extra_path.exists():
        print("sites_extra.json 不存在，跳过站源合并")
        return
    extra = json.loads(extra_path.read_text(encoding="utf-8"))
    keep = [s for s in data.get("sites", []) if s.get("type") not in (1, "1")]
    if not keep:
        return
    keys = {s.get("key") for s in keep}
    merged = []
    for s in extra:
        s = dict(s)
        if s.get("key") in keys:
            s["key"] = str(s.get("key")) + "_x"
        keys.add(s.get("key"))
        merged.append(s)
    data["sites"] = [keep[0]] + merged + keep[1:]
    print("站点合并：", len(keep), "+", len(merged), "=", len(data["sites"]))


def main() -> None:
    src = pathlib.Path("config.json")
    text = src.read_text(encoding="utf-8")
    for old, new in REPL:
        text = text.replace(old, new)
    assert "assets://" not in text, "仍有未替换的 assets:// 引用"

    data = json.loads(text)
    merge_sites(data)
    data["lives"] = [
        {
            "name": "大吉直播",
            "type": 0,
            "url": BASE + "best_sorted.m3u",
            "playerType": 1,
        }
    ]

    out = pathlib.Path("box_config.json")
    out.write_text(
        json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    print("box_config.json written:", out.stat().st_size, "bytes; lives:", data["lives"])


if __name__ == "__main__":
    main()
