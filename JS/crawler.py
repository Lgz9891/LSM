#!/usr/bin/env python3
# -*- coding: utf-8 -*-
import os
os.environ["PYTHONUTF8"] = "1"
import requests
from bs4 import BeautifulSoup
import re
import gzip
from datetime import datetime, timedelta
import xml.etree.ElementTree as ET
from xml.dom import minidom
import time


class TvmaoEPG:
    def __init__(self, province_list, output_dir="."):
        self.province_list = province_list
        self.output_dir = output_dir
        self.base_url = "https://www.tvmao.com/program/duration"
        self.session = requests.Session()
        self.session.headers.update({
            'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/125.0.0.0 Safari/537.36',
            'Referer': 'https://www.tvmao.com/',
        })
        self.hour_blocks = list(range(0, 24, 2))
        self.channels = {}
        self.programs = []

    def detect_w(self, pid):
        url = f"{self.base_url}/{pid}"
        try:
            resp = self.session.get(url, timeout=30, allow_redirects=True)
            resp.raise_for_status()
            m = re.search(r'w(\d)-h(\d+)', resp.url)
            if m:
                w = int(m.group(1))
                today = datetime.now().replace(hour=0, minute=0, second=0, microsecond=0)
                return w, today
            soup = BeautifulSoup(resp.text, "lxml")
            link = soup.find("a", href=re.compile(r'w\d-h\d+'))
            if link:
                m = re.search(r'w(\d)', link["href"])
                if m:
                    w = int(m.group(1))
                    today = datetime.now().replace(hour=0, minute=0, second=0, microsecond=0)
                    return w, today
        except Exception:
            pass
        today = datetime.now().replace(hour=0, minute=0, second=0, microsecond=0)
        w = today.weekday() + 1
        return w, today

    def get_w_date(self, base_w, base_date, offset):
        w = base_w + offset
        day = base_date + timedelta(days=offset)
        if w < 1:
            w += 7
        elif w > 7:
            w -= 7
        return w, day

    def fetch(self, pid, w, h):
        url = f"{self.base_url}/{pid}/w{w}-h{h}.html"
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

    def parse(self, html, target_date):
        soup = BeautifulSoup(html, "lxml")
        for table in soup.find_all("table", class_="timetable"):
            for row in table.find_all("tr"):
                tdchn = row.find("td", class_="tdchn")
                if not tdchn:
                    continue
                a = tdchn.find("a", class_="black_link")
                if not a:
                    continue
                href = a.get("href", "")
                cname = a.get_text(strip=True)
                m = re.search(r'/program[^/]*/([^-]+)-w\d+\.html', href)
                cid = m.group(1) if m else cname
                if cid not in self.channels:
                    self.channels[cid] = cname

                for tdpro in row.find_all("td", class_="tdpro"):
                    title_div = tdpro.find("div", class_="font14")
                    if not title_div:
                        continue
                    title_a = title_div.find("a")
                    if title_a:
                        title = title_a.get("title", "").strip() or title_a.get_text(strip=True)
                    else:
                        title = title_div.get_text(strip=True)
                    time_div = tdpro.find("div", class_="font13")
                    if not time_div:
                        continue
                    tm = re.match(r'(\d{1,2}):(\d{2})-(\d{1,2}):(\d{2})', time_div.get_text(strip=True))
                    if not tm:
                        continue
                    sh, sm, eh, em = map(int, tm.groups())
                    st = target_date.replace(hour=sh, minute=sm, second=0, microsecond=0)
                    et = target_date.replace(hour=eh, minute=em, second=0, microsecond=0)
                    if et < st:
                        et += timedelta(days=1)
                    self.programs.append({"cid": cid, "title": title, "start": st, "stop": et})

    def crawl(self):
        for p in self.province_list:
            pid, pname = p["id"], p["name"]
            print(f"\n====抓取 {pname} {pid}====")
            base_w, base_day = self.detect_w(pid)
            # -1昨天，0今天，1明天，2后天
            for off in [-1, 0, 1, 2]:
                w, d = self.get_w_date(base_w, base_day, off)
                print(f"-- {d.strftime('%Y-%m-%d')} w{w}")
                for h in self.hour_blocks:
                    html = self.fetch(pid, w, h)
                    if html:
                        bef = len(self.programs)
                        self.parse(html, d)
                        print(f"h{h:02d} +{len(self.programs)-bef}")
                    else:
                        print(f"h{h:02d} fail")
                    time.sleep(0.3)
        # 去重
        seen = set()
        newp = []
        for item in self.programs:
            key = (item["cid"], item["start"].strftime("%Y%m%d%H%M"))
            if key not in seen:
                seen.add(key)
                newp.append(item)
        self.programs = newp
        print(f"\n汇总：频道 {len(self.channels)}，节目 {len(self.programs)}")

    def save_xmlgz(self):
        if not self.channels:
            print("无频道数据")
            return
        os.makedirs(self.output_dir, exist_ok=True)
        root = ET.Element("tv")
        for cid, cname in sorted(self.channels.items()):
            ch = ET.SubElement(root, "channel", {"id": cid})
            ET.SubElement(ch, "display-name", {"lang": "zh"}).text = cname
        self.programs.sort(key=lambda x: (x["cid"], x["start"]))
        for prg in self.programs:
            if not prg["title"]:
                continue
            ET.SubElement(root, "programme", {
                "channel": prg["cid"],
                "start": prg["start"].strftime("%Y%m%d%H%M%S") + " +0800",
                "stop": prg["stop"].strftime("%Y%m%d%H%M%S") + " +0800"
            }).append(ET.SubElement(ET.Element("title"), {"lang": "zh"}))
            root[-1][0].text = prg["title"]

        xml_str = ET.tostring(root, encoding='unicode')
        dom = minidom.parseString(xml_str)
        pretty_xml = dom.toprettyxml(indent='  ', encoding='utf-8')
        lines = [line for line in pretty_xml.decode('utf-8').split('\n') if line.strip()]
        pretty_xml = "\n".join(lines)

        xml_path = os.path.join(self.output_dir, "tvmao.xml")
        with open(xml_path, "w", encoding="utf-8") as f:
            f.write(pretty_xml)
        gz_path = os.path.join(self.output_dir, "tvmao.xml.gz")
        with gzip.open(gz_path, "wt", encoding="utf-8") as f:
            f.write(pretty_xml)
        print(f"\n输出：\n{xml_path}\n{gz_path}")


def main():
    # 直接写省份在这里，不需要json
    province_list = [
        {"id": "320000", "name": "江苏"}
    ]
    crawler = TvmaoEPG(province_list, output_dir=".")
    crawler.crawl()
    crawler.save_xmlgz()


if __name__ == '__main__':
    main()