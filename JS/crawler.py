#!/usr/bin/env python3
# -*- coding: utf-8 -*-
import os
os.environ["PYTHONUTF8"] = "1"
import requests
from bs4 import BeautifulSoup
import re
import gzip
import json
from datetime import datetime, timedelta
import xml.etree.ElementTree as ET
from xml.dom import minidom
import time


class TvmaoEPG:
    def __init__(self, map_path, output_dir="."):
        self.map_path = map_path
        self.output_dir = output_dir
        self.base_domain = "https://www.tvmao.com"
        self.session = requests.Session()
        self.session.headers.update({
            'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/125.0.0.0 Safari/537.36',
            'Referer': 'https://www.tvmao.com/',
        })
        self.id_map = {}
        self.channels = {}
        self.programs = []
        self.load_mapping()

    def load_mapping(self):
        if os.path.exists(self.map_path):
            with open(self.map_path, "r", encoding="utf-8") as f:
                self.id_map = json.load(f)
            print(f"加载映射，一共 {len(self.id_map)} 个频道")
        else:
            raise FileNotFoundError("找不到 JS/allow.json")

    def fetch(self, path_w):
        url = f"{self.base_domain}/{path_w}.html"
        for i in range(3):
            try:
                if i > 0:
                    time.sleep(i * 2)
                r = self.session.get(url, timeout=30)
                r.raise_for_status()
                r.encoding = "utf-8"
                return r.text
            except Exception:
                continue
        return None

    def parse_one(self, path_key, new_tvgid):
        ch_name = None
        # w1 ~ w7
        for w in range(1, 8):
            path_w = f"{path_key}-w{w}"
            html = self.fetch(path_w)
            if not html:
                continue
            soup = BeautifulSoup(html, "lxml")
            # 提取频道名称，只取一次
            if ch_name is None:
                h1 = soup.select_one("h1")
                if h1:
                    ch_name = h1.get_text(strip=True)
                    self.channels[new_tvgid] = ch_name
            # 节目行
            rows = soup.select(".row.pd.clear")
            for row in rows:
                time_div = row.select_one(".time")
                title_div = row.select_one(".title")
                if not time_div or not title_div:
                    continue
                t_str = time_div.get_text(strip=True)
                p_name = title_div.get_text(strip=True)
                tm = re.match(r'(\d{1,2}):(\d{2})-(\d{1,2}):(\d{2})', t_str)
                if not tm:
                    continue
                sh, sm, eh, em = map(int, tm.groups())
                # 先拿到这个星期对应的基准日期
                today = datetime.now().replace(hour=0, minute=0, second=0, microsecond=0)
                base_w = today.weekday() + 1
                offset = w - base_w
                target_day = today + timedelta(days=offset)
                st = target_day.replace(hour=sh, minute=sm, second=0, microsecond=0)
                et = target_day.replace(hour=eh, minute=em, second=0, microsecond=0)
                if et < st:
                    et += timedelta(days=1)
                self.programs.append({"cid": new_tvgid, "title": p_name, "start": st, "stop": et})
            time.sleep(0.3)

    def crawl(self):
        for path_key, new_id in self.id_map.items():
            print(f"\n====抓取 {path_key} -> {new_id}====")
            self.parse_one(path_key, new_id)
        # 节目去重，和原来逻辑保持一致
        seen = set()
        newp = []
        for item in self.programs:
            key = (item["cid"], item["start"].strftime("%Y%m%d%H%M"))
            if key not in seen:
                seen.add(key)
                newp.append(item)
        self.programs = newp
        print(f"\n汇总：频道 {len(self.channels)}，节目 {len(self.programs)}")

    def save_gz_only(self):
        if not self.channels:
            print("无频道数据，跳过保存")
            return

        os.makedirs(self.output_dir, exist_ok=True)
        root = ET.Element("tv")
        for cid, cname in sorted(self.channels.items()):
            ch = ET.SubElement(root, "channel", {"id": cid})
            ET.SubElement(ch, "display-name").text = cname
        for prg in self.programs:
            programme = ET.SubElement(root, "programme", {
                "channel": prg["cid"],
                "start": prg["start"].strftime("%Y%m%d%H%M%S +0800"),
                "stop": prg["stop"].strftime("%Y%m%d%H%M%S +0800")
            })
            ET.SubElement(programme, "title").text = prg["title"]

        xml_str = ET.tostring(root, encoding="utf-8", xml_declaration=True).decode("utf-8")
        dom = minidom.parseString(xml_str)
        pretty_xml = dom.toprettyxml(indent="  ", encoding="utf-8").decode("utf-8")
        pretty_xml = "\n".join(line for line in pretty_xml.splitlines() if line.strip())

        gz_path = os.path.join(self.output_dir, "tvmao.xml.gz")
        with gzip.open(gz_path, "wt", encoding="utf-8") as f:
            f.write(pretty_xml)
        print(f"\n完成：频道 {len(self.channels)}，节目 {len(self.programs)}")
        print(f"输出完成：{gz_path}")


def main():
    crawler = TvmaoEPG(map_path="JS/allow.json", output_dir="JS")
    crawler.crawl()
    crawler.save_gz_only()


if __name__ == '__main__':
    main()