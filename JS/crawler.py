#!/usr/bin/env python3
# -*- coding: utf-8 -*-
import os
os.environ["PYTHONUTF8"] = "1"
import gzip
import copy
import re
import json
from io import BytesIO
import requests
from lxml import etree
from datetime import datetime, timezone, timedelta

def clean_xml_illegal_chars(raw_text):
    illegal_re = re.compile(r'[\x00-\x08\x0b\x0c\x0e-\x1f\u2011]')
    return illegal_re.sub('', raw_text)

def remove_icons(element):
    for icon in element.xpath(".//icon"):
        icon.getparent().remove(icon)

def parse_epg_time(s):
    m = re.match(r"(\d{14})", s)
    if not m:
        return None
    dt_str = m.group(1)
    return datetime.strptime(dt_str, "%Y%m%d%H%M%S")

# ==========配置==========
DAY_OFFSETS = [-1, 0, 1, 2]
SOURCE_PATH = "JSTV"
SOURCE_NAME = "江苏"
SLEEP_MIN = 3.5
SLEEP_MAX = 6.0
OUTPUT_DIR = "."  # 脚本在JS文件夹，. 代表当前JS目录

JIANGSU_CHANNELS = {
    "江苏卫视",
    "江苏综艺频道",
    "江苏城市频道",
    "江苏影视频道",
    "江苏靓妆频道",
    "江苏休闲体育频道",
    "江苏优漫卡通频道",
    "江苏新闻频道",
    "江苏教育电视台",
    "江苏国际频道",
    "江苏学习频道 *",
    "好享购物频道",
    "江苏视频频道*"
}

def match_channel(name):
    return name in JIANGSU_CHANNELS

class SingleSourceCrawler:
    def __init__(self, source_path, source_name):
        self.source_path = source_path
        self.source_name = source_name
        self.base_url = f"https://www.tvmao.com/program/duration/{source_path}"
        self.session = requests.Session()
        self.session.headers.update({
            "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/128.0.0.0 Safari/537.36",
            "Accept-Language": "zh-CN,zh;q=0.9",
            "Referer": "https://www.tvmao.com/"
        })
        self.hours = list(range(0,24,2))
        self.channel_map = {}
        self.program_list = []

    def fetch_page(self, w, h):
        url = f"{self.base_url}/w{w}-h{h}.html"
        try:
            resp = self.session.get(url, timeout=25)
            resp.raise_for_status()
            return clean_xml_illegal_chars(resp.text)
        except Exception as e:
            print(f"    ❌ {url} 失败：{e}")
            return None

    def parse(self, html, target_date):
        if not html:
            return
        try:
            root = etree.HTML(html)
            channels = root.xpath('//div[contains(@class,"channel-item")]')
            for ch in channels:
                cname = ch.xpath('.//div[@class="channel-name"]/text()')
                if not cname:
                    continue
                cname = cname[0].strip()
                if not match_channel(cname):
                    continue
                cid = re.sub(r'\W+','_',cname)
                if cid not in self.channel_map:
                    self.channel_map[cid] = cname
                programs = ch.xpath('.//div[@class="program-item"]')
                for p in programs:
                    pname = p.xpath('.//div[@class="program-title"]/text()')
                    ptime = p.xpath('.//div[@class="program-time"]/text()')
                    if not pname or not ptime:
                        continue
                    self.program_list.append({
                        "cid":cid,
                        "cname":cname,
                        "pname":pname[0].strip(),
                        "ptime":ptime[0].strip(),
                        "date":target_date
                    })
        except Exception as e:
            print(f"解析异常：{e}")

    def run(self):
        print(f"====开始抓取 {self.source_name}====")
        for off in DAY_OFFSETS:
            dt = datetime.now().date() + timedelta(days=off)
            w = dt.strftime("%Y%m%d")
            print(f"\n--日期 {w} --")
            for h in self.hours:
                print(f"  h{h:02d} ... ",end="")
                html = self.fetch_page(w, h)
                if html:
                    self.parse(html, w)
                    print("OK")
                else:
                    print("FAIL")
        print(f"\n抓取完成，匹配频道数量：{len(self.channel_map)}，节目数量：{len(self.program_list)}")

    def save_xmlgz(self):
        root = etree.Element("tv")
        for cid,cname in self.channel_map.items():
            ch = etree.SubElement(root, "channel", attrib={"id":cid})
            etree.SubElement(ch, "display-name").text = cname
        for prog in self.program_list:
            p = etree.SubElement(root, "programme", attrib={"channel":prog["cid"]})
            etree.SubElement(p, "title").text = prog["pname"]
        out_path = os.path.join(OUTPUT_DIR, "tvmao.xml.gz")
        buf = BytesIO()
        etree.ElementTree(root).write(buf, encoding="utf-8", xml_declaration=True, pretty_print=True)
        buf.seek(0)
        with gzip.open(out_path, "wb") as f:
            f.write(buf.read())
        print(f"\n✅输出文件：{out_path}")

if __name__ == "__main__":
    crawler = SingleSourceCrawler(SOURCE_PATH, SOURCE_NAME)
    crawler.run()
    crawler.save_xmlgz()
    print("✅江苏台抓取结束，非白名单频道全部丢弃")