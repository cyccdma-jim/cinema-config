#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""把手机端 config.json 转成盒子（影视仓/TVBox）可用的 box_config.json。

区别仅在于资源路径：手机包里的 assets:// 换成本仓库的远程地址，
这样盒子不用装我们定制的 APK 也能跑同一套站点与直播。
"""
import pathlib

BASE = "https://raw.githubusercontent.com/cyccdma-jim/cinema-config/main/"
REPL = [
    ("assets://jar/fan.txt", BASE + "fan.jar"),
    ("assets://js/", BASE + "assets/js/"),
    ("assets://lib/", BASE + "assets/lib/"),
    ("assets://json/", BASE + "assets/json/"),
]


def main() -> None:
    src = pathlib.Path("config.json")
    text = src.read_text(encoding="utf-8")
    for old, new in REPL:
        text = text.replace(old, new)
    out = pathlib.Path("box_config.json")
    out.write_text(text, encoding="utf-8")
    print("box_config.json written:", len(text.encode("utf-8")), "bytes")
    assert "assets://" not in text, "仍有未替换的 assets:// 引用"


if __name__ == "__main__":
    main()
