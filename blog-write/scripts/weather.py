#!/usr/bin/env python3
"""최근 날씨를 JSON으로 출력한다. 블로그 글 인사 뒤 날씨 안부에 쓴다.

사용법:
  python3 -I weather.py --place 서울
  python3 -I weather.py --place 강릉 --lat 37.75 --lon 128.88   # PLACES에 없는 지역은 좌표를 준다
  python3 -I weather.py --place 서울 --from-file saved.json     # 저장한 Open-Meteo 응답을 읽는다(시험용)

출력 항목: place, today, season, greeting(안부에 쓸 날씨 소재 하나), todayWeather, trend,
recentRain, recentSnow, upcomingRain, upcomingSnow, flags, days(지난 7일~모레), source

- 데이터는 Open-Meteo(API 키 없음)에서 가져온다. 지난 날짜도 관측값이 아니라 모델 값이라 실제와 조금 다를 수 있다.
- 지명 검색 API는 한국 지명을 잘못 찾는 경우가 많아서 쓰지 않는다. 주요 지역 좌표는 PLACES에 있다.
"""
import argparse
import datetime
import json
import subprocess
import sys
import urllib.parse

# 지역별 대표 좌표(시청 부근)
PLACES = {
    "서울": (37.5665, 126.9780), "부산": (35.1796, 129.0756), "대구": (35.8714, 128.6014),
    "인천": (37.4563, 126.7052), "광주": (35.1595, 126.8526), "대전": (36.3504, 127.3845),
    "울산": (35.5384, 129.3114), "세종": (36.4800, 127.2890), "수원": (37.2636, 127.0286),
    "성남": (37.4200, 127.1265), "고양": (37.6584, 126.8320), "용인": (37.2411, 127.1776),
    "춘천": (37.8813, 127.7298), "강릉": (37.7519, 128.8761), "속초": (38.2070, 128.5918),
    "청주": (36.6424, 127.4890), "천안": (36.8151, 127.1139), "전주": (35.8242, 127.1480),
    "여수": (34.7604, 127.6622), "목포": (34.8118, 126.3922), "포항": (36.0190, 129.3435),
    "경주": (35.8562, 129.2247), "창원": (35.2280, 128.6811), "제주": (33.4996, 126.5312),
    "서귀포": (33.2541, 126.5600),
}
API = "https://api.open-meteo.com/v1/forecast"
PAST_DAYS, FORECAST_DAYS = 7, 3  # 지난 7일 + 오늘 + 앞으로 2일
KST = datetime.timezone(datetime.timedelta(hours=9))

# WMO 날씨 코드. 하루 중 가장 궂은 날씨 기준이다.
WEATHER = {
    0: "맑음", 1: "대체로 맑음", 2: "구름 조금", 3: "흐림", 45: "안개", 48: "안개",
    51: "이슬비", 53: "이슬비", 55: "이슬비", 56: "어는 이슬비", 57: "어는 이슬비",
    61: "약한 비", 63: "비", 65: "강한 비", 66: "어는 비", 67: "어는 비",
    71: "약한 눈", 73: "눈", 75: "많은 눈", 77: "싸락눈",
    80: "소나기", 81: "소나기", 82: "강한 소나기", 85: "눈 소나기", 86: "눈 소나기",
    95: "뇌우", 96: "우박 동반 뇌우", 99: "우박 동반 뇌우",
}
RAIN_MM, SNOW_CM = 1.0, 0.5  # 이 값 이상이면 비·눈이 온 날로 본다


def fetch(lat, lon):
    """curl로 받는다. 시스템 인증서와 프록시 설정을 그대로 쓰고, TLS 검증은 끄지 않는다."""
    query = urllib.parse.urlencode({
        "latitude": lat, "longitude": lon, "timezone": "Asia/Seoul",
        "past_days": PAST_DAYS, "forecast_days": FORECAST_DAYS,
        "daily": "weather_code,temperature_2m_max,temperature_2m_min,"
                 "apparent_temperature_min,precipitation_sum,snowfall_sum",
    })
    r = subprocess.run(["curl", "-sS", "--proto", "=https", "--max-time", "20", f"{API}?{query}"],
                       capture_output=True, text=True)
    if r.returncode != 0:
        sys.exit(f"날씨 가져오기 실패: {r.stderr.strip()}")
    return r.stdout


def season(month):
    return {12: "겨울", 1: "겨울", 2: "겨울", 3: "봄", 4: "봄", 5: "봄",
            6: "여름", 7: "여름", 8: "여름"}.get(month, "가을")


def mean_temp(day):
    return None if day["min"] is None or day["max"] is None else (day["min"] + day["max"]) / 2


def avg(values):
    values = [v for v in values if v is not None]
    return sum(values) / len(values) if values else None


def pick_greeting(now, trend, flags, recent_snow, upcoming_snow, upcoming_rain, season_name):
    """안부에 쓸 날씨 소재를 하나 고른다. 위에서부터 처음 해당하는 것이 소재다.

    when: 최근(사흘 전~오늘에 있었음), 오늘, 예보(내일~모레), 요즘(기온 흐름), 계절
    사흘 전에 한 번 온 비처럼 지금 이야기하기 어색한 날씨는 고르지 않는다.
    """
    if recent_snow:
        return {"topic": "눈", "when": "최근", "dates": recent_snow}
    if upcoming_snow:
        return {"topic": "눈", "when": "예보", "dates": upcoming_snow}
    for flag in ("한파", "폭염"):
        if flag in flags:
            return {"topic": flag, "when": "오늘", "dates": [now["date"]]}
    if "비 잦음" in flags:
        return {"topic": "잦은 비", "when": "최근", "dates": []}
    if (now["rain"] or 0) >= RAIN_MM:
        return {"topic": "비", "when": "오늘", "dates": [now["date"]]}
    if upcoming_rain:
        return {"topic": "비", "when": "예보", "dates": upcoming_rain}
    if trend and trend["label"] != "비슷함":
        return {"topic": trend["label"], "when": "요즘", "dates": []}
    for flag in ("큰 일교차", "영하권", "더위"):
        if flag in flags:
            return {"topic": flag, "when": "오늘", "dates": [now["date"]]}
    return {"topic": season_name, "when": "계절", "dates": []}


def summarize(data, place, today):
    d = data["daily"]
    days = [{
        "date": d["time"][i],
        "weather": WEATHER.get(d["weather_code"][i], f"코드 {d['weather_code'][i]}"),
        "min": d["temperature_2m_min"][i],
        "max": d["temperature_2m_max"][i],
        "feelsMin": d["apparent_temperature_min"][i],
        "rain": d["precipitation_sum"][i],
        "snow": d["snowfall_sum"][i],
    } for i in range(len(d["time"]))]
    dates = [x["date"] for x in days]
    t = dates.index(today) if today in dates else PAST_DAYS
    now = days[t]

    rainy = lambda x: (x["rain"] or 0) >= RAIN_MM
    snowy = lambda x: (x["snow"] or 0) >= SNOW_CM
    recent = days[max(0, t - 3):t + 1]  # 사흘 전부터 오늘까지
    upcoming = days[t + 1:]

    # 오늘·어제 평균기온과 일주일 전(7~5일 전) 평균기온을 비교한다
    now_avg = avg([mean_temp(x) for x in days[max(0, t - 1):t + 1]])
    base_avg = avg([mean_temp(x) for x in days[max(0, t - 7):max(0, t - 4)]])
    trend = None
    if now_avg is not None and base_avg is not None:
        diff = round(now_avg - base_avg, 1)
        label = "추워짐" if diff <= -3 else "따뜻해짐" if diff >= 3 else "비슷함"
        trend = {"label": label, "diff": diff}

    flags = []
    if now["min"] is not None and (now["min"] <= -10 or (now["feelsMin"] or 0) <= -15):
        flags.append("한파")
    elif now["min"] is not None and now["min"] < 0:
        flags.append("영하권")
    if now["max"] is not None and now["max"] >= 33:
        flags.append("폭염")
    elif now["max"] is not None and now["max"] >= 30:
        flags.append("더위")
    if now["min"] is not None and now["max"] is not None and now["max"] - now["min"] >= 10:
        flags.append("큰 일교차")
    if sum(rainy(x) for x in days[max(0, t - 4):t + 1]) >= 3:
        flags.append("비 잦음")

    recent_snow = [x["date"] for x in recent if snowy(x)]
    upcoming_snow = [x["date"] for x in upcoming if snowy(x)]
    upcoming_rain = [x["date"] for x in upcoming if rainy(x)]
    return {
        "place": place,
        "today": today,
        "season": season(int(today[5:7])),
        "greeting": pick_greeting(now, trend, flags, recent_snow, upcoming_snow, upcoming_rain,
                                  season(int(today[5:7]))),
        "todayWeather": now,
        "trend": trend,
        "recentRain": [x["date"] for x in recent if rainy(x)],
        "recentSnow": recent_snow,
        "upcomingRain": upcoming_rain,
        "upcomingSnow": upcoming_snow,
        "flags": flags,
        "days": days,
        "source": "Open-Meteo (모델 값)",
    }


def main():
    ap = argparse.ArgumentParser(description="최근 날씨 요약", epilog="지역: " + ", ".join(PLACES))
    ap.add_argument("--place", default="서울", help="지역 이름 (기본 서울)")
    ap.add_argument("--lat", type=float, help="PLACES에 없는 지역의 위도")
    ap.add_argument("--lon", type=float, help="PLACES에 없는 지역의 경도")
    ap.add_argument("--from-file", help="저장한 Open-Meteo 응답 JSON")
    ap.add_argument("--today", help="오늘 날짜 YYYY-MM-DD (시험용, 기본은 한국 시간 오늘)")
    a = ap.parse_args()

    if (a.lat is None) != (a.lon is None):
        sys.exit("--lat과 --lon은 함께 준다")
    if a.lat is None:
        if a.place not in PLACES:
            sys.exit(f"좌표를 모르는 지역: {a.place}. --lat, --lon을 함께 주거나 다음 중에서 고른다: "
                     + ", ".join(PLACES))
        lat, lon = PLACES[a.place]
    else:
        lat, lon = a.lat, a.lon

    raw = open(a.from_file, encoding="utf-8").read() if a.from_file else fetch(lat, lon)
    try:
        data = json.loads(raw)
    except ValueError:
        sys.exit(f"날씨 응답을 읽지 못함: {raw[:200]}")
    if data.get("error") or "daily" not in data:
        sys.exit(f"날씨 응답 오류: {data.get('reason') or raw[:200]}")

    today = a.today or datetime.datetime.now(KST).date().isoformat()
    print(json.dumps(summarize(data, a.place, today), ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
