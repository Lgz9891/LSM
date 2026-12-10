#!/usr/bin/env python3
# -*- coding: utf-8 -*-
import os
os.environ["TZ"] = "Asia/Shanghai"
import time
time.tzset()

import requests
from bs4 import BeautifulSoup
import re
import gzip
from datetime import datetime, timedelta
import xml.etree.ElementTree as ET
from xml.dom import minidom
import random

# ==========配置==========
DAY_OFFSETS = [-1, 0, 1, 2]
SOURCE_PATH = "JSTV"
SOURCE_NAME = "江苏"
REQ_SLEEP_MIN = 3.5
REQ_SLEEP_MAX = 6.0
OUTPUT_DIR = "JS"   # 输出文件夹：仓库根目录/JS

# ✅网页抓取到的江苏省级台原始名称，严格全字匹配
JIANGSU_PROVINCE_CHANNELS = {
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

def date_to_w(target_date: datetime):
    return target_date.weekday() + 1

def is_keep_channel(chan_name: str) -> bool:
    return chan_name in JIANGSU_PROVINCE_CHANNELS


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
        self.hour_blocks = list(range(0, 24, 2))
        self.channels = {}
        self.programs = []

    def fetch_page(self, w, hour):
        url = f"{self.base_url}/w{w}-h{hour}.html"
        max_retry = 2
        for attempt in range(max_retry):
            try:
                time.sleep(random.uniform(REQ_SLEEP_MIN, REQ_SLEEP_MAX))
                resp = self.session.get(url, timeout=25)
                resp.raise_for_status()
                resp.encoding = "utf-8"
                return resp.text
            except Exception as e:
                print(f"    请求异常 {url} 重试{attempt+1}: {e}")
                time.sleep(2.5)
        print(f"    ❌页面获取失败：{url}")
        return None

    def parse_html(self, html, target_date):
        soup = BeautifulSoup(html, "lxml")
        tables = soup.find_all("table", class_="timetable")
        for tbl in tables:
            for tr in tbl.find_all("tr"):
                td_chn = tr.find("td", class_="tdchn")
                if not td_chn:
                    continue
                a_link = td_chn.find("a", class_="black_link")
                if not a_link:
                    continue
                ch_name = a_link.get_text(strip=True)
                href = a_link.get("href", "")

                if not is_keep_channel(ch_name):
                    continue

                match = re.search(r'/program[^/]*/([^-]+)-w\d+\.html', href)
                if match:
                    ch_id = match.group(1)
                else:
                    ch_id = ch_name

                if ch_id not in self.channels:
                    self.channels[ch_id] = ch_name

                program_cells = tr.find_all("td", class_="tdpro")
                for cell in program_cells:
                    title_div = cell.find("div", class_="font14")
                    if not title_div:
                        continue
                    title_a = title_div.find("a")
                    if title_a:
                        title = title_a.get("title", "").strip() or title_a.get_text(strip=True)
                    else:
                        title = title_div.get_text(strip=True)

                    ep_match = re.search(r'\((\d+)\)', title_div.get_text())
                    if ep_match and title:
                        title = f"{title} 第{ep_match.group(1)}集"

                    time_div = cell.find("div", class_="font13")
                    if not time_div:
                        continue
                    t_str = time_div.get_text(strip=True)
                    tm = re.match(r'(\d{1,2}):(\d{2})-(\d{1,2}):(\d{2})', t_str)
                    if not tm:
                        continue
                    sh, sm, eh, em = map(int, tm.groups())
                    start_dt = target_date.replace(hour=sh, minute=sm, second=0, microsecond=0)
                    end_dt = target_date.replace(hour=eh, minute=em, second=0, microsecond=0)
                    if end_dt < start_dt:
                        end_dt += timedelta(days=1)

                    self.programs.append({
                        "channel_id": ch_id,
                        "title": title.strip(),
                        "start": start_dt,
                        "stop": end_dt
                    })

    def crawl(self):
        print(f"====开始抓取 {self.source_name}【仅省台白名单】====")
        base_today = datetime.now().replace(hour=0, minute=0, second=0, microsecond=0)
        for offset in DAY_OFFSETS:
            target_date = base_today + timedelta(days=offset)
            w = date_to_w(target_date)
            date_str = target_date.strftime("%Y-%m-%d")
            print(f"\n--日期 {date_str} w{w}--")
            for h in self.hour_blocks:
                print(f"  h{h:02d} ... ", end="", flush=True)
                html = self.fetch_page(w, h)
                if html:
                    before = len(self.programs)
                    self.parse_html(html, target_date)
                    add = len(self.programs) - before
                    print(f"OK +{add}")
                else:
                    print("FAIL")
        print(f"\n抓取完成，白名单过滤后频道:{len(self.channels)}，节目:{len(self.programs)}")

    def deduplicate(self):
        seen = set()
        new_progs = []
        for p in self.programs:
            key = (p["channel_id"], p["start"].strftime("%Y%m%d%H%M"))
            if key not in seen:
                seen.add(key)
                new_progs.append(p)
        self.programs = new_progs
        print(f"去重后节目数:{len(self.programs)}")

    def generate_xmltv(self):
        self.deduplicate()
        root = ET.Element("tv")
        root.set("generator-info-name", "jsbc-province-only")
        for cid, cname in sorted(self.channels.items()):
            ch_node = ET.SubElement(root, "channel")
            ch_node.set("id", cid)
            dn = ET.SubElement(ch_node, "display-name")
            dn.set("lang", "zh")
            dn.text = cname
        self.programs.sort(key=lambda x: (x["channel_id"], x["start"]))
        for prog in self.programs:
            if not prog["title"]:
                continue
            prg_node = ET.SubElement(root, "programme")
            prg_node.set("start", prog["start"].strftime("%Y%m%d%H%M%S") + " +0800")
            prg_node.set("stop", prog["stop"].strftime("%Y%m%d%H%M%S") + " +0800")
            prg_node.set("channel", prog["channel_id"])
            t_node = ET.SubElement(prg_node, "title")
            t_node.set("lang", "zh")
            t_node.text = prog["title"]
        raw_xml = ET.tostring(root, encoding="unicode")
        dom = minidom.parseString(raw_xml)
        pretty_bytes = dom.toprettyxml(indent="  ", encoding="utf-8")
        lines = [line for line in pretty_bytes.decode("utf-8").splitlines() if line.strip()]
        return "\n".join(lines)

    def save_gz_only(self):
        os.makedirs(OUTPUT_DIR, exist_ok=True)
        xml_text = self.generate_xmltv()
        gz_path = os.path.join(OUTPUT_DIR, "tvmao.xml.gz")
        with gzip.open(gz_path, "wt", encoding="utf-8") as f:
            f.write(xml_text)
        print(f"\n✅已输出仅压缩文件：{gz_path}")
        print(f"大小：{os.path.getsize(gz_path):,} bytes")


def main():
    cr = SingleSourceCrawler(SOURCE_PATH, SOURCE_NAME)
    cr.crawl()
    cr.save_gz_only()
    print("\n✅江苏省级台抓取结束（地市台全部丢弃）")

if __name__ == "__main__":
    main()