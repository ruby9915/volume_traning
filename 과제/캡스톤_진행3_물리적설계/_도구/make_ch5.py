"""5장(물리적 설계)을 HWPML 조각 문서로 만든다.

보고서 HWPML의 HEAD(글자·문단·테두리 모양)를 그대로 쓰고 본문만 5장으로 바꾼다. 모양 ID는 보고서에서
기준이 되는 문단(4장 제목, <표 46> 무결성 제약조건 등)을 찾아 그대로 따오므로, 넣은 뒤의 모양이 앞 장들과 같다.

usage: make_ch5.py <report.hml> <out.hml>
  <report.hml> : 4장까지 들어 있는 보고서를 ../../캡스톤_진행2_논리적설계/_도구/dump_hml.py 로 꺼낸 것
"""
import os
import re
import sys
import xml.dom.minidom
import xml.etree.ElementTree as ET

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import content as C  # noqa: E402

report, out_path = sys.argv[1:3]
src = open(report, encoding="utf-8").read()
decl = src[:src.index("<HWPML")]
hwpml_open = re.match(r"<HWPML[^>]*>", src[src.index("<HWPML"):]).group(0)
head = src[src.index("<HEAD"):src.index("</HEAD>") + len("</HEAD>")]
head = re.sub(r"<BINDATALIST.*?</BINDATALIST>", "", head, flags=re.S)  # 이 조각에는 그림이 없다

# ------------------------------------------------------------ 보고서에서 모양 ID 찾기
root = ET.fromstring(re.sub(r"^<\?xml[^>]*\?>", "", src))
paras = list(root.find("BODY").find("SECTION"))


def direct(p):
    return "".join((c.text or "") for t in p.findall("TEXT") for c in t.findall("CHAR"))


def find(pred):
    hits = [i for i, p in enumerate(paras) if pred(direct(p))]
    assert len(hits) == 1, hits
    return hits[0]


def shape(p):
    return p.get("ParaShape"), p.find("TEXT").get("CharShape")


PS_CHAPTER, CS_CHAPTER = shape(paras[find(lambda t: t == "4. 논리적 설계")])
PS_SECTION, CS_SECTION = shape(paras[find(lambda t: t == "(6) 무결성 제약조건 정의")])
PS_SUB, CS_SUB = shape(paras[find(lambda t: t == "1) 도메인 무결성 제약조건")])
i_cap = find(lambda t: t.startswith("<표 46>"))   # 4장 (6) 무결성 제약조건 — 캡션·표·여백 문단이 이어진다
PS_CAPTION, CS_BODY = shape(paras[i_cap])
PS_BODY, _ = shape(paras[i_cap - 1])
PS_TABLE, CS_CTRL = shape(paras[i_cap + 1])
PS_SPACER, CS_SPACER = shape(paras[i_cap + 2])
ref_table = paras[i_cap + 1].find(".//TABLE")
ref_rows = ref_table.findall("ROW")
BF_CELL = ref_table.get("BorderFill")
head_cell, body_no, body_text = ref_rows[0][0], ref_rows[1][0], ref_rows[1][1]
BF_HEAD = head_cell.get("BorderFill")
PS_CENTER, CS_HEAD = shape(head_cell.find(".//P"))
PS_LEFT, CS_CELL = shape(body_text.find(".//P"))
assert shape(body_no.find(".//P")) == (PS_CENTER, CS_CELL)
TABLE_W = 48000

_inst = [1600000000]
_z = [300]


def inst():
    _inst[0] += 7
    return _inst[0]


def esc(s):
    return s.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def text(s, cs):
    return f'<TEXT CharShape="{cs}"><CHAR>{esc(s)}</CHAR></TEXT>'


def p(inner, ps):
    return f'<P ParaShape="{ps}" Style="0">{inner}</P>'


def cell_p(s, ps, cs=None):
    return p((text(s, cs or CS_CELL) if s else "") + f'<TEXT CharShape="{CS_CTRL}"/>', ps)


def cell(col, row, width, paras_xml, border=None, colspan=1, rowspan=1):
    return (f'<CELL BorderFill="{border or BF_CELL}" ColAddr="{col}" ColSpan="{colspan}" Dirty="false" Editable="false" HasMargin="true" '
            f'Header="false" Height="{282 * rowspan}" Protect="false" RowAddr="{row}" RowSpan="{rowspan}" Width="{width}">'
            '<CELLMARGIN Bottom="75" Left="75" Right="75" Top="75"/>'
            '<PARALIST LineWrap="Break" LinkListID="0" LinkListIDNext="0" TextDirection="0" VertAlign="Center">'
            f"{paras_xml}</PARALIST></CELL>")


def th(col, row, width, label):
    return cell(col, row, width, cell_p(label, PS_CENTER, CS_HEAD), border=BF_HEAD)


def td(col, row, width, s, center=True, **kw):
    return cell(col, row, width, cell_p(s, PS_CENTER if center else PS_LEFT), **kw)


def table(rows, ncols):
    """rows: 행마다 셀 XML 목록.

    5장의 표는 모두 한 쪽에 들어가는 크기라 '글자처럼 취급'으로 둔다. 그러면 표가 문단의 한 줄이 되어
    쪽 끝에서 제목·캡션과 함께 다음 쪽으로 넘어간다(앞 장들처럼 띄워 두면 제목과 캡션만 앞 쪽에 남는다).
    줄 간격이 표 높이에 곱해지지 않도록 줄 간격 100%인 문단 모양을 쓴다.
    """
    _z[0] += 1
    return p(
        f'<TEXT CharShape="{CS_CTRL}"><TABLE BorderFill="{BF_CELL}" CellSpacing="0" ColCount="{ncols}" PageBreak="Table" '
        f'RepeatHeader="true" RowCount="{len(rows)}"><SHAPEOBJECT InstId="{inst()}" Lock="false" NumberingType="Table" '
        f'TextWrap="TopAndBottom" ZOrder="{_z[0]}"><SIZE Height="{len(rows) * 460}" HeightRelTo="Absolute" Protect="false" '
        f'Width="{TABLE_W}" WidthRelTo="Absolute"/><POSITION AffectLSpacing="false" AllowOverlap="false" FlowWithText="true" '
        'HoldAnchorAndSO="false" HorzAlign="Left" HorzOffset="0" HorzRelTo="Para" TreatAsChar="true" VertAlign="Top" '
        'VertOffset="0" VertRelTo="Para"/><OUTSIDEMARGIN Bottom="141" Left="141" Right="141" Top="141"/></SHAPEOBJECT>'
        '<INSIDEMARGIN Bottom="150" Left="150" Right="150" Top="150"/>'
        + "".join(f"<ROW>{''.join(r)}</ROW>" for r in rows) + "</TABLE><CHAR/></TEXT>", PS_SPACER)


def header_row(labels, widths):
    return [th(i, 0, w, label) for i, (label, w) in enumerate(zip(labels, widths))]


chapter = lambda s: p(text(s, CS_CHAPTER), PS_CHAPTER)   # noqa: E731
section = lambda s: p(text(s, CS_SECTION), PS_SECTION)   # noqa: E731
sub = lambda s: p(text(s, CS_SUB), PS_SUB)               # noqa: E731
body = lambda s: p(text(s, CS_BODY), PS_BODY)            # noqa: E731
caption = lambda s: p(text(s, CS_BODY), PS_CAPTION)      # noqa: E731
SPACER = p(text(" ", CS_SPACER), PS_SPACER)


def extra(c):
    """'기타' 열: 교수 예시와 같은 표기 — UNIQUE, DEFAULT(값), CHECK(조건), FK: 테이블(칼럼)."""
    parts = []
    if c["auto"]:
        parts.append("AUTO_INCREMENT")
    if c["unique"]:
        parts.append("UNIQUE" if c["unique"] is True else c["unique"])
    if c["default"]:
        parts.append(f"DEFAULT({c['default'][0]})")
    if c["check"]:
        parts.append(f"CHECK({c['check'][0]})")
    if c["fk"]:
        parts.append(f"FK: {c['fk']}")
    return ", ".join(parts)


# ------------------------------------------------------------ 본문
n = C.FIRST_TABLE
parts = [chapter("5. 물리적 설계"), body(C.INTRO), body(C.STRUCTURE)]

# (1) 내부 스키마 정의
W1 = [2400, 7300, 10300, 5600, 3000, 3300, 3300, 12800]
H1 = ["No", "속성", "칼럼 이름", "데이터타입", "크기", "NULL 허용", "키", "기타"]
parts += [section("(1) 내부 스키마 정의"), body(C.S1_TEXT), body(C.S1_TEXT_KEYS), body(C.S1_TEXT_DELETE)]
for k, t in enumerate(C.TABLES, start=1):
    title = f"{t['rel']}({t['table']}) 릴레이션"
    rows = [header_row(H1, W1)]
    cols = t["cols"]
    for r, c in enumerate(cols, start=1):
        note = extra(c)
        # 함수 기반 UNIQUE는 정해 둔 칼럼 행에, 테이블 수준 CHECK는 마지막 칼럼 행의 기타에 붙인다
        note = ", ".join([note] + [shown for _, shown, _, on in t.get("expr_unique", []) if on == c["name"]]).strip(", ")
        if r == len(cols):
            note = ", ".join([note] + [f"CHECK({shown})" for shown, _ in t.get("checks", [])]).strip(", ")
        rows.append([
            td(0, r, W1[0], str(r)), td(1, r, W1[1], c["attr"]), td(2, r, W1[2], c["name"]), td(3, r, W1[3], c["type"]),
            td(4, r, W1[4], c["size"]), td(5, r, W1[5], "N" if c["nn"] else ""), td(6, r, W1[6], c["key"]),
            td(7, r, W1[7], note, center=False),
        ])
    parts += [sub(f"{k}) {title}"), caption(f"<표 {n}> {title}의 내부 스키마"), table(rows, 8), SPACER]
    n += 1

# (2) 인덱스 정의
W2 = [6000, 7000, 7500, 7500, 9500, 6500, 4000]
rows = [header_row(["릴레이션명", "속성명", "테이블명", "칼럼명", "인덱스명", "데이터 타입", "정렬"], W2)]
r = 1
for rel, tbl, name, cols in C.INDEXES:
    span = len(cols)
    for j, (attr, colname, typ, order) in enumerate(cols):
        row = []
        if j == 0:
            row.append(td(0, r, W2[0], rel, rowspan=span))
        row.append(td(1, r, W2[1], attr))
        if j == 0:
            row.append(td(2, r, W2[2], tbl, rowspan=span))
        row.append(td(3, r, W2[3], colname))
        if j == 0:
            row.append(td(4, r, W2[4], name, rowspan=span))
        row += [td(5, r, W2[5], typ), td(6, r, W2[6], order)]
        rows.append(row)
        r += 1
parts += [section("(2) 인덱스 정의"), sub("1) 인덱스 정의서"), body(C.S2_TEXT_A),
          caption(f"<표 {n}> 헬스 운동 볼륨 기록·분석 시스템 DB의 인덱스 정의서"), table(rows, 7), SPACER]
n += 1

W3 = [9500, 17500, 16500, 4500]
rows = [header_row(["인덱스명", "분포도", "용도", "적정 여부"], W3)]
for r, (name, dist, use, verdict) in enumerate(C.INDEX_REVIEW, start=1):
    rows.append([td(0, r, W3[0], name), td(1, r, W3[1], dist, center=False), td(2, r, W3[2], use, center=False),
                 td(3, r, W3[3], verdict)])
parts += [sub("2) 인덱스 정의의 적정성 평가"), body(C.S2_TEXT_B),
          caption(f"<표 {n}> 헬스 운동 볼륨 기록·분석 시스템 DB의 인덱스 적정성 평가"), table(rows, 4), SPACER,
          body(C.S2_CLOSING)]
n += 1

# (3) 뷰 정의
W4 = [7000, 13500, 9500, 8500, 9500]
rows = [header_row(["뷰 이름", "용도", "기본 테이블", "칼럼", "데이터 타입"], W4)]
r = 1
for name, use, base, cols in C.VIEWS:
    span = len(cols)
    for j, (colname, typ) in enumerate(cols):
        row = []
        if j == 0:
            row += [td(0, r, W4[0], name, rowspan=span), td(1, r, W4[1], use, center=False, rowspan=span),
                    td(2, r, W4[2], base, rowspan=span)]
        row += [td(3, r, W4[3], colname), td(4, r, W4[4], typ)]
        rows.append(row)
        r += 1
parts += [section("(3) 뷰 정의"), body(C.S3_TEXT),
          caption(f"<표 {n}> 헬스 운동 볼륨 기록·분석 시스템 DB의 뷰 정의서"), table(rows, 5), SPACER]
assert n == C.T_VIEW, n

# 끼워 넣을 때 조각의 마지막 문단은 커서가 있던 문단("별첨")과 합쳐진다.
# 장 제목 모양의 빈 문단으로 끝내, 합쳐진 뒤에도 "별첨"이 원래 모양(쪽 나눔 포함)을 갖게 한다.
parts.append(p(f'<TEXT CharShape="{CS_CHAPTER}"/>', PS_CHAPTER))

doc = decl + hwpml_open + head + '<BODY><SECTION Id="0">' + "".join(parts) + "</SECTION></BODY><TAIL></TAIL></HWPML>"
xml.dom.minidom.parseString(re.sub(r"^<\?xml[^>]*\?>", "", doc).encode("utf-8"))  # 형식 오류면 여기서 멈춘다
open(out_path, "w", encoding="utf-8").write(doc)
print("fragment:", len(doc), "chars; paragraphs:", len(parts), "tables:", doc.count("<TABLE"),
      "| shapes: chapter", PS_CHAPTER, "section", PS_SECTION, "sub", PS_SUB, "body", PS_BODY, "caption", PS_CAPTION)
