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

def clean_xml_illegal_chars(raw_text):
    illegal_re = re.compile(r'[\x00-\x08\x0b\x0c\x0e-\x1f\u2011]')
    return illegal_re.sub('', raw_text)

# 配置
DAY_OFFSETS = [-1, 0, 1, 2]
AREA_CODE = "320000"  # 江苏地区码
OUTPUT_DIR = "."

JIANGSU_CHANNELS = {
    "江苏卫视",
    "江苏综艺频道",
    "江苏城市频道",
    "江苏影视频道",
    "江苏体育休闲频道",
    "江苏优漫卡通频道",
    "江苏新闻频道",
    "江苏教育频道",
    "江苏国际频道",
    "好享购物频道"
}

def match_channel(name):
    return name.strip() in JIANGSU_CHANNELS

class TVMAOCrawler:
    def __init__(self):
        self.session = requests.Session()
        self.session.headers.update({
            "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/128.0.0.0 Safari/537.36",
            "Referer": "https://www.tvmao.com/"
        })
        self.channel_map = {}
        self.programs = []

    def fetch_day(self, date_str):
        url = f"https://www.tvmao.com/program/duration/{AREA_CODE}/w{date_str}.html"
        try:
            resp = self.session.get(url, timeout=30)
            resp.raise_for_status()
            return clean_xml_illegal_chars(resp.text)
        except Exception as e:
            print(f"❌ {url} 失败: {e}")
            return None

    def parse_page(self, html):
        if not html:
            return
        root = etree.HTML(html)
        blocks = root.xpath('//div[contains(@class,"program-group")]')
        for blk in blocks:
            cname_el = blk.xpath('.//div[@class="title"]/text()')
            if not cname_el:
                continue
            cname = cname_el[0].strip()
            if not match_channel(cname):
                continue
            cid = re.sub(r'\W+', '_', cname)
            if cid not in self.channel_map:
                self.channel_map[cid] = cname
            items = blk.xpath('.//div[@class="program-item"]')
            for it in items:
                time_text = it.xpath('.//div[@class="time"]/text()')
                title_text = it.xpath('.//div[@class="name"]/text()')
                if not time_text or not title_text:
                    continue
                self.programs.append({
                    "cid": cid,
                    "title": title_text[0].strip(),
                    "time": time_text[0].strip()
                })

    def run(self):
        print("==== 开始抓取江苏电视猫 EPG ====")
        for off in DAY_OFFSETS:
            d = datetime.now().date() + timedelta(days=off)
            ds = d.strftime("%Y%m%d")
            print(f"\n日期：{ds}")
            html = self.fetch_day(ds)
            if html:
                self.parse_page(html)
                print(f"OK，当前频道计数：{len(self.channel_map)}")
        print(f"\n汇总：匹配频道 {len(self.channel_map)}，节目 {len(self.programs)}")

    def save_xmlgz(self):
        root = etree.Element("tv")
        for cid, cname in self.channel_map.items():
            ch = etree.SubElement(root, "channel", {"id": cid})
            etree.SubElement(ch, "display-name").text = cname
        for p in self.programs:
            prog = etree.SubElement(root, "programme", {"channel": p["cid"]})
            etree.SubElement(prog, "title").text = p["title"]
        out = os.path.join(OUTPUT_DIR, "tvmao.xml.gz")
        buf = BytesIO()
        etree.ElementTree(root).write(buf, encoding="utf-8", xml_declaration=True, pretty_print=True)
        buf.seek(0)
        with gzip.open(out, "wb") as f:
            f.write(buf.read())
        print(f"\n✅ 输出：{out}")

if __name__ == "__main__":
    cr = TVMAOCrawler()
    cr.run()
    cr.save_xmlgz()