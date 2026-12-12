"""진행3의 insert_chapter.py 를 그대로 쓰되 표지 제목을 보고서에서 찾아 한 주 올리고, 쪽 그림은 새 장부터만 뜬다.

usage: insert6.py <src.hwp> <report.hml> <chapter.hml> <out_dir> <insert_chapter.py>
"""
import re
import sys

orig = sys.argv[5]
code = open(orig, encoding="utf-8").read()

titles = re.findall(r"<CHAR>(\[[^\]<]*\] 중간 보고서)</CHAR>", open(sys.argv[2], encoding="utf-8").read())
assert len(titles) == 1, titles
_OLD = titles[0]
_m = re.match(r"\[(\d+)주차\]", _OLD)
_NEW = f"[{int(_m.group(1)) + 1}주차] 중간 보고서" if _m else _OLD
print("title:", _OLD, "->", _NEW, flush=True)

for old, new in [
    ('OLD_TITLE, NEW_TITLE = "[11주차] 중간 보고서", "[12주차] 중간 보고서"', "OLD_TITLE, NEW_TITLE = _OLD, _NEW"),
    ("    for pg in range(1, hwp.PageCount + 1):", "    for pg in range(new_entries[0][1], hwp.PageCount + 1):"),
    ("and OLD_TITLE not in body_xml", "and (OLD_TITLE == NEW_TITLE or OLD_TITLE not in body_xml)"),
]:
    assert code.count(old) == 1, old
    code = code.replace(old, new)
exec(compile(code, orig, "exec"), globals())
