#!/usr/bin/env python3
"""티켓별 실적 시간 계산 (SP 산정의 근거, 읽기 전용)

    python3 work_hours.py HDIT-3582 HDIT-3792
    python3 work_hours.py --json HDIT-3582

- 업무 로그(`timespent`)가 있으면 그 값을 실적으로 사용
- 없으면 changelog의 진행 구간(`개발중`, `QA_Bug`의 `진행 중`)을 근무시간으로 환산
  - 근무시간: 평일 09~12시와 13~18시, 매달 마지막 주 금요일은 09~13시
  - 공휴일: config.env의 `WORKTIME_HOLIDAYS`(쉼표로 구분한 YYYY-MM-DD)
  - 휴가: 담당자 본인의 `연차` 유형 티켓 제목(`12월4일 연차`, `반차`, `반반차`)으로 그날 상한을 0h, 4h, 6h로 줄임
  - `리뷰중` 대기와 밤, 주말은 세지 않음
- 인증은 ~/.config/homedot-worktime/config.env의 JIRA_EMAIL, JIRA_API_TOKEN. Jira에 쓰지 않음
"""

import argparse
import base64
import datetime as dt
import http.client
import json
import os
import re
import sys
import urllib.error
import urllib.parse
import urllib.request
from zoneinfo import ZoneInfo

BASE = "https://rsquare.atlassian.net"
CONFIG = os.path.expanduser("~/.config/homedot-worktime/config.env")
KST = ZoneInfo("Asia/Seoul")
KEY_RE = re.compile(r"^[A-Z][A-Z0-9]+-[0-9]+$")
# 진행 구간으로 보는 상태 (QA_Bug의 `진행 중`은 changelog에 `In Progress`로 남음)
ACTIVE = {"개발중", "진행 중", "In Progress"}
# 휴가 종류별 그날 근무 상한(시간)
LEAVE_CAP = {"연차": 0.0, "반차": 4.0, "반반차": 6.0}
LEAVE_RE = re.compile(r"(\d{1,2})\s*월\s*(\d{1,2})\s*일\s*(반반차|반차|연차)")


def read_env(path):
    """config.env의 `KEY=VALUE` 줄을 사전으로 읽음"""
    env = {}
    with open(path, encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            k, v = line.split("=", 1)
            env[k.replace("export ", "").strip()] = v.strip().strip("\"'")
    return env


class Jira:
    """Jira REST 읽기 전용 클라이언트"""

    def __init__(self, env):
        token = base64.b64encode(f"{env['JIRA_EMAIL']}:{env['JIRA_API_TOKEN']}".encode()).decode()
        self.headers = {"Authorization": "Basic " + token, "Accept": "application/json",
                        "Content-Type": "application/json"}

    def call(self, path, body=None):
        """GET, body가 있으면 POST(검색 전용)"""
        data = json.dumps(body).encode() if body is not None else None
        req = urllib.request.Request(BASE + path, data=data, headers=self.headers,
                                     method="POST" if data else "GET")
        with urllib.request.urlopen(req, timeout=30) as r:
            return json.load(r)

    def changelog(self, key):
        """상태 변경 이력 전체 (페이지를 끝까지 읽음)"""
        out, start = [], 0
        while True:
            page = self.call(f"/rest/api/3/issue/{key}/changelog?startAt={start}&maxResults=100")
            for h in page.get("values", []):
                for item in h.get("items", []):
                    if item.get("field") == "status":
                        out.append((parse_time(h["created"]), item.get("fromString"), item.get("toString")))
            start += len(page.get("values", []))
            if page.get("isLast", True) or not page.get("values"):
                return sorted(out, key=lambda x: x[0])

    def leave_days(self):
        """본인 `연차` 티켓 제목에서 {날짜: 그날 근무 상한(시간)}"""
        days, token = {}, None
        while True:
            body = {"jql": "project = HDIT AND issuetype = 연차 AND assignee = currentUser() AND created >= -400d",
                    "fields": ["summary", "created"], "maxResults": 100}
            if token:
                body["nextPageToken"] = token
            page = self.call("/rest/api/3/search/jql", body)
            for i in page.get("issues", []):
                m = LEAVE_RE.search(i["fields"].get("summary") or "")
                if not m:
                    continue
                d = leave_date(int(m.group(1)), int(m.group(2)), parse_time(i["fields"]["created"]).date())
                if d is None:
                    continue
                days[d] = min(days.get(d, 8.0), LEAVE_CAP[m.group(3)])
            token = page.get("nextPageToken")
            if not token:
                return days


def leave_date(month, day, created):
    """제목의 월, 일을 날짜로. 기본은 생성 연도이고 연초에 소급 등록한 지난 연말과 연말에 미리 등록한 내년 연초만 연도를 옮김"""
    year = created.year
    if created.month <= 3 and month >= 10:
        year -= 1
    elif created.month >= 10 and month <= 3:
        year += 1
    try:
        return dt.date(year, month, day)
    except ValueError:
        return None


def parse_time(s):
    """Jira 시각 문자열(`2026-12-09T14:34:00.000+0900`)을 KST datetime으로"""
    return dt.datetime.strptime(s, "%Y-%m-%dT%H:%M:%S.%f%z").astimezone(KST)


def last_friday(d):
    """그달 마지막 주 금요일 여부"""
    return d.weekday() == 4 and (d + dt.timedelta(days=7)).month != d.month


def windows(d, holidays):
    """그날 근무시간 창 목록 (시, 분 단위 튜플)"""
    if d.weekday() >= 5 or d in holidays:
        return []
    if last_friday(d):
        return [((9, 0), (13, 0))]
    return [((9, 0), (12, 0)), ((13, 0), (18, 0))]


def biz_seconds_by_day(a, b, holidays):
    """[a, b) 구간이 근무시간 창과 겹치는 초를 날짜별로"""
    out, d = {}, a.date()
    while d <= b.date():
        for (sh, sm), (eh, em) in windows(d, holidays):
            ws = dt.datetime(d.year, d.month, d.day, sh, sm, tzinfo=KST)
            we = dt.datetime(d.year, d.month, d.day, eh, em, tzinfo=KST)
            sec = (min(b, we) - max(a, ws)).total_seconds()
            if sec > 0:
                out[d] = out.get(d, 0) + sec
        d += dt.timedelta(days=1)
    return out


def active_intervals(changes, created, current_status, now):
    """진행 상태에 머문 구간 목록"""
    out, start = [], None
    first_status = changes[0][1] if changes else current_status
    if first_status in ACTIVE:
        start = created
    for when, _from, to in changes:
        if to in ACTIVE and start is None:
            start = when
        elif to not in ACTIVE and start is not None:
            out.append((start, when))
            start = None
    if start is not None:
        out.append((start, now))
    return out


def measure(jira, key, holidays, leave, now):
    """티켓 하나의 실적 시간"""
    f = jira.call(f"/rest/api/3/issue/{key}?fields=summary,status,created,timespent")["fields"]
    per_day = {}
    for a, b in active_intervals(jira.changelog(key), parse_time(f["created"]), f["status"]["name"], now):
        for d, sec in biz_seconds_by_day(a, b, holidays).items():
            per_day[d] = per_day.get(d, 0) + sec
    # 휴가 날은 그날 상한까지만 셈
    changelog_h = sum(min(sec / 3600, leave.get(d, 8.0)) for d, sec in per_day.items())
    logged_h = (f.get("timespent") or 0) / 3600
    # 사후 티켓처럼 진행 상태를 거치자마자 닫은 티켓은 changelog로 잴 수 없음
    source = "worklog" if logged_h > 0 else ("changelog" if changelog_h > 0 else "unmeasured")
    return {"key": key, "summary": f.get("summary"), "status": f["status"]["name"],
            "worklog_h": round(logged_h, 2), "changelog_h": round(changelog_h, 2),
            "hours": round(logged_h if logged_h > 0 else changelog_h, 2), "source": source}


# 네트워크와 응답 해석 오류 (URLError, 타임아웃, 연결 끊김은 OSError 계열)
NET_ERRORS = (OSError, http.client.HTTPException, ValueError, KeyError)


def measure_all(jira, keys, holidays, leave, now):
    """키마다 실적을 재되, 한 티켓의 404나 권한 오류로 나머지 결과를 잃지 않게 그 키만 오류 행으로 남김"""
    rows = []
    for k in keys:
        try:
            rows.append(measure(jira, urllib.parse.quote(k), holidays, leave, now))
        except NET_ERRORS as e:
            rows.append({"key": k, "summary": None, "status": None, "worklog_h": None, "changelog_h": None,
                         "hours": None, "source": "error", "error": str(e) or type(e).__name__})
    return rows


def main():
    ap = argparse.ArgumentParser(description="티켓별 실적 시간 (업무 로그 우선, 없으면 changelog 근무시간)")
    ap.add_argument("keys", nargs="+")
    ap.add_argument("--json", action="store_true", help="JSON 배열로 출력")
    args = ap.parse_args()
    bad = [k for k in args.keys if not KEY_RE.match(k)]
    if bad:
        sys.exit("키 형식 아님: " + ", ".join(bad))
    try:
        env = read_env(CONFIG)
        jira = Jira(env)
        holidays = {dt.date.fromisoformat(x.strip()) for x in (env.get("WORKTIME_HOLIDAYS") or "").split(",") if x.strip()}
    except (OSError, KeyError, ValueError) as e:
        sys.exit(f"설정 오류 ({CONFIG}): {e!r}")
    try:
        leave = jira.leave_days()
    except NET_ERRORS as e:
        sys.exit(f"Jira 조회 실패 (연차 티켓): {e}")
    rows = measure_all(jira, args.keys, holidays, leave, dt.datetime.now(KST))
    if args.json:
        print(json.dumps(rows, ensure_ascii=False, indent=1))
        return
    for r in rows:
        if r["source"] == "error":
            print(f"{r['key']}\t-\terror\t{r['error']}")
            continue
        print(f"{r['key']}\t{r['hours']}h\t{r['source']}\t(로그 {r['worklog_h']}h, changelog {r['changelog_h']}h)\t{r['summary']}")


if __name__ == "__main__":
    main()
