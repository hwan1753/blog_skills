#!/usr/bin/env python3
"""저장된 이전 블로그 글과 새 초안이 겹치는지 본다.

사용법:
  python3 -I history.py recent [--dir 폴더] [-n 5]
      최근에 저장한 글 n편의 제목, 안부, 도입 첫 줄, 마무리, 태그를 보여 준다. 쓰기 전에 본다.
  python3 -I history.py compare 초안.txt [--dir 폴더] [-n 5]
      초안을 저장된 글과 비교해서 겹치는 부분을 '확인'으로 표시한다.

저장된 글은 폴더 아래의 '*_블로그글_*.txt' 파일이다(기본 폴더 ~/blog, 아래 DEFAULT_DIR에서 바꾼다).
파일 수정 시각이 최근인 순서로 본다. 초안 파일 자신은 비교 대상에서 뺀다.
판정 기준은 SKILL.md 「반복 줄이기」의 표와 같다.
"""
import argparse
import glob
import os
import re
import sys
import unicodedata
from datetime import datetime

# 저장한 글을 모아 둔 폴더. 설치한 뒤 자기 폴더로 바꾼다
DEFAULT_DIR = os.path.expanduser("~/blog")

# 이모지·변형 기호·공백을 지우고 비교한다
EMOJI = re.compile(r"[\U0001F000-\U0001FAFF☀-➿⭐〰️‍]")
# 글마다 들어가는 고정 줄(인사, 정보 블록, 사진·지도 자리, 링크, 광고·협찬 고지)은 비교하지 않는다
FIXED_LINE = re.compile(r"^(안녕하세요|\[|\* |✅|⏰|📞|✔️|📍|👉|http|본 포스팅|이 포스팅|활동의 일환|수수료를|찐후기)")

# 안부 소재: 줄에 이 말이 있으면 그 소재로 본다
GREETING_TOPICS = [
    ("비", r"(?<![가-힣])비(?:가|는|도|\s?소식|\s?오|\s?와|\s?내)|[봄여름가을겨울]비|장마|우산|☔"),
    ("눈", r"(?<![가-힣])눈(?:이\s?(?:와|오|내|쌓)|\s?소식|\s?와|\s?오)|함박눈|첫눈|빙판|❄"),
    ("추위", r"추워|추운|추위|한파|매서|영하|목도리|쌀쌀|감기|🥶|🧣"),
    ("더위", r"더워|더운|더위|폭염|🥵"),
    ("따뜻함", r"따뜻해|따스|풀렸|햇살|🌸"),
    ("시기", r"연말|새해|크리스마스|벌써|\d+월|주말|명절"),
]

# 마무리 형식: 위에서부터 먼저 맞는 것
CLOSING_FORMS = [
    ("연결형", r"지난번|지난 글|이전 글|다음 글|다음 편|후기도|같이 봐|이어서"),
    ("재방문형", r"다음엔|다음에는|또 오|또 가|또 올|다시 오|다시 가|재방문"),
    ("메뉴 추천형", r"꼭 드셔|꼭 먹어|드셔보|먹어보|시켜 보|시켜보|원픽|꼭 맛보"),
    ("꿀팁형", r"꿀팁|참고하|일찍 가|주차는|예약하|웨이팅"),
    ("추천 대상형", r"분들께|분이라면|분들이라면|찾고 있다면|찾는다면|찾으신다면|추천하고 싶|추천드려|추천해요|방문해 보|알아보셔도|방문해보"),
]

# 제목 키워드 비교에서 뺄 흔한 말
TITLE_STOP = {"추천", "후기", "주차정보", "내돈내산", "맛집", "카페", "뷰", "솔직후기", "상세후기", "찐후기", "추천,"}
# 태그 겹침에서 뺄 태그(결제 표시는 해당되면 매번 넣는다)
TAG_STOP = {"#내돈내산"}


def norm(s):
    return re.sub(r"\s+", "", EMOJI.sub("", s))


STYLE_NAMES = {"aegyo": "애교", "ballal": "발랄", "danjeong": "단정"}


def detect_style(path, greeting_line, hint=None):
    """--style 값 → 파일 이름의 말투 → 인사 줄 모양 순서로 말투를 정한다."""
    if hint:
        return STYLE_NAMES.get(hint, hint)
    name = unicodedata.normalize("NFC", os.path.basename(path))
    if "_블로그글_" in name:
        return name.rsplit("_", 1)[-1].replace(".txt", "")
    g = EMOJI.sub("", greeting_line).strip()
    if g.startswith("안녕하세요!"):
        return "발랄"
    if g.endswith("예요") or g.endswith("이에요"):
        return "단정"
    return "애교"


def parse(path, style_hint=None):
    text = open(path, encoding="utf-8").read()
    lines = text.split("\n")
    title = lines[0].strip()
    rest = lines[1:]
    cut = next((i for i, l in enumerate(rest) if l.startswith("----------") or l.startswith("-----")), None)
    body = rest if cut is None else rest[:cut]
    tail = [] if cut is None else rest[cut + 1:]
    tags = re.findall(r"#[^\s#]+", "\n".join(tail))

    blocks, cur = [], []
    for l in body:
        if l.strip():
            cur.append(l.strip())
        elif cur:
            blocks.append(cur)
            cur = []
    if cur:
        blocks.append(cur)

    gi = next((i for i, b in enumerate(blocks) if b[0].startswith("안녕하세요")), None)
    style = detect_style(path, blocks[gi][0] if gi is not None else "", style_hint)
    greeting, intro_first = [], ""
    if gi is not None:
        after = blocks[gi][1:]
        if style == "애교":
            # 애교 말투는 인사 블록에 날씨 등 안부가 붙고, 도입은 다음 블록이다
            greeting = after
        elif after:
            # 발랄·단정 말투는 안부 없이 인사 블록 안에서 바로 도입이 이어진다
            intro_first = after[0]
        if not intro_first:
            for b in blocks[gi + 1:]:
                if not FIXED_LINE.match(b[0]):
                    intro_first = b[0]
                    break
    closing = []
    for b in reversed(blocks):
        kept = [l for l in b if not l.startswith("찐후기")]
        if kept:
            closing = kept
            break
    m = re.match(r"^\[([^\]]+)\]", title)
    region = m.group(1) if m else ""
    return {
        "path": path,
        "name": unicodedata.normalize("NFC", os.path.basename(path)).split("_블로그글_")[0],
        "mtime": os.path.getmtime(path),
        "style": style,
        "title": title,
        "region": region,
        "greeting": greeting,
        "greeting_topics": topics(" ".join(greeting)),
        "intro_first": intro_first,
        "closing": closing,
        "closing_form": closing_form(" ".join(closing)),
        "tags": tags,
        "body_lines": [l.strip() for l in body if l.strip() and not FIXED_LINE.match(l.strip())],
    }


def topics(text):
    if not text.strip():
        return {"없음"}
    found = {name for name, pat in GREETING_TOPICS if re.search(pat, text)}
    return found or {"기타"}


def closing_form(text):
    for name, pat in CLOSING_FORMS:
        if re.search(pat, text):
            return name
    return "기타"


def title_skeleton(title):
    return "".join(re.findall(r"\[|\]|｜|\||,|추천|후기|주차정보|내돈내산", title))


def title_words(t):
    # 제목 앞 [광역/동네] 안의 지명은 같은 지역 글이면 늘 같으므로 비교하지 않는다
    m = re.match(r"^\[([^\]]+)\]", t)
    region = set(re.split(r"[/\s]+", m.group(1))) if m else set()
    t = re.sub(r"^\[[^\]]+\]", " ", t)
    words = set(re.split(r"[\s｜|,·]+", t))
    return {w for w in words if len(w) >= 2 and w not in TITLE_STOP and w not in region}


def grams(s, n):
    return {s[i:i + n] for i in range(len(s) - n + 1)}


def saved_posts(folder, exclude=()):
    paths = glob.glob(os.path.join(folder, "**", "*_블로그글_*.txt"), recursive=True)
    ex = [e for e in exclude if e and os.path.exists(e)]
    # macOS 한글 파일명은 정규화 방식이 달라 경로 문자열로 비교하면 틀린다. 같은 파일인지로 비교한다
    posts = [parse(p) for p in paths if not any(os.path.samefile(p, e) for e in ex)]
    return sorted(posts, key=lambda p: -p["mtime"])


MEDIA = (".jpg", ".jpeg", ".heic", ".png", ".mov", ".mp4")


def shot_range(folder):
    """폴더 안 사진·영상의 촬영 시각 범위(한국 시간). macOS mdls를 쓰고, 못 읽으면 빈 문자열."""
    import subprocess
    from datetime import timedelta
    times = []
    for f in os.listdir(folder):
        if not f.lower().endswith(MEDIA):
            continue
        try:
            out = subprocess.run(["mdls", "-raw", "-name", "kMDItemContentCreationDate", os.path.join(folder, f)],
                                 capture_output=True, text=True, timeout=5).stdout.strip()
            t = datetime.strptime(out[:19], "%Y-%m-%d %H:%M:%S") + timedelta(hours=9)  # mdls 값은 UTC
            times.append(t)
        except Exception:
            continue
    if not times:
        return ""
    lo, hi = min(times), max(times)
    end = hi.strftime("%H:%M") if lo.date() == hi.date() else hi.strftime("%m/%d %H:%M")
    return f"{lo.strftime('%m/%d %H:%M')}~{end}"


def cmd_recent(a):
    posts = saved_posts(a.dir)[: a.n]
    if not posts:
        print(f"저장된 글이 없어요: {a.dir}")
        return 0
    for p in posts:
        when = datetime.fromtimestamp(p["mtime"]).strftime("%m/%d %H:%M")
        folder = os.path.dirname(p["path"])
        shots = shot_range(folder)
        print(f"■ {when} 저장  {p['name']}  ({p['style']})  폴더: {unicodedata.normalize('NFC', os.path.basename(folder))}"
              + (f"  촬영: {shots}" if shots else ""))
        print(f"  제목: {p['title']}")
        print(f"  제목 틀: {title_skeleton(p['title']) or '-'}")
        print(f"  안부({'·'.join(sorted(p['greeting_topics']))}): {' / '.join(p['greeting']) or '-'}")
        print(f"  도입 첫 줄: {p['intro_first'] or '-'}")
        print(f"  마무리({p['closing_form']}): {' / '.join(p['closing'][-2:])}")
        print(f"  태그: {' '.join(p['tags'])}")
    return 0


def cmd_compare(a):
    draft = parse(a.file, a.style)
    allp = saved_posts(a.dir, exclude=[a.file] + (a.exclude or []))
    recent = allp[: a.n]
    rows = []  # (판정, 항목, 내용)

    # 1. 안부 소재: 최근 3편과 같은 소재
    hit = [(p, draft["greeting_topics"] & p["greeting_topics"] - {"없음", "기타"}) for p in recent[:3]]
    hit = [(p, s) for p, s in hit if s]
    rows.append(("확인" if hit else "OK", "안부 소재",
                 f"이번 글 {'·'.join(sorted(draft['greeting_topics']))}"
                 + ("".join(f" / {p['name']}와 같음({'·'.join(sorted(s))})" for p, s in hit) if hit else " / 최근 3편과 다름")))

    # 2. 도입 첫 줄: 최근 글 도입 첫 줄과 8글자 이상 같은 부분
    d = norm(draft["intro_first"])
    hit = []
    for p in recent:
        same = grams(d, 8) & grams(norm(p["intro_first"]), 8)
        if same:
            hit.append(p["name"])
    rows.append(("확인" if hit else "OK", "도입 첫 줄",
                 f"{draft['intro_first'] or '-'}" + (f" / 비슷한 글: {', '.join(hit)}" if hit else "")))

    # 3. 마무리 형식: 최근 2편과 같은 형식
    same_form = [p["name"] for p in recent[:2] if p["closing_form"] == draft["closing_form"] and draft["closing_form"] != "기타"]
    rows.append(("확인" if same_form else "OK", "마무리 형식",
                 f"이번 글 {draft['closing_form']}" + (f" / 최근 글과 같음: {', '.join(same_form)}" if same_form else "")))

    # 4. 마무리 문구: 최근 글 마무리와 10글자 이상 같은 부분
    dc = norm("".join(draft["closing"]))
    hit = []
    for p in recent:
        same = grams(dc, 10) & grams(norm("".join(p["closing"])), 10)
        if same:
            hit.append(f"{p['name']}('{sorted(same, key=len)[0]}…')")
    rows.append(("확인" if hit else "OK", "마무리 문구", "최근 글과 다름" if not hit else "같은 문구: " + ", ".join(hit)))

    # 5. 제목 틀: 직전 글과 같은 틀
    sk = title_skeleton(draft["title"])
    same_sk = recent and title_skeleton(recent[0]["title"]) == sk and sk
    rows.append(("확인" if same_sk else "OK", "제목 틀",
                 f"{sk or '-'}" + (f" / 직전 글 {recent[0]['name']}와 같음" if same_sk else "")))

    # 6. 제목 키워드: 같은 지역 글과 겹치는 키워드
    hit = []
    if draft["region"]:
        for p in allp:
            if p["region"] == draft["region"]:
                same = title_words(draft["title"]) & title_words(p["title"])
                if same:
                    hit.append(f"{p['name']}({', '.join(sorted(same))})")
    rows.append(("확인" if hit else "OK", "제목 키워드", "같은 지역 글과 다름" if not hit else "겹침: " + "; ".join(hit)))

    # 7. 태그: 어느 글과든 4개 이상 겹침(#내돈내산 제외)
    dt = set(draft["tags"]) - TAG_STOP
    hit = []
    for p in allp:
        same = dt & set(p["tags"])
        if len(same) >= 4:
            hit.append(f"{p['name']} {len(same)}개({' '.join(sorted(same))})")
    rows.append(("확인" if hit else "OK", "태그 겹침", "모든 글과 3개 이하" if not hit else "; ".join(hit)))

    # 8. 같은 문장: 저장된 어느 글과든 12글자 이상 같은 부분이 있는 줄
    seen = {}
    for p in allp:
        for g in grams(norm("".join(p["body_lines"])), 12):
            seen.setdefault(g, p["name"])
    dup = []
    for l in draft["body_lines"]:
        gs = grams(norm(l), 12)
        where = next((seen[g] for g in gs if g in seen), None)
        if where:
            dup.append(f"'{l}' ← {where}")
    rows.append(("확인" if dup else "OK", "같은 문장", f"{len(dup)}줄"))

    w = max(len(r[1]) for r in rows)
    for v, name, val in rows:
        print(f"{v:2}  {name.ljust(w)}  {val}")
    for d in dup:
        print(f"    같은 문장: {d}")
    print(f"(비교 대상: 저장된 글 {len(allp)}편, 최근 {len(recent)}편 = " + ", ".join(p["name"] for p in recent) + ")")
    return 0


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    r = sub.add_parser("recent")
    r.add_argument("--dir", default=DEFAULT_DIR)
    r.add_argument("-n", type=int, default=5)
    c = sub.add_parser("compare")
    c.add_argument("file")
    c.add_argument("--dir", default=DEFAULT_DIR)
    c.add_argument("-n", type=int, default=5)
    c.add_argument("--style", choices=sorted(STYLE_NAMES), help="초안의 말투. 없으면 인사 줄 모양으로 정한다")
    c.add_argument("--exclude", action="append", help="비교에서 뺄 저장된 글 파일(이미 저장한 글을 고쳐 쓸 때 그 글). 여러 번 줄 수 있다")
    a = ap.parse_args()
    return cmd_recent(a) if a.cmd == "recent" else cmd_compare(a)


if __name__ == "__main__":
    sys.exit(main())
