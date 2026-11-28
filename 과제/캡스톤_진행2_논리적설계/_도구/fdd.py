"""정규화 표에 넣을 함수적 종속 다이어그램(FDD)을 SVG로 그려 HTML로 저장한다.

usage: fdd.py <work_dir>
  <work_dir>/fddN.html, fdd_sizes.txt 를 만든다. 이어서 shots.sh 가 브라우저로 PNG(2배율)를 찍는다.
그림 내용은 content.py 의 NORMALIZATION[*]["fdd"] 에서 읽는다.
"""
import html
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import content as C  # noqa: E402


def fdd_svg(spec):
    """returns (svg, width, height). 결정자 상자(왼쪽) → 종속 속성 상자(오른쪽).

    backs = 대체키(후보 키) 목록. 각 항목은 속성 이름의 리스트이고, 대체키 → 기본키를 점선 화살표로 그린다.
    대체키 속성은 맨 위로 올리고, 화살표마다 높이가 다른 통로(lane)를 써서 선이 서로 겹치지 않게 한다.
      - 첫 대체키가 속성 하나면 그 상자 위쪽 가운데에서 바로 올라간다.
      - 나머지(복합 대체키 포함)는 상자 오른쪽의 ']' 묶음 표시에서 나와 오른쪽으로 돌아 올라간다.
    """
    keys, deps = spec["key"], list(spec["deps"])
    backs = [list(b) for b in spec.get("backs", [])]
    ordered = [a for b in backs for a in b]
    deps = ordered + [d for d in deps if d not in ordered]
    n = len(backs)
    bh, gap, kw, dw, mid = 30, 10, 112, 150, 110
    lane = [10 + 14 * (n - 1 - k) for k in range(n)]   # k=0 이 가장 낮은(상자에 가까운) 통로
    top = (lane[0] + 18) if n else 14
    list_h = len(deps) * bh + (len(deps) - 1) * gap
    composite = len(keys) > 1
    key_h = len(keys) * bh + (len(keys) - 1) * 8 + (20 if composite else 0)
    body_h = max(list_h, key_h)
    height = top + body_h + 14
    kx = 16
    key_w = kw + (20 if composite else 0)
    dx = kx + key_w + mid
    side = [k for k, b in enumerate(backs) if not (k == 0 and len(b) == 1)]   # 오른쪽으로 도는 화살표
    width = dx + dw + 16 + (14 * len(side) + 6 if side else 0)
    ky = top + (body_h - key_h) / 2
    dy0 = top + (body_h - list_h) / 2

    out = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}" '
        f'font-family="Malgun Gothic, sans-serif" font-size="14">',
        '<defs><marker id="a" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="9" markerHeight="9" orient="auto">'
        '<path d="M0,0 L10,5 L0,10 z" fill="#222"/></marker></defs>',
        f'<rect x="0" y="0" width="{width}" height="{height}" fill="#fff"/>',
    ]

    def box(x, y, w, h, label, bold=False):
        out.append(f'<rect x="{x}" y="{y}" width="{w}" height="{h}" fill="#fff" stroke="#222" stroke-width="1.2"/>')
        weight = ' font-weight="700"' if bold else ""
        out.append(f'<text x="{x + w / 2}" y="{y + h / 2 + 5}" text-anchor="middle"{weight}>{html.escape(label)}</text>')

    if composite:  # 복합키는 바깥 상자로 묶는다
        out.append(f'<rect x="{kx}" y="{ky}" width="{key_w}" height="{key_h}" fill="#f4f4f4" stroke="#222" stroke-width="1.2"/>')
        for i, k in enumerate(keys):
            box(kx + 10, ky + 10 + i * (bh + 8), kw, bh, k, bold=True)
    else:
        box(kx, ky, kw, bh, keys[0], bold=True)
    sx, sy = kx + key_w, ky + key_h / 2
    for i, d in enumerate(deps):
        y = dy0 + i * (bh + gap)
        box(dx, y, dw, bh, d)
        out.append(f'<line x1="{sx}" y1="{sy}" x2="{dx - 2}" y2="{y + bh / 2}" stroke="#222" stroke-width="1.1" marker-end="url(#a)"/>')
    kcx = kx + key_w / 2
    dash = 'fill="none" stroke="#222" stroke-width="1.1" stroke-dasharray="5 3" marker-end="url(#a)"'
    first = 0
    for k, b in enumerate(backs):
        x_down = kcx + 14 * (n - 1) - 28 * k   # 기본키 상자로 내려오는 x (안쪽 통로일수록 오른쪽)
        y0 = dy0 + first * (bh + gap)
        y1 = dy0 + (first + len(b) - 1) * (bh + gap) + bh
        if k not in side:
            bx = dx + dw / 2
            out.append(f'<path d="M{bx},{y0} L{bx},{lane[k]} L{x_down},{lane[k]} L{x_down},{ky - 2}" {dash}/>')
        else:
            bxr = dx + dw + 6                       # ']' 묶음 표시
            rx = bxr + 14 * (side.index(k) + 1)
            ym = (y0 + y1) / 2
            out.append(f'<path d="M{bxr - 4},{y0} L{bxr},{y0} L{bxr},{y1} L{bxr - 4},{y1}" fill="none" stroke="#222" stroke-width="1.1"/>')
            out.append(f'<path d="M{bxr},{ym} L{rx},{ym} L{rx},{lane[k]} L{x_down},{lane[k]} L{x_down},{ky - 2}" {dash}/>')
        first += len(b)
    out.append("</svg>")
    return "".join(out), int(width), int(height)


if __name__ == "__main__":
    work = sys.argv[1]
    os.makedirs(work, exist_ok=True)
    sizes = []
    for i, n in enumerate(C.NORMALIZATION, start=1):
        svg, w, h = fdd_svg(n["fdd"])
        sizes.append((w, h))
        page = f'<!doctype html><meta charset="utf-8"><style>html,body{{margin:0;background:#fff}}svg{{display:block}}</style>{svg}'
        open(os.path.join(work, f"fdd{i}.html"), "w", encoding="utf-8").write(page)
    open(os.path.join(work, "fdd_sizes.txt"), "w").write("\n".join(f"{w} {h}" for w, h in sizes))
    print("fdd sizes:", sizes)
