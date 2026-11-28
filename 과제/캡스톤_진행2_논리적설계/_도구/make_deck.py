"""11주차 발표자료: 캡스톤(3) 요약 덱(과제/캡스톤.pptx)에 논리적 설계 슬라이드 7장을 덧붙인다.

PowerPoint(COM)로 기존 슬라이드를 복제해 제목·캡션·쪽번호·표 모양을 그대로 쓰고, 내용은 content.py 에서 읽는다.
원본 덱은 건드리지 않고 사본을 만든다.

usage: make_deck.py <src.pptx> <out.pptx> <fdd2.png> [<png_dir>]
  <png_dir> 를 주면 표지와 새 슬라이드를 PNG로 내보낸다(모양 확인용).
"""
import os
import re
import shutil
import sys
import zipfile

import pythoncom
import win32com.client

sys.stdout.reconfigure(encoding="utf-8")
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import content as C  # noqa: E402

src, out, fdd_png = (os.path.abspath(a) for a in sys.argv[1:4])
png_dir = os.path.abspath(sys.argv[4]) if len(sys.argv) > 4 else None


def bgr(h):  # COM 의 RGB 는 0xBBGGRR
    return int(h[0:2], 16) + int(h[2:4], 16) * 256 + int(h[4:6], 16) * 65536


NAVY, TEXT, GRAY, LIGHT, ACCENT, WHITE = map(bgr, ["1F3864", "172638", "5E6C7C", "F2F5F9", "365F91", "FFFFFF"])
FONT = "Apple SD Gothic Neo"   # 기존 덱과 같은 글꼴
X0, W0 = 44, 993               # 본문 영역 (기존 슬라이드의 제목·표와 같은 좌우 여백)


def schema_text(s, keep_fk=True):
    """'세트([[세트ID]], 순번, ...)' → (표시 문자열, 밑줄 구간[(시작0, 길이)])."""
    if not keep_fk:
        s = s.replace("(FK)", "")
    text, spans = "", []
    for i, part in enumerate(re.split(r"\[\[(.*?)\]\]", s)):
        if i % 2:
            spans.append((len(text), len(part)))
        text += part
    return text, spans


pythoncom.CoInitialize()
shutil.copyfile(src, out)
pp = win32com.client.DispatchEx("PowerPoint.Application")
pres = pp.Presentations.Open(out, False, False, False)
try:
    n_orig = pres.Slides.Count
    assert n_orig == 17, n_orig

    # ------------------------------------------------------------ 표지
    cover = pres.Slides(1)
    cover.Shapes("capstone").TextFrame.TextRange.Text = "[11주차]"
    cover.Shapes("cover-subtitle").TextFrame.TextRange.Text = "DB 설계 프로젝트 진행 사항\r논리적 설계: 릴레이션 도출과 정규화"

    # ------------------------------------------------------------ 도우미
    def dup(src_idx):
        pres.Slides(src_idx).Duplicate().MoveTo(pres.Slides.Count)
        return pres.Slides(pres.Slides.Count)

    def keep_only(slide, names):
        for i in range(slide.Shapes.Count, 0, -1):
            if slide.Shapes(i).Name not in names:
                slide.Shapes(i).Delete()

    def head(slide, title, subtitle):
        slide.Shapes("title").TextFrame.TextRange.Text = title
        slide.Shapes("subtitle").TextFrame.TextRange.Text = subtitle
        slide.Shapes("page").TextFrame.TextRange.Text = f"{slide.SlideIndex:02d}"

    def tb(slide, x, y, w, h, text, size, color=TEXT, bold=False, name=None, bullets=False, space_after=0, anchor=1):
        s = slide.Shapes.AddTextbox(1, x, y, w, h)
        tf = s.TextFrame
        tf.WordWrap = True
        tf.AutoSize = 0
        s.Top, s.Height = y, h    # 새 텍스트 상자는 만들 때 한 줄 높이로 줄어든다 — 원래 높이로 되돌림
        tr = tf.TextRange
        tr.Text = text
        tr.Font.Name = FONT
        tr.Font.NameFarEast = FONT
        tr.Font.Size = size
        tr.Font.Bold = bold
        tr.Font.Color.RGB = color
        tr.ParagraphFormat.Alignment = 1
        tf.VerticalAnchor = anchor
        if bullets:
            tr.ParagraphFormat.Bullet.Visible = True
            tr.ParagraphFormat.Bullet.Character = 8226
        if space_after:
            tr.ParagraphFormat.SpaceAfter = space_after
        if name:
            s.Name = name
        return s

    def card(slide, x, y, w, h, fill, name):
        s = slide.Shapes.AddShape(5, x, y, w, h)   # 둥근 사각형
        s.Fill.ForeColor.RGB = fill
        s.Line.Visible = 0
        s.Shadow.Visible = 0
        s.Name = name
        try:
            s.Adjustments.SetItem(1, 0.05)
        except Exception:
            pass
        return s

    def resize_table(tbl, n_rows, widths):
        while tbl.Rows.Count > n_rows:
            tbl.Rows(tbl.Rows.Count).Delete()
        while tbl.Columns.Count > len(widths):
            tbl.Columns(tbl.Columns.Count).Delete()
        for i, w in enumerate(widths, start=1):
            tbl.Columns(i).Width = w

    def cell(tbl, r, c, text, spans=(), bold=None, color=None):
        tr = tbl.Cell(r, c).Shape.TextFrame.TextRange
        tr.Text = text
        tr.Font.Underline = False
        for start, length in spans:
            tr.Characters(start + 1, length).Font.Underline = True
        if bold is not None:
            tr.Font.Bold = bold
        if color is not None:
            tr.Font.Color.RGB = color

    def shrink_rows(tbl, body=10):
        for r in range(1, tbl.Rows.Count + 1):
            tbl.Rows(r).Height = 10 if r == 1 else body   # 내용이 더 길면 PowerPoint가 알아서 늘린다

    # ------------------------------------------------------------ 18 릴레이션 도출 흐름
    s = dup(13)
    keep_only(s, {"title", "subtitle", "page"})
    head(s, "릴레이션 도출 흐름", "<표 39>~<표 41> 개체·관계 릴레이션 25개를 단순화하고 정규화를 점검해 16개로 확정")
    steps = [
        ("10", "개체 릴레이션", "개체 8개를 릴레이션으로 바꾸고, 다중값 속성 2개(변형태그, 별칭)는 따로 분리"),
        ("+15", "관계 릴레이션", "관계 16개 중 식별 관계(기록한다)는 약한 개체의 외래키로 이미 표현되어 제외"),
        ("−9", "1:N 단순화", "1:N 관계 9개를 N측 개체의 외래키로 옮김. 부분 참여 4개는 널 허용"),
        ("16", "최종 릴레이션", "정규화 점검 결과 모두 BCNF. 분해한 릴레이션 없음"),
    ]
    cw, gap, cy, ch = 210, 51, 140, 215
    for i, (num, label, detail) in enumerate(steps):
        x = X0 + i * (cw + gap)
        last = i == len(steps) - 1
        card(s, x, cy, cw, ch, NAVY if last else LIGHT, f"step{i}")
        fg, sub = (WHITE, WHITE) if last else (NAVY, GRAY)
        tb(s, x + 12, cy + 14, cw - 24, 60, num, 40, fg, True, f"stepnum{i}")
        tb(s, x + 12, cy + 80, cw - 24, 32, label, 19.5, WHITE if last else TEXT, True, f"steplabel{i}")
        tb(s, x + 12, cy + 118, cw - 24, ch - 126, detail, 15, sub, False, f"stepdetail{i}")
        if not last:
            a = s.Shapes.AddShape(33, x + cw + 12, cy + ch / 2 - 12, gap - 24, 24)   # 오른쪽 화살표
            a.Fill.ForeColor.RGB = ACCENT
            a.Line.Visible = 0
            a.Shadow.Visible = 0
            a.Name = f"arrow{i}"
    tb(s, X0, 395, W0, 34, "유지한 관계 릴레이션 6개 (M:N)", 21, NAVY, True, "mn-head")
    tb(s, X0, 433, W0, 32, "보조근육 · 즐겨찾기 · 내머신 · 헬스장머신 · 이용헬스장 · 친구관계", 18, TEXT, False, "mn-list")
    tb(s, X0, 469, W0, 28, "각각 양쪽 개체의 기본키를 묶은 복합키를 기본키로 갖는다.", 16.5, GRAY, False, "mn-note")

    # ------------------------------------------------------------ 19 관계 릴레이션과 단순화
    s = dup(14)
    keep_only(s, {"title", "subtitle", "page", "Table 4"})
    head(s, "관계 릴레이션과 단순화", "<표 40>·<표 41> 관계 15개를 릴레이션으로 바꾸고 1:N 9개는 N측 외래키로 단순화 (밑줄은 기본키)")
    kind = {1: "1:N 필수", 2: "1:N 필수", 3: "1:N 필수", 4: "1:N 필수", 5: "1:N 선택", 6: "1:N 필수", 7: "M:N", 8: "M:N",
            9: "1:N 선택", 10: "1:N 선택", 11: "M:N", 12: "M:N", 13: "M:N", 14: "M:N", 16: "1:N 선택"}
    into = {1: "운동_세션.사용자ID", 2: "세트.세션ID", 3: "세트.종목ID", 4: "세트.타겟부위ID", 5: "근육_부위.상위부위ID",
            6: "종목.기본타겟부위ID", 9: "종목.소유사용자ID", 10: "세트.머신ID", 16: "머신.참고타겟부위ID"}
    tbl = s.Shapes("Table 4").Table
    rels = C.RELATIONSHIP_RELATIONS
    resize_table(tbl, len(rels) + 1, [39, 112, 92, 440, 325])
    for c, h in enumerate(["No", "관계", "유형·참여", "관계 릴레이션", "단순화 결과"], start=1):
        cell(tbl, 1, c, h)
    for r, (no, name, sch, _memo) in enumerate(rels, start=2):
        text, spans = schema_text(sch, keep_fk=False)
        if len(text) > 40:   # 친구관계처럼 긴 스키마는 앞부분만
            text = text[:text.index(",", text.index(",", spans[-1][0] + spans[-1][1]) + 1)] + ", …)"
        cell(tbl, r, 1, str(no))
        cell(tbl, r, 2, name)
        cell(tbl, r, 3, kind[no])
        cell(tbl, r, 4, text, spans)
        if no in into:
            optional = kind[no].endswith("선택")
            cell(tbl, r, 5, f"→ {into[no]}" + (" (널 허용)" if optional else ""),
                 bold=optional, color=ACCENT if optional else TEXT)
        else:
            cell(tbl, r, 5, "연관 릴레이션으로 유지", color=GRAY)
    shrink_rows(tbl, 27)

    # ------------------------------------------------------------ 20 부분 참여도 외래키로
    s = dup(13)
    keep_only(s, {"title", "subtitle", "page"})
    head(s, "부분 참여 1:N도 외래키로 단순화",
         "<표 41> 세분된다(5) · 만든다(9) · 사용된다(10) · 참고 타겟이다(16)의 처리")
    colw = (W0 - 37) / 2
    left = [
        "PR은 종목·머신 조합으로 판정하므로 세트를 조회할 때마다 머신을 찾는 조인이 하나 더 필요",
        "구분 속성(단계, 내장여부)과 관계의 존재 여부가 서로 다른 릴레이션에 있어 CHECK로 일치를 검사할 수 없음",
        "'사용자를 삭제하면 만든 종목도 삭제'(<표 37> 8번)를 외래키 연쇄 삭제로 표현할 수 없음",
    ]
    right = [
        "외래키의 널은 '관계 없음': 근육 단계 부위 14건, 내장 종목 391종, 머신 없는 세트, 다목적 장비 311대",
        "구분 속성과 외래키의 널 여부를 CHECK로 묶음 (<표 46> 11·19번)",
        "<표 37>의 삭제 규칙이 외래키 하나하나의 삭제 규칙과 그대로 대응",
        "[그림 2] Crow's Foot ERD, 현행 시스템과 같은 구조",
    ]
    for i, (x, fill, fg, title, items) in enumerate([
            (X0, LIGHT, TEXT, "관계 릴레이션으로 남기면", left),
            (X0 + colw + 37, NAVY, WHITE, "외래키(널 허용)로 단순화하면", right)]):
        card(s, x, 130, colw, 318, fill, f"side{i}")
        tb(s, x + 18, 146, colw - 36, 36, title, 21, fg, True, f"side-title{i}")
        tb(s, x + 18, 196, colw - 36, 240, "\r".join(items), 16.5, fg, False, f"side-body{i}", bullets=True, space_after=10)
    tb(s, X0, 470, W0, 34, "관계 릴레이션을 따로 두는 것은 관계에 자체 속성이나 이력이 있을 때로 한정", 20, NAVY, True, "rule")
    tb(s, X0, 508, W0, 30, "M:N 관계는 외래키 하나로 표현할 수 없으므로 연관 릴레이션 6개로 남겼다.", 16.5, GRAY, False, "rule-note")

    # ------------------------------------------------------------ 21 최종 릴레이션 스키마
    s = dup(14)
    keep_only(s, {"title", "subtitle", "page", "Table 4"})
    head(s, "최종 릴레이션 스키마", "<표 45> 릴레이션 16개 (밑줄은 기본키, (FK)는 외래키)")
    kinds = ["개체", "개체 · 외래키 1 (널 허용)", "개체 · 외래키 2 (1개 널 허용)", "다중값 속성", "다중값 속성",
             "개체 · 외래키 1 (널 허용)", "개체", "개체 · 외래키 1", "개체 · 외래키 4 (1개 널 허용)", "약한 개체",
             "M:N 연관", "M:N 연관", "M:N 연관", "M:N 연관", "M:N 연관", "M:N 연관"]
    assert len(kinds) == len(C.SIMPLIFIED) == 16
    tbl = s.Shapes("Table 4").Table
    resize_table(tbl, 17, [39, 744, 225])
    for c, h in enumerate(["No", "릴레이션 스키마", "구분"], start=1):
        cell(tbl, 1, c, h)
    for r, ((_name, sch, _memo), k) in enumerate(zip(C.SIMPLIFIED, kinds), start=2):
        text, spans = schema_text(sch)
        cell(tbl, r, 1, str(r - 1))
        cell(tbl, r, 2, text, spans)
        cell(tbl, r, 3, k, color=GRAY if k.startswith("M:N") else TEXT)
    shrink_rows(tbl, 26)

    # ------------------------------------------------------------ 22 정규화: 세트
    s = dup(13)
    keep_only(s, {"title", "subtitle", "page"})
    head(s, "정규화: 세트 릴레이션", "<표 43> 가장 많이 쌓이는 릴레이션. 후보 키 3개, 결정자는 모두 후보 키")
    ph = 430
    pic = s.Shapes.AddPicture(fdd_png, False, True, X0, 122, ph * 848 / 892, ph)
    pic.Name = "fdd-set"
    pic.AlternativeText = "세트 릴레이션의 함수적 종속 다이어그램: 세트ID가 모든 속성을 결정하고, 클라이언트키와 (세션ID, 순번)이 세트ID를 결정한다."
    rx = 512
    tb(s, rx, 128, 1037 - rx, 36, "후보 키 3개", 22, NAVY, True, "ck-head")
    tb(s, rx, 166, 1037 - rx, 30, "세트ID (기본 키) · 클라이언트키 · (세션ID, 순번)", 17, TEXT, False, "ck-list")
    nf = [
        ("1NF", "운동방식은 세트마다 하나(없으면 일반 세트). 모든 속성이 원자 값"),
        ("2NF", "기본 키가 단일 속성이라 부분 함수적 종속이 생길 수 없음"),
        ("3NF", "종목ID·머신ID가 타겟부위ID를 결정하지 않고, 종목ID가 머신ID를 결정하지 않음"),
        ("BCNF", "결정자는 세트ID, 클라이언트키, (세션ID, 순번)뿐"),
    ]
    for i, (label, text) in enumerate(nf):
        y = 228 + i * 80
        card(s, rx, y, 1037 - rx, 68, NAVY if label == "BCNF" else LIGHT, f"nf-card{i}")
        fg = WHITE if label == "BCNF" else ACCENT
        tb(s, rx + 10, y, 78, 68, label, 19.5, fg, True, f"nf-label{i}", anchor=3)
        tb(s, rx + 88, y, 1037 - rx - 98, 68, text, 16, WHITE if label == "BCNF" else TEXT, False, f"nf-text{i}", anchor=3)

    # ------------------------------------------------------------ 23 정규화 점검 요약
    s = dup(13)
    keep_only(s, {"title", "subtitle", "page", "Table 4", "weak-entity"})
    head(s, "정규화 점검 요약", "<표 42>~<표 44>와 나머지 릴레이션에서 의심되는 종속을 하나씩 확인")
    rows = [
        ("릴레이션", "확인한 종속", "판단"),
        ("종목", "내장여부 ↔ 소유사용자ID의 널 여부", "한 행 안의 중복. CHECK(19번)로 일치 보장 → BCNF"),
        ("세트", "후보 키 3개: 세트ID, 클라이언트키, (세션ID, 순번)", "결정자가 모두 후보 키 → BCNF"),
        ("신체_기록", "(사용자ID, 날짜) → 체중, 골격근량, 체지방량", "부분 함수적 종속 없음 → BCNF"),
        ("근육_부위", "단계 ↔ 상위부위ID의 널 여부, 세부 부위의 대분류 반복", "단계는 CHECK(11번). 바꾸지 않는 기준 데이터라 갱신 이상 없음 → 분해하지 않음"),
        ("헬스장", "주소 → (위도, 경도)?", "한 주소에 장소가 여러 곳이면 좌표가 달라 성립하지 않음 → BCNF"),
        ("복합키 5개", "즐겨찾기 · 내머신 · 헬스장머신 · 이용헬스장 · 친구관계", "설명 속성은 기본키 전체에 종속 → BCNF"),
        ("전체키 3개", "종목_변형태그 · 종목_별칭 · 보조근육", "모든 속성이 기본키 → BCNF"),
    ]
    t_shape = s.Shapes("Table 4")
    tbl = t_shape.Table
    while tbl.Rows.Count < len(rows):
        tbl.Rows.Add()
    resize_table(tbl, len(rows), [150, 420, 423])
    for r, row in enumerate(rows, start=1):
        for c, v in enumerate(row, start=1):
            cell(tbl, r, c, v)
    shrink_rows(tbl, 44)
    note = s.Shapes("weak-entity")
    note.TextFrame.TextRange.Text = "릴레이션 16개 모두 BCNF · 정규화로 분해한 릴레이션 없음"
    note.TextFrame.TextRange.Font.Bold = True
    note.TextFrame.TextRange.Font.Size = 19.5
    note.TextFrame.TextRange.Font.Color.RGB = NAVY
    note.Top = t_shape.Top + t_shape.Height + 12
    note.Height = 32

    # ------------------------------------------------------------ 24 무결성 제약조건
    s = dup(13)
    keep_only(s, {"title", "subtitle", "page"})
    counts = {k: sum(1 for _, t, _ in C.CONSTRAINTS if t == k) for k in ("NOT NULL", "UNIQUE", "DEFAULT", "CHECK")}
    head(s, "무결성 제약조건",
         f"<표 46> {len(C.CONSTRAINTS)}건. 대체키는 NOT NULL, 구분 속성은 CHECK로 외래키와 묶음")
    sw, sg = (W0 - 3 * 20) / 4, 20
    for i, (k, v) in enumerate(counts.items()):
        x = X0 + i * (sw + sg)
        card(s, x, 124, sw, 104, LIGHT, f"stat{i}")
        tb(s, x + 14, 132, sw - 28, 54, str(v), 36, NAVY, True, f"stat-num{i}")
        tb(s, x + 14, 188, sw - 28, 30, k, 16.5, GRAY, False, f"stat-label{i}")
    colw = (W0 - 37) / 2
    added = [
        "대체키 NOT NULL: 세트의 클라이언트키, 헬스장의 외부장소ID",
        "UNIQUE(세션ID, 순번): 세션 안에서 순번이 겹치지 않음",
        "단계가 '근육'이면 상위부위ID는 널 (11번)",
        "내장여부가 '예'이면 소유사용자ID는 널 (19번)",
    ]
    txn = [
        "보조 근육은 종목당 5개 이하, 기본 타겟과 같을 수 없음",
        "세부 부위의 상위 부위는 근육 단계이고 대분류가 같음",
        "두 사용자 사이의 친구관계는 방향과 관계없이 1건 (물리적 설계에서 함수 기반 유일 인덱스로 보장 가능)",
    ]
    for i, (x, title, items) in enumerate([(X0, "논리적 설계에서 더한 제약", added),
                                           (X0 + colw + 37, "트랜잭션에서 검사하는 규칙", txn)]):
        tb(s, x, 256, colw, 34, title, 21, NAVY, True, f"col-title{i}")
        tb(s, x, 298, colw, 250, "\r".join(items), 16.5, TEXT, False, f"col-body{i}", bullets=True, space_after=10)

    n_total = pres.Slides.Count
    assert n_total == n_orig + 7
    pres.Save()
    print("slides:", n_total, "| constraints by type:", counts)
finally:
    pres.Close()
    pp.Quit()


def word_wrap_korean(path, slide_numbers):
    """지정한 슬라이드의 문단에 latinLnBrk="0"을 넣어 한글을 어절 단위로 줄바꿈한다.

    이 덱의 기본값(presentation.xml)은 latinLnBrk="1"(한글 단어 잘림 허용)이라 '없/음'처럼 단어 중간에서 줄이 바뀐다.
    COM 에는 이 값을 바꾸는 속성이 없어(ParagraphFormat.WordWrap 은 eaLnBrk) 저장한 뒤 XML 에서 고친다.
    """
    with zipfile.ZipFile(path) as zin:
        items = [(i, zin.read(i.filename)) for i in zin.infolist()]
    files = dict((i.filename, d) for i, d in items)
    pres_xml = files["ppt/presentation.xml"].decode("utf-8")
    rels = files["ppt/_rels/presentation.xml.rels"].decode("utf-8")
    rid = {}
    for tag in re.findall(r"<Relationship [^>]*>", rels):
        rid[re.search(r'Id="([^"]+)"', tag).group(1)] = re.search(r'Target="([^"]+)"', tag).group(1)
    order = re.findall(r'<p:sldId [^>]*r:id="([^"]+)"', pres_xml)
    targets = {"ppt/" + rid[order[n - 1]] for n in slide_numbers}
    tmp = path + ".tmp"
    with zipfile.ZipFile(tmp, "w", zipfile.ZIP_DEFLATED) as zout:
        for info, data in items:
            if info.filename in targets:
                x = data.decode("utf-8")
                x = re.sub(r"<a:pPr(?![^>]*latinLnBrk)", '<a:pPr latinLnBrk="0"', x)
                x = re.sub(r"<a:p>(?!<a:pPr)", '<a:p><a:pPr latinLnBrk="0"/>', x)
                data = x.encode("utf-8")
            zout.writestr(info, data)
    os.replace(tmp, path)
    return len(targets)


new_slides = list(range(n_orig + 1, n_total + 1))
print("word wrap patched:", word_wrap_korean(out, new_slides), "slides")

if png_dir:   # 저장한 파일을 새로 열어 내보낸다 (사용자가 여는 것과 같은 상태)
    os.makedirs(png_dir, exist_ok=True)
    pp = win32com.client.DispatchEx("PowerPoint.Application")
    pres = pp.Presentations.Open(out, True, False, False)
    try:
        for i in [1] + new_slides:
            pres.Slides(i).Export(os.path.join(png_dir, f"s{i:02d}.png"), "PNG", 1600, 900)
    finally:
        pres.Close()
        pp.Quit()
print("saved:", out)
