---
name: security-ticket
description: 매주 월요일 슬랙에 오는 `:shield: 오픈 소스 업데이트 알림`을 읽고 FE 저장소에 해당하는 항목을 검토해 HDIT에 보안 패치 에픽과 하위 티켓을 만드는 절차. 알림 링크를 Slack MCP로 읽기, 항목별 사용 저장소 찾기(`package.json`, `.nvmrc`, Dockerfile `FROM`, GitHub Actions `node-version`, Lambda 런타임), 런타임 노출과 빌드 전용과 해당 없음의 판정, Keycloak과 `review-bot`과 다른 팀 저장소를 빼는 범위, 지난주 티켓과 겹치는지 확인, 출시일과 배포 시점으로 티켓을 나누는 기준, 알림 발송일 기준 에픽 제목과 에픽 필드(스프린트 없음, 컴포넌트 `공통`, SP 0), `배경`에 알림 링크를 넣는 본문 구성을 포함한다. 사용자가 오픈 소스 업데이트 알림 링크나 본문을 주며 보안 패치 티켓, 보안 대응 에픽 생성을 요청할 때 사용한다.
---

# 보안 패치 티켓 지침

매주 월요일 슬랙에 오는 `:shield: 오픈 소스 업데이트 알림`에서 우리 FE 저장소에 해당하는 항목을 골라 HDIT 티켓으로 만든다. 입력은 알림 하나이고 결과는 에픽 하나와 하위 티켓들이다. 사용자는 이 요청을 매주 반복한다.

티켓 생성 기본값, 설명 초안 승인, SP 산정은 `chucoding:jira`를 호출해 따른다. 이 스킬은 그 위에 보안 알림에만 있는 검토 절차와 에픽 필드, 본문 구성을 더한다. 티켓은 사용자가 이 알림으로 티켓을 만들어 달라고 했을 때만 만든다.

## 1. 알림 읽기

- 링크가 오면 Slack MCP(`slack_read_thread` 또는 `slack_read_channel`)로 읽는다. 본문을 붙여 넣었으면 그 본문을 쓴다.
- 알림 머리에서 아래를 적어 둔다. 에픽 제목과 본문에 그대로 쓴다.
  - 발송일과 대상 기간: `2026-12-07 · 대상 기간 2026-11-30 ~ 2026-12-06`
  - 등급별 건수(Critical, High, Medium, Low)
  - `즉시 조치 필요` 항목마다 제품, CVE 번호나 사전 공지 여부, 조치 버전과 출시일
- 사전 공지(CVE 미공개) 항목은 공지가 말한 것만 옮긴다. 영향 기능이나 심각도를 추정해 적지 않는다.

## 2. 범위

검토 대상은 `/Users/hyeonseoksuh/homedot/` 아래 FE 저장소다. 2026-12-07 기준 목록과 제외 사유는 아래와 같다. 새 저장소가 생겼으면 어느 쪽인지 되묻는다.

- 대상: `hd-cloud-client`, `hd-cloud-admin`, `hd-cloud-print`, `hd-ds`, `design-tokens`
- 제외
  - Keycloak 관련 전부(`keycloak-themes-react`, Keycloak 서버 CVE). 사용자가 관리하는 범위가 아니다
  - `review-bot`. 사용자가 관리하지 않는다
  - 다른 팀 저장소 `hd-settlement-fe`, `hd-erp`, `hd-erp-2.0`. EOL Node를 쓰더라도 이 티켓에 넣지 않는다
  - BE 저장소 `homedot-cloud-api`, `rfms`. 티켓이 `[FE]` 묶음이다
- 제외한 항목은 티켓을 만들지 않고, 에픽의 `바꾸지 않는 것`에 한 줄로 남긴다.

## 3. 저장소 검토

항목마다 아래 순서로 본다. 저장소는 작업 트리가 아니라 원격 main 기준으로 읽는다. 작업 트리를 pull이나 checkout으로 바꾸지 않는다.

```bash
git -C /Users/hyeonseoksuh/homedot/<저장소> fetch origin main
git -C /Users/hyeonseoksuh/homedot/<저장소> show origin/main:<파일 경로>
```

### 3.1 쓰는 곳 찾기

| 대상 | 볼 파일 |
|------|------|
| npm 패키지(`next`, `react` 등) | `package.json`의 `dependencies`, `devDependencies`, 잠금 파일의 실제 해석 버전 |
| Node.js 런타임 | `.nvmrc`, Dockerfile `FROM`, `.github/workflows/*.yml`의 `node-version`, Lambda 런타임 설정 |
| 컨테이너 이미지 | Dockerfile `FROM` |

### 3.2 노출 판정

쓰는 저장소마다 셋 중 하나로 판정하고 판정 근거(파일과 줄)를 초안에 적는다.

- **런타임 노출**: 그 버전이 운영에서 요청을 받는다. 예: `hd-cloud-print`는 `next start`와 `node:22.x-bookworm-slim` 이미지로 서버를 띄운다
- **빌드 전용**: 빌드 환경에서만 돈다. 예: `hd-cloud-client`, `hd-cloud-admin`은 정적 zip을 Amplify에 올리므로 Node는 빌드에만 쓴다
- **해당 없음**: 그 제품을 쓰지 않거나, 취약한 기능을 쓰지 않는다. 예: Keycloak Operator CVE는 Keycloak을 Operator가 아니라 Helm과 ArgoCD(`rabyss/homedot-cloud-deploy`)로 배포하므로 해당 없음

위 예시는 2026-12-07에 확인한 사실이다. 배포 방식이 바뀌었을 수 있으므로 매주 파일로 다시 확인하고, 예시를 근거로 판정을 건너뛰지 않는다.

- `hd-cloud-print`의 Lambda(`pdf-renderer`)는 배포된 함수가 없어 대상이 아니다(HDIT-6251). 함수가 배포됐다는 근거를 찾으면 대상에 넣고 알린다.
- `hd-ds`처럼 CI가 `check-latest`로 같은 메이저의 최신을 받는 저장소는 고칠 것이 없으므로 `바꾸지 않는 것`에 적는다.

### 3.3 겹치는 티켓 확인

사전 공지로 만든 티켓은 다음 주 알림에 실제 릴리스로 다시 나온다. 새로 만들기 전에 최근 보안 에픽과 그 하위 티켓을 조회한다.

```bash
source ~/.config/homedot-worktime/config.env
curl -s -u "$JIRA_EMAIL:$JIRA_API_TOKEN" -H 'Content-Type: application/json' \
  -X POST https://rsquare.atlassian.net/rest/api/3/search/jql \
  -d '{"jql":"project = HDIT AND summary ~ \"보안\" AND created >= -60d ORDER BY created DESC","fields":["summary","status","issuetype","parent"],"maxResults":50}'
```

같은 제품, 같은 릴리스를 다루는 미완료 티켓이 있으면 새로 만들지 않고, 그 티켓 키와 상태를 보여 주며 기존 티켓에 반영할지 되묻는다. 설명 수정은 `chucoding:jira`의 `수정 전 초안 검토`를 따른다.

## 4. 티켓 나누기

- 패치 출시일이나 배포 시점이 다른 항목은 티켓을 나눈다. 예: Node.js 12/9 릴리스와 Next.js 12/15 릴리스는 따로(HDIT-8324, HDIT-8325)
- 같은 런타임의 저장소별 버전 상향은 한 티켓에 묶는다. 예: Node 22.x를 쓰는 저장소들의 `.nvmrc`와 Dockerfile 상향(HDIT-6251 선례)
- 티켓이 둘 이상이면 에픽으로 묶는다. 하나뿐이면 에픽 없이 그 티켓만 만든다
- 사전 공지 단계에서도 티켓을 만든다. 착수 시점(출시일)을 본문에 적는다

## 5. 제목

- 에픽: `[FE] <알림 발송일 yy.mm.dd> 보안 패치 대응 (<대상>)`. 예: `[FE] 26.12.07 보안 패치 대응 (Node.js, Next.js)`
  - 날짜는 월 단위가 아니라 알림 발송일이다. 알림이 주 단위로 온다(사용자 결정). 표기는 팀 정기배포 에픽(`26.12.10`)과 같다
  - `<대상>`은 제품 이름을 쉼표로 나열한다. CVE 번호가 공개된 항목은 `React CVE-2026-126187`처럼 함께 적는다(HDIT-6799)
- 하위 티켓: `[FE] <무엇을> (<릴리스 또는 버전>)`. 예: `[FE] Node.js 12/9 보안 릴리스 반영 (22.x)`, `[FE] hd-cloud-print Next.js 16.5.x 업그레이드 (12/15 보안 릴리스)`

## 6. 필드

하위 티켓은 `chucoding:jira`의 `티켓 생성` 기본값을 그대로 쓰고, 에픽에 걸도록 `parent`만 더한다. 에픽은 아래처럼 기본값 일부를 바꾼다.

| 항목 | 에픽 | 하위 티켓 |
|------|------|------|
| 이슈 유형 | `에픽` | `작업_개발` |
| 스프린트 | 넣지 않음 | 활성 스프린트 |
| 컴포넌트 | `공통` (`[{"id":"10279"}]`) | `파트 1` |
| QA수행 | 넣지 않음 | `개발` (`연결됨` 상위 티켓이 없어 `QA수행 판정` 2번) |
| SP | `0` | `chucoding:jira`의 `SP 산정` |
| 상위 | 없음 | `parent`에 에픽 키 |

- 에픽 SP는 `0`으로 넣는다(사용자 결정, 2026-12-07). 하위 티켓이 SP를 가지므로 에픽에 값을 넣으면 이중 계상된다. 비워 두면 `homedot-cloud-devteam` 폴러가 `SP IS EMPTY`인 티켓으로 보고 추정값을 넣는다(HDIT-8323에 0.24가 들어감). `0`은 묶음 티켓의 팀 관례(HDIT-2920)이고, 폴러와 `chucoding` Stop 훅(`sp-estimate-guard`)이 모두 건너뛴다.
- 에픽 SP는 `estimate_sp.py`가 아니라 `PUT /rest/api/3/issue/<에픽 키>`에 `{"fields":{"customfield_10028":0}}`로 넣는다. 그 스크립트는 산정 근거 문단을 붙이는 수단인데 에픽에는 산정이 없다. 넣기 직전에 다시 조회해 값이 이미 있으면 덮지 않고 그 값을 보고한다.
- 생성 뒤 표의 항목을 다시 조회해 확인하는 것은 `chucoding:jira`와 같다.

## 7. 본문

`chucoding:jira`의 `티켓 본문` 형식(표 없이 제목과 목록)을 따르고 절은 아래로 쓴다. 설명 초안은 생성 전에 전문을 출력해 승인받는다.

- 에픽: `배경`, `범위`, `바꾸지 않는 것`
  - `배경`: 첫 줄에 `출처: [<yy.mm.dd> 오픈 소스 업데이트 알림|<슬랙 링크>]`, 이어서 알림 발송일과 대상 기간, 대응할 릴리스, 대상 저장소
  - `범위`: 하위 티켓 하나당 한 줄
  - `바꾸지 않는 것`: 2절과 3절에서 뺀 항목과 이유
- 하위 티켓: `배경`, `변경`, `바꾸지 않는 것`
  - `배경`: 첫 줄에 에픽과 같은 출처 링크, 이어서 공지 내용(출시일, CVE 공개 여부), 저장소별 노출 판정과 근거
  - `변경`: 저장소별로 바꿀 파일과 회귀 확인 방법(빌드, vitest, 해당 화면 E2E). 출시 전 티켓이면 절 제목이나 첫 줄에 언제 공개되는 버전으로 올리는지 적는다
  - `바꾸지 않는 것`: 같은 제품을 쓰지만 이 티켓에서 고치지 않는 저장소와 이유. 없으면 절을 뺀다(HDIT-8325)
- 슬랙 링크는 사용자 요청으로 넣는다. 알림을 붙여 넣기만 해서 링크가 없으면 링크를 물어본다.

## 8. 보고

생성 보고에 아래를 적는다.

- 에픽과 하위 티켓의 키, 제목, SP
- 저장소별 판정(런타임 노출, 빌드 전용, 해당 없음)과 근거 파일
- 뺀 항목과 이유, 겹쳐서 새로 만들지 않은 티켓
- 출시일이 남은 항목의 착수 날짜
