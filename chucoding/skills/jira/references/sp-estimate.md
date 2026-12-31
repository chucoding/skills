# SP 산정

이 문서에 없는 절 이름은 `SKILL.md`의 `절 찾기`에서 찾는다.

SP는 지난 스프린트에서 내가 실제로 쓴 시간을 근거로 직접 산정한다. 팀 플러그인(`homedot-cloud-devteam`)의 유사도 추천과 위키 MCP는 근거로 쓰지 않고, 기입에도 그 플러그인 스크립트를 쓰지 않는다. "실제 작업 시간"을 벽시계 체류 시간(밤, 주말, 리뷰 대기 포함)으로 재면 SP가 절반 이하로 매겨지므로, 실적은 아래 근무시간 기준으로만 잰다.

- SP는 이 절로만 넣는다. 팀 플러그인의 worktime 폴러(`sprint-worktime-report`의 `refresh.py`)는 SP가 빈 티켓을 유사도 추천으로 자동 추정해 채우므로, `~/.config/homedot-worktime/config.env`에 `WORKTIME_SP_ESTIMATE=0`을 두어 끈다. 폴러가 먼저 채우면 아래 4단계가 이미 있는 SP를 덮지 않아 업무 로그 비교가 아닌 추정값이 그대로 남는다. 폴러가 SP를 채워 주리라 기대고 산정을 미루지 않는다.
- 팀 플러그인 파일은 팀 공용이라 고치지 않는다. 산정 전에 `grep -Eq '^[[:space:]]*(export[[:space:]]+)?WORKTIME_SP_ESTIMATE=["]?0["]?[[:space:]]*$' ~/.config/homedot-worktime/config.env`로 설정이 있는지만 확인한다. 같은 파일에 `JIRA_API_TOKEN`이 있으므로 파일 내용을 출력하지 않는다. 종료 코드 0이면 설정이 있는 것이고, 1이면 없으므로 사용자에게 알리고 넣을지 묻는다. 2(파일 없음이나 읽기 거부)면 점검을 건너뛰고 확인하지 못했다는 사실만 보고에 남긴 채 산정을 이어 간다. 사용자가 거절하면 같은 세션에서는 다시 묻지 않는다.

- 산정 시점은 티켓 생성 직후, 생성을 보고하기 전이다. 사용자가 요청하지 않아도 수행한다. 사용자가 기존 티켓의 산정을 따로 요청할 때도 같은 절차를 따른다.
- 실적은 티켓마다 아래 순서로 정한다. 이미 매겨진 SP를 실적처럼 쓰지 않는다.
  1. **Jira 업무 로그**(`timespent`)가 있으면 그 값이다. 사람이 고친 값일 수 있어 가장 정확하다.
  2. 없으면 changelog의 진행 구간(`개발중`, `QA_Bug`의 `진행 중`)을 근무시간으로 환산한 값이다. 평일 09~12시와 13~18시(매달 마지막 주 금요일은 09~13시)만 세고, 공휴일(`config.env`의 `WORKTIME_HOLIDAYS`)은 빼며, 본인 `연차` 티켓 제목의 연차, 반차, 반반차 날은 그날 0h, 4h, 6h까지만 센다. `리뷰중` 대기는 세지 않는다.
  3. 진행 상태를 거치자마자 닫은 사후 티켓처럼 둘 다 0이면 측정 불가로 보고 근거에서 뺀다.
- changelog 값은 여러 티켓을 나란히 열어 둔 날을 티켓마다 온전히 세므로 실제보다 크게 나올 수 있다. 닮은 티켓을 고를 때 업무 로그가 있는 티켓을 먼저 쓰고, changelog 값만 있는 티켓은 그 점을 감안해 근거에 출처(`changelog`)를 함께 적는다.
- 실적은 `scripts/work_hours.py`로 잰다. 읽기만 하고 Jira에 쓰지 않는다. 개발완료 처리 때 업무 로그를 따로 기입하지 않는다.
- 환산은 **1 SP = 8시간**이고, 순수 예상 시간에 **여유 15%**를 더해 `예상 시간 × 1.15 ÷ 8`로 계산한다. 과거 티켓의 SP 대비 시간 비율을 새로 도출하지 않는다. 최소 0.13 SP(1시간)를 하한으로 두고 소수 둘째 자리로 반올림한다.

### 절차

1. **실적 후보를 모은다.** 지난 스프린트에서 내가 맡은 HDIT 개발 티켓을 조회한다. `[데일리 스크럼]`, `[회의]` 제목과 연차 유형은 뺀다.

   ```bash
   source ~/.config/homedot-worktime/config.env   # JIRA_EMAIL, JIRA_API_TOKEN
   printf 'user = "%s:%s"\n' "$JIRA_EMAIL" "$JIRA_API_TOKEN" | curl -s -K - -H 'Content-Type: application/json' \
     -X POST https://rsquare.atlassian.net/rest/api/3/search/jql \
     -d '{"jql":"project = HDIT AND assignee = currentUser() AND sprint in closedSprints() AND issuetype in (작업_개발, 버그_개발, QA_Bug) AND updated >= -90d ORDER BY updated DESC","fields":["summary","timespent","issuetype"],"maxResults":100}'
   ```

   응답의 `nextPageToken`이 있으면 같은 요청에 넣어 다음 페이지를 받는다.

2. **닮은 티켓을 고른다.** 산정 대상의 제목과 설명을 읽고, 작업 종류(화면 수정, 공통 컴포넌트, 문서와 지침, 조사)와 범위가 비슷한 티켓을 2~3건 고른다. 제목만으로 애매하면 그 티켓의 설명을 조회해 범위를 대조한다. 고른 티켓의 실적을 잰다.

   ```bash
   /usr/bin/python3 ~/.claude/skills/chucoding/skills/jira/scripts/work_hours.py HDIT-3582 HDIT-3792
   ```

   출력은 티켓마다 실적 시간, 출처(`worklog`, `changelog`, `unmeasured`, `error`), 두 값이다. `unmeasured`인 티켓은 다른 티켓으로 바꾸고, `error`면 그 사유를 보고 조회 권한이나 키를 확인한다. 계산 규칙을 바꾸면 같은 폴더의 `work_hours.test.py`를 함께 고치고 돌린다.
3. **예상 시간을 정한다.** 닮은 티켓의 실적 시간을 기준으로, 대상 티켓과 범위가 다른 만큼 더하거나 뺀다. 단계별(예: 구현, 경계 처리, E2E, 리뷰 대응)로 나눠 합산한다.
4. **다시 조회한다.** 넣기 직전에 `GET /rest/api/3/issue/<키>?fields=assignee,customfield_10028,timetracking,description`로 다시 읽는다. SP 칸(`customfield_10028`)에 이미 값이 있으면 덮지 않고 그 값을 보고한다. 생성 직후 비어 있던 칸을 사용자가 먼저 채울 수 있다. SP는 계획값이라 한 번 들어가면 덮지 않는다. 담당자가 내가(`GET /rest/api/3/myself`의 accountId) 아니면 넣지 않는다.
5. **기입한다.** 4단계 응답으로 만든 payload를 `PUT /rest/api/3/issue/<키>` 한 번으로 보낸다. 넣는 것은 세 가지다.
   - SP `customfield_10028`: 산정한 값
   - 원래 추정 시간 `timetracking.originalEstimate`: `SP × 8`시간을 소수 둘째 자리로 반올림한 `"<시간>h"`. `timetracking.originalEstimateSeconds`가 이미 있으면 넣지 않는다.
   - 설명 `description`: 4단계에서 읽은 ADF의 `content` 끝에 근거 문단(`paragraph` 하나)을 덧붙인 전체. 설명 전체를 덮어쓰는 필드라 기존 노드는 그대로 두고 끝에만 더한다. 설명이 비어 있으면 그 문단 하나로 된 `doc`을 넣는다.

   근거에는 참고한 티켓 키와 그 실적 시간(changelog 값이면 출처 표시), 단계별 시간과 합계를 남긴다. 예: `참고 HDIT-3582(2.4h), HDIT-3792(1.0h, changelog). 구현 2h + E2E 0.5h + 리뷰 대응 0.5h = 3h → 0.43 SP`

   근거 문구는 참고 티켓 제목처럼 외부에서 온 글자를 담을 수 있으므로 셸 인자로 넘기지 않는다. Write 도구로 `<스크래치패드>/sp-note-<티켓키>.txt`에 쓰고 아래 스크립트가 파일로 읽는다. 키는 `^[A-Z][A-Z0-9]+-[0-9]+$`, SP는 숫자일 때만 넣는다. 스크립트는 들여쓰기 없이 그대로 실행한다. heredoc 종료 줄(`PY`)과 파이썬 본문이 들여쓰기되면 실행되지 않는다.

```bash
(
set -a; . ~/.config/homedot-worktime/config.env; set +a
B=https://rsquare.atlassian.net/rest/api/3; KEY='<티켓키>'; SP='<SP>'; D='<스크래치패드>'
[[ "$KEY" =~ ^[A-Z][A-Z0-9]+-[0-9]+$ ]] || { echo "키 형식 아님: $KEY"; exit 1; }
[[ "$SP" =~ ^[0-9]+(\.[0-9]+)?$ ]] || { echo "SP가 숫자 아님: $SP"; exit 1; }
# 자격 증명은 셸 내장 printf로 stdin 설정에 넣어 curl 인자(argv)에 남기지 않음
jc() { printf 'user = "%s:%s"\n' "$JIRA_EMAIL" "$JIRA_API_TOKEN" | curl -sS -K - "$@"; }
jc --fail-with-body "$B/myself" > "$D/me.json" || exit 1
jc --fail-with-body "$B/issue/$KEY?fields=assignee,customfield_10028,timetracking,description" > "$D/sp-$KEY.json" || exit 1
python3 - "$D/me.json" "$D/sp-$KEY.json" "$SP" "$D/sp-note-$KEY.txt" > "$D/sp-$KEY-put.json" <<'PY' || exit 1
import json, sys
me = json.load(open(sys.argv[1]))["accountId"]
f = json.load(open(sys.argv[2]))["fields"]
sp, note = float(sys.argv[3]), open(sys.argv[4], encoding="utf-8").read().strip()
if not note:
    sys.exit("근거 문구가 비어 있음")
if (f.get("assignee") or {}).get("accountId") != me:
    sys.exit("담당자가 내가 아님")
if f.get("customfield_10028") is not None:
    sys.exit("SP가 이미 있음: %s" % f["customfield_10028"])
fields = {"customfield_10028": sp}
if not (f.get("timetracking") or {}).get("originalEstimateSeconds"):
    fields["timetracking"] = {"originalEstimate": f"{round(sp * 8, 2)}h"}
doc = f.get("description") or {"type": "doc", "version": 1, "content": []}
doc["content"] = list(doc.get("content") or []) + [
    {"type": "paragraph", "content": [{"type": "text", "text": note}]}]
fields["description"] = doc
print(json.dumps({"fields": fields}, ensure_ascii=False))
PY
jc -X PUT -H 'Content-Type: application/json' --data @"$D/sp-$KEY-put.json" -w '%{http_code}\n' "$B/issue/$KEY"
rm -f "$D/sp-note-$KEY.txt"
)
```

   응답이 204가 아니면 재시도하지 않는다. 204면 세 필드를 다시 조회해 넣은 값과 같은지 확인한다.

### 예외

- AX처럼 SP 필드가 없는 다른 팀 저장소 티켓은 산정하지 않는다. 근거는 `다른 팀 저장소 티켓`에 있다.
- 하위 티켓을 묶는 에픽은 산정하지 않고 SP `0`을 넣는다. 하위 티켓의 SP와 이중 계상되기 때문이다. 절차는 `chucoding:security-ticket`의 `6. 필드`에 있다.
- 닮은 티켓을 찾지 못하면 비교한 건수와 닮은 티켓이 없다는 사실을 사용자에게 그대로 밝힌다. 이어서 단계별 예상 시간을 직접 나눠 합산해 같은 환산으로 넣고, 단계별 시간과 합계, 닮은 티켓이 없었다는 사실을 보고에 남긴다.
- 기입하지 못하면(`PUT` 실패, 담당자가 내가 아니라 건너뜀 등) 키와 사유를 보고의 `하지 않은 것`에 남긴다. `chucoding` 플러그인의 Stop 훅이 이 세션에서 만든 HDIT 티켓의 SP가 비어 있으면 키마다 한 번 턴 종료를 막는다.
- 이 사용자 작업에서는 위키 jira 스킬의 쪼개기 기준(추정 SP 1 이상)과 팀 플러그인이 붙이던 `쪼개기검토` 라벨 기준(3 SP 초과)을 적용하지 않는다. SP가 커도 쪼개자고 제안하지 않고, `쪼개기검토` 라벨을 근거로 티켓을 나누지 않는다. 두 기준은 팀 공용이라 이 스킬에서 고치지 않는다.
