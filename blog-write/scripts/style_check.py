#!/usr/bin/env python3
"""블로그 초안의 숫자로 잴 수 있는 말투 기준을 점검한다.

사용법: python3 -I style_check.py --style aegyo|ballal|danjeong 초안.txt

초안 파일의 첫 줄은 제목, 그 아래는 본문이다.
'----------'로 시작하는 줄(저장 파일의 태그 구분선)이 있으면 그 위까지만 본문으로 보고,
그 아래 태그 줄은 네이버 태그 제한(30개, 100자)으로 따로 잰다.

판정이 '확인'인 항목만 고치면 된다. 소리 나는 대로 쓴 표기, 어미 비율처럼
숫자로 잴 수 없는 항목은 가이드의 「자가 점검」으로 직접 본다.
이전 글과 겹치는지는 history.py compare로 따로 본다.
"""
import argparse
import re
import sys
from collections import Counter

# 말투별 기준 (references/*.md의 숫자를 옮긴 것)
RULES = {
    "aegyo": {
        "title": (49, 54),
        "line_max": 25,
        # 편마다 같은 리듬이 되지 않게 범위를 넓게 둔다
        "emoji": (20, 30),
        "top_emoji": "🤍",
        "counts": {
            ",,": (r",{2,}", 2, 6),
            "ㅋㅋㅋㅋ": (r"ㅋ{3,}", 1, 5),
            "ㅠㅠ": (r"ㅠ+", 0, 2),
            "!!": (r"!{2,}", 1, 5),
            "(?)": (r"\(\?\)", 0, 2),
        },
        "banned": ["♡", ":)", "^^", "❤️", "❤"],
        "last_line_has": ["🤍"],
        "photo_block_max": 5,     # 사진 1장마다 1~5줄
        "greeting_block_max": 3,  # 인사 1줄 + 안부 0~2줄
        "closing_block": (2, 5),  # 마무리(상품 후기는 총평 문단) 2~5줄, 찐후기 줄은 빼고 센다
    },
    "ballal": {
        "title": (45, 51),
        "line_max": 20,
        "emoji": (8, 14),
        "top_emoji": "😊",
        "skip_markers": True,  # ✅ ✔️ 👉는 목록 기호라 이모지 수에서 뺀다
        "counts": {
            "ㅎㅎ": (r"ㅎ{2,}", 5, 8),
            "ㅋㅋ": (r"ㅋ{2,}", 0, 2),
            "!!!": (r"!{3,}", 2, 6),
            "ㅠㅠ": (r"ㅠ{2,}", 1, 2),
        },
        "required": ["답니다", "더라고요", "잖아요"],
        "banned": [],
        "last_line_has": ["❤️", "😊"],
    },
    "danjeong": {
        "title": (44, 54),
        "line_max": 50,
        "emoji": (3, 6),
        "top_emoji": None,
        "counts": {
            "ㅋㅋ·ㅎㅎ·ㅠ 합계": (r"ㅋ{2,}|ㅎ{2,}|ㅠ+", 2, 4),
            "애교 어미(~용, ~당)": (r"(?:어|아|해|에|셔|여|져)용(?![가-힣])|(?:니|본|었|았)당(?![가-힣])", 0, 0),
        },
        "banned": [],
        "last_line_has": None,  # 마지막 줄에 주제 이모지 1개가 있으면 된다
        "photo_block_max": 4,   # 사진 1장마다 2~4문장, 한 줄에 한 문장
    },
}

# 줄 길이를 재지 않는 줄: 사진·지도 자리, 정보 블록 줄
SKIP_LINE = re.compile(r"^(\[.*\]|\* |✅|⏰|📞|✔️|📍|👉)")
# 줄 맨 앞의 목록 기호
MARKER = re.compile(r"^\s*(✅|✔️|✔|👉)+")


def emojis(text):
    """이모지를 하나씩 센다. 피부색, 성별 기호, ZWJ로 이어진 것은 한 개로 본다."""
    out, i, cps = [], 0, list(text)
    while i < len(cps):
        o = ord(cps[i])
        if 0x1F300 <= o <= 0x1FAFF or 0x2600 <= o <= 0x27BF or o in (0x3030, 0x2B50):
            e = cps[i]
            i += 1
            while i < len(cps):
                n = ord(cps[i])
                if n in (0xFE0F, 0x200D) or 0x1F3FB <= n <= 0x1F3FF or 0x2640 <= n <= 0x2642:
                    e += cps[i]
                    i += 1
                elif cps[i - 1] == "‍":  # ZWJ 뒤에 붙는 이모지
                    e += cps[i]
                    i += 1
                else:
                    break
            out.append(e)
        else:
            i += 1
    return out


def verdict(value, lo, hi):
    return "OK" if lo <= value <= hi else "확인"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--style", required=True, choices=sorted(RULES))
    ap.add_argument("file")
    a = ap.parse_args()
    rule = RULES[a.style]

    lines = open(a.file, encoding="utf-8").read().split("\n")
    title = lines[0].strip()
    rest = lines[1:]
    cut = next((i for i, l in enumerate(rest) if l.startswith("----------")), None)
    body_lines = rest if cut is None else rest[:cut]
    tag_lines = [] if cut is None else [l for l in rest[cut + 1:] if l.strip()]
    body = "\n".join(body_lines)

    rows = []  # (항목, 값, 기준, 판정)
    lo, hi = rule["title"]
    rows.append(("제목 길이", f"{len(title)}자", f"{lo}~{hi}자", verdict(len(title), lo, hi)))

    long_lines = [l for l in body_lines if l.strip() and not SKIP_LINE.match(l) and len(l) > rule["line_max"]]
    rows.append(("긴 줄", f"{len(long_lines)}줄", f"{rule['line_max']}자 넘는 줄 0", "OK" if not long_lines else "확인"))

    em_text = body
    if rule.get("skip_markers"):
        em_text = "\n".join(MARKER.sub("", l) for l in body_lines)
    em = emojis(em_text)
    lo, hi = rule["emoji"]
    rows.append(("이모지 수", str(len(em)), f"{lo}~{hi}", verdict(len(em), lo, hi)))
    top = Counter(em).most_common(3)
    if rule["top_emoji"]:
        ok = bool(top) and top[0][0] == rule["top_emoji"]
        rows.append(("가장 많은 이모지", " ".join(f"{e}{n}" for e, n in top), rule["top_emoji"], "OK" if ok else "확인"))

    for name, (pat, lo, hi) in rule["counts"].items():
        n = len(re.findall(pat, body))
        rows.append((name, f"{n}회", f"{lo}~{hi}회", verdict(n, lo, hi)))

    for word in rule.get("required", []):
        n = body.count(word)
        rows.append((f"'{word}'", f"{n}회", "1회 이상", "OK" if n else "확인"))

    for sym in rule["banned"]:
        if sym in body:
            rows.append((f"쓰지 않는 기호 {sym}", "있음", "없음", "확인"))

    tags_in_body = re.findall(r"(?<![\w&])#[가-힣A-Za-z0-9_]+", body)
    rows.append(("본문 해시태그", f"{len(tags_in_body)}개", "0개", "OK" if not tags_in_body else "확인"))

    last = next((l for l in reversed(body_lines) if l.strip()), "")
    if rule["last_line_has"]:
        ok = any(s in last for s in rule["last_line_has"])
        rows.append(("마지막 줄 이모지", last[-12:], " 또는 ".join(rule["last_line_has"]), "OK" if ok else "확인"))
    else:
        ok = bool(emojis(last))
        rows.append(("마지막 줄 주제 이모지", last[-12:], "이모지 1개", "OK" if ok else "확인"))

    blocks, cur = [], []
    for l in body_lines:
        if l.strip():
            cur.append(l)
        elif cur:
            blocks.append(cur)
            cur = []
    if cur:
        blocks.append(cur)

    if rule.get("photo_block_max"):
        mx, over = rule["photo_block_max"], []
        for b in blocks:
            marker, n = None, 0
            for l in b + ["[끝]"]:
                if re.match(r"^\[.*\]$", l.strip()):
                    if marker and n > mx:
                        over.append(f"{marker} 아래 {n}줄")
                    marker, n = l.strip(), 0
                elif marker:
                    n += 1
        rows.append(("사진 아래 줄 수", ", ".join(over) or "모두 기준 안", f"사진 1장마다 {mx}줄 이하",
                     "OK" if not over else "확인"))

    if rule.get("greeting_block_max") and blocks:
        first = next((b for b in blocks if b[0].startswith("안녕하세요")), blocks[0])
        mx = rule["greeting_block_max"]
        rows.append(("인사·안부 줄 수", f"{len(first)}줄", f"{mx}줄 이하", verdict(len(first), 1, mx)))

    if rule.get("closing_block") and blocks:
        last_blocks = [b for b in blocks]
        closing = [l for l in last_blocks[-1] if not l.startswith("찐후기")]
        if not closing and len(last_blocks) > 1:
            closing = [l for l in last_blocks[-2] if not l.startswith("찐후기")]
        lo, hi = rule["closing_block"]
        rows.append(("마무리 줄 수", f"{len(closing)}줄", f"{lo}~{hi}줄", verdict(len(closing), lo, hi)))

    if tag_lines:
        t = tag_lines[0]
        n, length = len(t.split()), len(t)
        rows.append(("태그", f"{n}개 / {length}자", "30개 이하 / 100자 이하",
                     "OK" if n <= 30 and length <= 100 else "확인"))

    width = max(len(r[0]) for r in rows)
    for name, value, target, v in rows:
        print(f"{v:2}  {name.ljust(width)}  {value}  (기준 {target})")
    for l in long_lines:
        print(f"    긴 줄({len(l)}자): {l}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
