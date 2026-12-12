"""6장(구현 및 테스트)을 HWPML 조각 문서로 만든다. 모양 찾기·표 만들기는 진행3의 make_ch5.py 앞부분을 그대로 쓴다.

usage: make_ch6.py <report.hml> <out.hml> <content.json> <make_ch5.py>
"""
import json
import os  # noqa: F401
import re
import sys
import xml.dom.minidom

content_json, ch5_path = sys.argv[3:5]
_src = open(ch5_path, encoding="utf-8").read()
_prefix = _src.split("# ------------------------------------------------------------ 본문")[0]
assert "import content as C  # noqa: E402" in _prefix
_prefix = _prefix.replace("import content as C  # noqa: E402", "")
exec(compile(_prefix, ch5_path, "exec"), globals())


def code(lines):
    def fix(line):
        n = len(line) - len(line.lstrip(" "))
        return " " * n + line[n:]
    inner = "".join(cell_p(fix(line), PS_LEFT) for line in lines)   # noqa: F821
    return table([[cell(0, 0, TABLE_W, inner)]], 1)                 # noqa: F821


items = json.load(open(content_json, encoding="utf-8"))
parts = []
for kind, val in items:
    if kind == "chapter":
        parts.append(chapter(val))      # noqa: F821
    elif kind == "section":
        parts.append(section(val))      # noqa: F821
    elif kind == "sub":
        parts.append(sub(val))          # noqa: F821
    elif kind == "body":
        parts.append(body(val))         # noqa: F821
    elif kind == "code":
        parts += [code(val), SPACER]    # noqa: F821
    else:
        raise ValueError(kind)
parts.append(p(f'<TEXT CharShape="{CS_CHAPTER}"/>', PS_CHAPTER))   # noqa: F821

doc = decl + hwpml_open + head + '<BODY><SECTION Id="0">' + "".join(parts) + "</SECTION></BODY><TAIL></TAIL></HWPML>"  # noqa: F821
xml.dom.minidom.parseString(re.sub(r"^<\?xml[^>]*\?>", "", doc).encode("utf-8"))
open(out_path, "w", encoding="utf-8").write(doc)   # noqa: F821
print("fragment:", len(doc), "chars; paragraphs:", len(parts), "tables:", doc.count("<TABLE"))
