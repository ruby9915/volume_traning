"""보고서(HWP) 사본의 '별첨' 앞에 새 장을 끼워 넣고 목차를 고쳐 새 HWP를 만든다.

새 숨김 한글 인스턴스에서만 작업하고, 문서는 문자열로 넣고 꺼낸다(열어 둔 한글 창·원본 파일은 건드리지 않는다).
넣을 위치('별첨' 문단)와 목차 표, 목차의 행 모양은 보고서에서 찾아 쓰므로 장이 늘어나도 그대로 쓸 수 있다.

usage: insert_chapter.py <src.hwp> <report.hml> <chapter.hml> <out_dir>
  <report.hml>  : <src.hwp> 를 dump_hml.py 로 꺼낸 것
  <chapter.hml> : make_ch5.py 가 만든 조각 (마지막 문단은 '별첨'과 합쳐질 빈 문단)
결과: <out_dir>/final.hwp, final.hml, page_NN.bmp(전체 쪽)

만드는 순서 (python 은 pywin32 가 있는 것, 이 PC에서는 anaconda3; <work> 는 임시 폴더의 절대 경로):
  1. python ../../캡스톤_진행2_논리적설계/_도구/dump_hml.py <src.hwp> <work>/report.hml
  2. python ddl.py check                                   (내부 스키마의 제약조건 시험)
  3. python make_ch5.py <work>/report.hml <work>/ch5.hml
  4. python insert_chapter.py <src.hwp> <work>/report.hml <work>/ch5.hml <work>/out
  5. python ../../캡스톤_진행2_논리적설계/_도구/to_pdf.py <work>/out/final.hwp <미리보기.pdf>
내용을 고칠 때는 content.py 만 고치고 2번부터 다시 한다.
"""
import base64
import copy
import os
import re
import sys
import xml.etree.ElementTree as ET

import pythoncom
import win32com.client

sys.stdout.reconfigure(encoding="utf-8")
src, report_hml, chapter_hml, out = sys.argv[1:5]
out = os.path.abspath(out)
os.makedirs(out, exist_ok=True)

# 표지 제목 (원본은 11주차 제출본). 원본 제목이 바뀌면 아래 assert 가 알려 준다.
OLD_TITLE, NEW_TITLE = "[11주차] 중간 보고서", "[12주차] 중간 보고서"


def parse(path):
    raw = open(path, encoding="utf-8").read()
    return raw, ET.fromstring(re.sub(r"^<\?xml[^>]*\?>", "", raw))


def direct(p):
    return "".join((c.text or "") for t in p.findall("TEXT") for c in t.findall("CHAR"))


def cell_text(cell):
    return "".join(c.text or "" for c in cell.iter("CHAR"))


report, root = parse(report_hml)
paras = list(root.find("BODY").find("SECTION"))

appendix_at = [i for i, p in enumerate(paras) if direct(p) == "별첨"]
assert len(appendix_at) == 1, appendix_at
INSERT_AT = appendix_at[0]
PS_CHAPTER = paras[INSERT_AT].get("ParaShape")

toc_at = [i for i, p in enumerate(paras)
          if p.find(".//TABLE") is not None and cell_text(p.find(".//TABLE").find("ROW")[0]) == "1. 주제 소개"]
assert len(toc_at) == 1, toc_at
TOC_PARA = toc_at[0]
toc_table = paras[TOC_PARA].find(".//TABLE")
toc_rows = toc_table.findall("ROW")
chapter_row_shape = toc_rows[0][0].find(".//P").get("ParaShape")
toc = [(cell_text(r[0]), cell_text(r[1]), r[0].find(".//P").get("ParaShape") == chapter_row_shape) for r in toc_rows]
chapter_row = next(r for r, e in zip(toc_rows, toc) if e[2])
section_row = next(r for r, e in zip(toc_rows, toc) if not e[2])
toc_appendix = next(i for i, e in enumerate(toc) if e[0] == "별첨")

# 본문에서 절 제목이 쓰는 문단 모양: 목차의 절 제목들을 본문에서 찾아 그 모양을 모은다(1장과 뒤 장의 모양이 다르다)
section_titles = {t.strip() for t, _, is_chapter in toc[:toc_appendix] if not is_chapter}
PS_SECTIONS = {p.get("ParaShape") for p in paras[:INSERT_AT] if direct(p) in section_titles}

frag, frag_root = parse(chapter_hml)
frag_paras = list(frag_root.find("BODY").find("SECTION"))
ADDED = len(frag_paras) - 1          # 마지막 빈 문단은 '별첨' 문단과 합쳐진다
new_heads = [(i, direct(p), p.get("ParaShape") == PS_CHAPTER) for i, p in enumerate(frag_paras)
             if p.get("ParaShape") in PS_SECTIONS | {PS_CHAPTER} and direct(p)]
assert new_heads and new_heads[0][2] and len(new_heads) > 1, new_heads[:2]

# 별첨 쪽 항목이 가리키는 본문 문단 (목차 순서대로)
appendix = []
cursor = INSERT_AT
for title, _, is_chapter in toc[toc_appendix:]:
    cursor = next(i for i in range(cursor, len(paras)) if direct(paras[i]) == title.strip())
    appendix.append((cursor, title, is_chapter))


def toc_fragment(entries):
    """entries: [(제목, 쪽, 장 여부)] → 목차 표 하나만 든 HWPML 문서. 행은 기존 목차의 행을 복사해 글자만 바꾼다."""
    table = copy.deepcopy(toc_table)
    for r in table.findall("ROW"):
        table.remove(r)
    for n, (title, page, is_chapter) in enumerate(entries):
        row = copy.deepcopy(chapter_row if is_chapter else section_row)
        for cell, value in zip(row.findall("CELL"), (title, str(page))):
            cell.set("RowAddr", str(n))
            chars = list(cell.iter("CHAR"))
            chars[0].text = value
            for extra in chars[1:]:
                extra.text = ""
        table.append(row)
    table.set("RowCount", str(len(entries)))
    size = table.find("SHAPEOBJECT").find("SIZE")
    size.set("Height", str(int(int(size.get("Height")) * len(entries) / len(toc_rows))))
    holder = paras[TOC_PARA]
    para = (f'<P ParaShape="{holder.get("ParaShape")}" Style="0"><TEXT CharShape="{holder.find("TEXT").get("CharShape")}">'
            + ET.tostring(table, encoding="unicode") + "<CHAR/></TEXT></P>")
    head = report[report.index("<HEAD"):report.index("</HEAD>") + len("</HEAD>")]
    head = re.sub(r"<BINDATALIST.*?</BINDATALIST>", "", head, flags=re.S)
    decl = report[:report.index("<HWPML")]
    opening = re.match(r"<HWPML[^>]*>", report[report.index("<HWPML"):]).group(0)
    # 문단 하나짜리 조각이라, 넣으면 커서가 있는 (비워 둔) 목차 문단 안에 표만 들어간다
    return decl + opening + head + '<BODY><SECTION Id="0">' + para + "</SECTION></BODY><TAIL></TAIL></HWPML>"


pythoncom.CoInitialize()
hwp = win32com.client.DispatchEx("HWPFrame.HwpObject")
try:
    hwp.SetMessageBoxMode(0x00010000 | 0x00001000 | 0x00000001 | 0x00000010)   # 숨김 인스턴스가 대화상자에서 멈추지 않게
    assert hwp.SetTextFile(base64.b64encode(open(src, "rb").read()).decode("ascii"), "HWP", ""), "load failed"
    print("loaded, pages:", hwp.PageCount, "| insert before paragraph", INSERT_AT, "| toc paragraph", TOC_PARA, flush=True)

    def page_of(para):
        hwp.SetPos(0, para, 0)
        return hwp.KeyIndicator()[3]

    assert page_of(INSERT_AT) == int(toc[toc_appendix][1]), (page_of(INSERT_AT), toc[toc_appendix])  # 목차의 '별첨' 쪽과 같은지

    # 0) 표지 제목 바꾸기 (표지 한 문단이라 쪽 나눔에 영향 없음. 결과는 아래 final.hml 검사로 확인)
    assert report.count(f"<CHAR>{OLD_TITLE}</CHAR>") == 1, "원본 표지 제목이 다름"
    fr = hwp.HParameterSet.HFindReplace
    hwp.HAction.GetDefault("AllReplace", fr.HSet)
    fr.FindString, fr.ReplaceString = OLD_TITLE, NEW_TITLE
    fr.IgnoreMessage = 1
    fr.Direction = hwp.FindDir("AllDoc")
    hwp.HAction.Execute("AllReplace", fr.HSet)
    assert page_of(INSERT_AT) == int(toc[toc_appendix][1]), "표지 제목을 바꾼 뒤 쪽이 달라짐"

    # 1) 새 장 삽입
    hwp.SetPos(0, INSERT_AT, 0)
    assert hwp.SetTextFile(frag, "HWPML2X", "insertfile"), "chapter insert failed"
    print("chapter inserted, pages:", hwp.PageCount, flush=True)

    def measure():
        new = [(t if c else "     " + t, page_of(INSERT_AT + i), c) for i, t, c in new_heads]
        app = [(t, page_of(i + ADDED), c) for i, t, c in appendix]
        return new, app

    new_entries, app_entries = measure()
    entries = [(t, p, c) for t, p, c in toc[:toc_appendix]] + new_entries + app_entries

    # 2) 목차 표 교체: 목차 문단에 붙은 옛 표(컨트롤)만 지우고, 비워진 그 문단에 새 표를 넣는다
    ctrl, old = hwp.HeadCtrl, None
    while ctrl is not None:
        if ctrl.CtrlID == "tbl":
            anchor = ctrl.GetAnchorPos(0)
            if anchor.Item("List") == 0 and anchor.Item("Para") == TOC_PARA:
                old = ctrl
                break
        ctrl = ctrl.Next
    assert old is not None, "목차 표를 찾지 못함"
    assert hwp.DeleteCtrl(old), "목차 표 삭제 실패"
    hwp.SetPos(0, TOC_PARA, 0)
    assert hwp.SetTextFile(toc_fragment(entries), "HWPML2X", "insertfile"), "toc insert failed"
    print("toc replaced, pages:", hwp.PageCount, flush=True)

    assert measure() == (new_entries, app_entries), "목차를 바꾼 뒤 쪽 번호가 달라짐"
    for t, p, c in entries:
        print(("" if c else "  ") + t.strip(), p)

    final_hml = hwp.GetTextFile("HWPML2X", "")
    body_xml = final_hml[final_hml.index("<BODY"):]
    assert f"<CHAR>{NEW_TITLE}</CHAR>" in body_xml and OLD_TITLE not in body_xml, "표지 제목이 바뀌지 않음"
    open(os.path.join(out, "final.hml"), "w", encoding="utf-8").write(final_hml)
    data = base64.b64decode(hwp.GetTextFile("HWP", ""))
    open(os.path.join(out, "final.hwp"), "wb").write(data)
    print("final.hwp:", len(data), "bytes", flush=True)
    for pg in range(1, hwp.PageCount + 1):
        if not hwp.CreatePageImage(os.path.join(out, f"page_{pg:02d}.bmp"), pg - 1, 110, 24, "bmp"):
            print("image failed", pg)
finally:
    hwp.Clear(1)
    hwp.Quit()
print("done")
