import os
os.environ["PYTHONUTF8"] = "1"

import requests
import gzip
from io import BytesIO
from lxml import etree
import re
from datetime import timedelta, timezone
from dateutil.parser import parse

def clean_xml_illegal_chars(raw_text):
    illegal_re = re.compile(r'[\x00-\x08\x0b\x0c\x0e-\x1f\u2011]')
    return illegal_re.sub('', raw_text)

def to_cst_time(time_str):
    # 只给日本源使用：UTC+9 → 转为 UTC+8
    dt = parse(time_str)
    cst_tz = timezone(timedelta(hours=8))
    cst = dt.astimezone(cst_tz)
    return cst.strftime("%Y%m%d%H%M%S +0800")

# =========配置=========
REGIONS = ["HK","TW","JP"]
EXTERN_JP_GZ_URL = "https://svenouu.github.io/jp-epg/epg-merged.xml.gz"
OUTPUT_XML = "epg.xml"
OUTPUT_GZ = "epg.xml.gz"
# ======================

tv_root = etree.Element("tv", attrib={
    "generator-info-name": "ku9epg merge",
    "source-info-name": "epg.pw + svenouu jp-epg"
})
headers = {"User-Agent":"Mozilla/5.0"}

# ①拉取 epg.pw 的 HK TW JP
for r in REGIONS:
    url = f"https://epg.pw/xmltv/epg_{r}.xml.gz"
    try:
        print(f"拉取 epg.pw -> {r}")
        rq = requests.get(url, headers=headers, timeout=60)
        rq.raise_for_status()
        raw_gz = gzip.decompress(rq.content)
        raw_str = raw_gz.decode("utf-8", errors="replace")
        clean_str = clean_xml_illegal_chars(raw_str)
        clean_bytes = clean_str.encode("utf-8")
        xml = etree.fromstring(clean_bytes)

        for ch in xml.xpath("./channel"):
            tv_root.append(ch)
        for prog in xml.xpath("./programme"):
            s = prog.get("start")
            e = prog.get("stop")
            if r in ["HK","TW"]:
                # 港台：原始时间已经是本地+8，直接加后缀，不解析转换！
                if s: prog.set("start", s + " +0800")
                if e: prog.set("stop", e + " +0800")
            else:
                # JP 才走时区转换
                if s: prog.set("start", to_cst_time(s))
                if e: prog.set("stop", to_cst_time(e))
        print(f"✅ epg.pw {r} 完成")
    except Exception as e:
        print(f"❌ epg.pw {r} 失败：{e}")

# ②拉取外部 svenouu 日本完整EPG（日本UTC+9，正常转换）
try:
    print(f"\n拉取外部源：{EXTERN_JP_GZ_URL}")
    rq_ext = requests.get(EXTERN_JP_GZ_URL, headers=headers, timeout=90)
    rq_ext.raise_for_status()
    ext_decmp = gzip.decompress(rq_ext.content)
    ext_str = ext_decmp.decode("utf-8", errors="replace")
    ext_clean = clean_xml_illegal_chars(ext_str)
    ext_xml = etree.fromstring(ext_clean.encode("utf-8"))

    for ch in ext_xml.xpath("./channel"):
        tv_root.append(ch)
    for prog in ext_xml.xpath("./programme"):
        s = prog.get("start")
        e = prog.get("stop")
        if s: prog.set("start", to_cst_time(s))
        if e: prog.set("stop", to_cst_time(e))
    print("✅ 外部日本EPG合并完成")
except Exception as e:
    print(f"⚠️外部日本源拉取失败，继续运行，仅保留epg.pw数据：{e}")


# 输出双文件 xml + gz
tree = etree.ElementTree(tv_root)
buf = BytesIO()
tree.write(buf, encoding="utf-8", xml_declaration=True)
buf.seek(0)
xml_data = buf.read()

with open(OUTPUT_XML, "wb") as f:
    f.write(xml_data)

with gzip.open(OUTPUT_GZ, "wb") as f:
    f.write(xml_data)

print(f"\n🎉全部完成 -> {OUTPUT_XML} / {OUTPUT_GZ}")