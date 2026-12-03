import requests
from lxml import etree

# =========在这里填你epg.pw的channel_id=========
CHANNEL_IDS = ["10805"]
OUTPUT = "epg.xml"
# ============================================

tv_root = etree.Element("tv", attrib={
    "generator-info-name": "epg.pw",
    "source-info-name": "epg.pw"
})
headers = {"User-Agent":"Mozilla/5.0"}

for cid in CHANNEL_IDS:
    url = f"https://epg.pw/api/epg.xml?channel_id={cid}"
    try:
        r = requests.get(url, headers=headers, timeout=20)
        r.raise_for_status()
        xml = etree.fromstring(r.content)
        # 合并channel节点
        for ch in xml.xpath("./channel"):
            tv_root.append(ch)
        # 合并节目programme节点
        for prog in xml.xpath("./programme"):
            tv_root.append(prog)
    except Exception as e:
        print(f"cid {cid} 拉取失败：{e}")

# 写出最终epg.xml
tree = etree.ElementTree(tv_root)
tree.write(OUTPUT, encoding="utf-8", xml_declaration=True)
print("生成完成："+OUTPUT)