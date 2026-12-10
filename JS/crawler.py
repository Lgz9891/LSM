#!/usr/bin/env python3
# -*- coding: utf-8 -*-
import os
os.environ["PYTHONUTF8"] = "1"
import gzip
import re
from io import BytesIO
import requests
from lxml import etree
from datetime import datetime, timedelta

OUTPUT_DIR = "."
BASE = "https://www.tvmao.com"

JIANGSU = [
    {"name": "江苏卫视",          "path": "/program_satellite/JSTV1"},
    {"name": "江苏综艺频道",      "path": "/program/JSTV-JSTV2"},
    {"name": "江苏城市频道",      "path": "/program/JSTV-JSTV3"},
    {"name": "江苏影视频道",      "path": "/program/JSTV-JSTV4"},
    {"name": "江苏靓妆频道",      "path": "/program_digital/JSTV5"},
    {"name": "江苏休闲体育频道",  "path": "/program/JSTV-JSTV6"},
    {"name": "江苏优漫卡通频道",  "path": "/program/JSTV-JSTV7"},
    {"name": "江苏新闻频道",      "path": "/program/JSTV-JSTV8"},
    {"name": "江苏教育电视台",    "path": "/program/JSTV-JSTV9"},
    {"name": "江苏国际频道",      "path": "/program/JSTV-JSTV10"},
    {"name": "江苏学习频道 *",    "path": "/program/JSTV-JETVZK"},
    {"name": "好享购物频道",      "path": "/program/JSTV-HXGW"},
    {"name": "江苏视频频道*",     "path": "/program/JSTV-JSSPPD"},
]

session = requests.Session()
session.headers.update({
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/128.0.0.0 Safari/537.36",
    "Referer": BASE
})

channel_map = {}
program_list = []

# w偏移对应日期
base_day = datetime.now().date()
w_date_map = {
    1: base_day - timedelta(days=1),
    2: base_day,
    3: base_day + timedelta(days=1),
    4: base_day + timedelta(days=2),
}

for w_offset in [1, 2, 3, 4]:
    day = w_date_map[w_offset]
    day_str = day.strftime("%Y%m%d")
    for ch in JIANGSU:
        cname = ch["name"]
        full_url = f"{BASE}{ch['path']}-w{w_offset}.html"
        print(f"Fetch {cname:16s} | {full_url}")
        try:
            resp = session.get(full_url, timeout=22)
            resp.raise_for_status()
            html = resp.text
            root = etree.HTML(html)
            cid = re.sub(r'\W+', '_', cname)
            channel_map[cid] = cname

            day_progs = []
            time_nodes = root.xpath('//div[contains(text(),":") and string-length()=5]')
            for t_node in time_nodes:
                time_text = t_node.text.strip()
                m = re.match(r'(\d{2}):(\d{2})', time_text)
                if not m:
                    continue
                hh, mm = int(m.group(1)), int(m.group(2))
                title_node = t_node.xpath('./following-sibling::div[1]')
                if not title_node:
                    continue
                title_text = title_node[0].xpath('string(.)').strip()
                if not title_text:
                    continue
                dt = datetime(year=day.year, month=day.month, day=day.day, hour=hh, minute=mm)
                day_progs.append({"dt": dt, "title": title_text})

            # 按时间排序 + 填充stop
            day_progs.sort(key=lambda x: x["dt"])
            for idx, item in enumerate(day_progs):
                start_dt = item["dt"]
                if idx + 1 < len(day_progs):
                    stop_dt = day_progs[idx + 1]["dt"]
                else:
                    # 最后一条兜底 +60分钟
                    stop_dt = start_dt + timedelta(minutes=60)
                program_list.append({
                    "cid": cid,
                    "start": start_dt.strftime("%Y%m%d%H%M%S"),
                    "stop": stop_dt.strftime("%Y%m%d%H%M%S"),
                    "title": item["title"]
                })
        except Exception as e:
            print(f"❌ {cname} 失败：{str(e)[:120]}")

print(f"\n====统计结果====\n频道数：{len(channel_map)}，节目总数：{len(program_list)}")

tv_root = etree.Element("tv")
for cid, cname in channel_map.items():
    ch_node = etree.SubElement(tv_root, "channel", {"id": cid})
    etree.SubElement(ch_node, "display-name").text = cname

for p in program_list:
    prog_node = etree.SubElement(tv_root, "programme", {
        "channel": p["cid"],
        "start": p["start"] + " +0800",
        "stop": p["stop"] + " +0800"
    })
    etree.SubElement(prog_node, "title").text = p["title"]

out_gz = os.path.join(OUTPUT_DIR, "tvmao.xml.gz")
buf = BytesIO()
etree.ElementTree(tv_root).write(buf, encoding="utf-8", xml_declaration=True, pretty_print=True)
buf.seek(0)
with gzip.open(out_gz, "wb") as f:
    f.write(buf.read())

print(f"\n✅输出文件：{out_gz}")