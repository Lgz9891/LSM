# ====== 新增 heiptv.xml ======
try:
    print(f"\n拉取外部源：http://epg.mb6.top/heiptv.xml")
    resp = requests.get("http://epg.mb6.top/heiptv.xml", headers=headers, timeout=90)
    resp.raise_for_status()
    raw_str = resp.content.decode("utf-8", errors="replace")
    clean_str = clean_xml_illegal_chars(raw_str)
    xml = etree.fromstring(clean_str.encode("utf-8"))
    for ch in xml.xpath("./channel"):
        ch = copy.deepcopy(ch)
        remove_icons(ch)
        old_id = ch.get("id")
        if old_id not in ID_MAP:
            continue
        ch.set("id", ID_MAP[old_id])
        channel_list.append(ch)
    for prog in xml.xpath("./programme"):
        prog = copy.deepcopy(prog)
        remove_icons(prog)
        old_ch_id = prog.get("channel")
        if old_ch_id not in ID_MAP:
            continue
        prog.set("channel", ID_MAP[old_ch_id])

        start = prog.get("start")
        stop = prog.get("stop")

        st = parse_epg_time(start)
        et = parse_epg_time(stop)
        keep = False
        if et is not None:
            if et > yesterday_start_bj:
                keep = True
        elif st is not None:
            if st > yesterday_start_bj:
                keep = True

        if keep:
            programme_list.append(prog)
    print("✅ heiptv 外部源完成")
except Exception as err:
    print(f"⚠️ heiptv 源拉取失败：{err}")

# ====== 新增 kuke31 xmlgz ======
try:
    URL_KUKE = "https://github.com/kuke31/xmlgz"
    print(f"\n拉取外部源：{URL_KUKE}")
    resp = requests.get(URL_KUKE, headers=headers, timeout=90)
    resp.raise_for_status()
    raw_gz = gzip.decompress(resp.content)
    raw_str = raw_gz.decode("utf-8", errors="replace")
    clean_str = clean_xml_illegal_chars(raw_str)
    xml = etree.fromstring(clean_str.encode("utf-8"))
    for ch in xml.xpath("./channel"):
        ch = copy.deepcopy(ch)
        remove_icons(ch)
        old_id = ch.get("id")
        if old_id not in ID_MAP:
            continue
        ch.set("id", ID_MAP[old_id])
        channel_list.append(ch)
    for prog in xml.xpath("./programme"):
        prog = copy.deepcopy(prog)
        remove_icons(prog)
        old_ch_id = prog.get("channel")
        if old_ch_id not in ID_MAP:
            continue
        prog.set("channel", ID_MAP[old_ch_id])

        start = prog.get("start")
        stop = prog.get("stop")

        st = parse_epg_time(start)
        et = parse_epg_time(stop)
        keep = False
        if et is not None:
            if et > yesterday_start_bj:
                keep = True
        elif st is not None:
            if st > yesterday_start_bj:
                keep = True

        if keep:
            programme_list.append(prog)
    print("✅ kuke31 xmlgz 外部源完成")
except Exception as err:
    print(f"⚠️ kuke31 源拉取失败：{err}")