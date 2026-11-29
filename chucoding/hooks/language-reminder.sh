#!/bin/sh
# UserPromptSubmit, PostToolUse 훅
# 마지막 사용자 메시지 뒤 첫 도구 호출부터, 그리고 영어 하네스 메시지가 들어오면 응답 언어 리마인더를 컨텍스트에 주입
#
# language 설정 적용 뒤에도 도구 호출 뒤 응답의 영어 비율이 남았고,
# 사용자 메시지 뒤 도구 결과 수가 늘수록 높아졌음
# (HDIT-6084, 2026-11-12 측정: 1개 뒤 6%, 4~7개 뒤 16%, 16개 이상 뒤 21%)
# 작업 중간에 끼어든 하네스 메시지 직후에는 같은 도구 횟수에서 영어 비율이 절반 가까이로 낮았으므로,
# 지시를 실패 지점 가까이 다시 넣는 방식을 먼저 시험함
# 처음 기준은 영어 비율이 뛰기 시작한 4~7개 구간에 맞춘 도구 호출 4회
#
# 2차 재측정(HDIT-6084, 2026-11-29. 훅 전 11-05~11-12 세션과 훅 후 11-12~11-29 세션 비교, 오케스트레이션 알림 턴 제외)
#   도구 결과 수별 영어 비율(훅 전 → 훅 후): 1개 6.0→9.7%, 2~3개 7.9→12.1%, 4~7개 15.5→12.0%, 8~15개 18.3→13.0%, 16개 이상 21.1→19.2%
#   리마인더를 받은 4~15개 구간은 리마인더 없는 1~3개 구간의 상승분을 감안하면 약 -8~-9%p
#   리마인더 없는 1~3개 구간(10~12%)이 리마인더를 받는 4~7개 구간(12%)과 비슷해져 4회 기준의 근거가 더는 맞지 않음
#   그래서 기준을 1회로 낮춰 첫 도구 호출부터 주입
# 도구 0회 응답(영어 11.4%)은 PostToolUse 로 닿지 않으며 이번 범위에 넣지 않음
#
# 기준 이상이면 주기를 두지 않고 도구 호출마다 주입함(2차 재측정 뒤에도 유지)
# 끼어든 메시지의 효과가 바로 다음 응답에서 관측됐고, 주기를 두면 그 사이 호출에서 다시 멀어지기 때문
# 비용은 호출당 약 60토큰이라 도구 50회 연쇄에서도 약 3천 토큰. 효과를 재측정할 때 주기 조정 여부를 함께 판단
#
# 영어 하네스 메시지 턴 예외
# Orca 오케스트레이션 알림은 영어 문장이 사용자 메시지로 들어오고, 그 턴은 도구를 1~2회만 써서 기준이 4회이던 때는 기준에 닿지 않았음
# 2026-11-26~29 HDIT-7029 오퍼레이터 세션에서 영어로 나간 답은 모두 이 알림 턴이었고, 도구 4회 이상 턴은 한국어였음
# 그래서 알림 턴은 UserPromptSubmit 에서 리마인더를 바로 넣고, 횟수를 기준값으로 두어 첫 도구 호출부터 PostToolUse 리마인더를 붙임
# 기준이 1회인 지금은 횟수를 0으로 두어도 첫 도구 호출부터 붙으므로 PostToolUse 동작은 일반 턴과 같음. 기준을 다시 올릴 때를 위해 유지
# 도구 호출 전 첫 응답에 닿는 것은 UserPromptSubmit 리마인더뿐이므로 알림 턴 예외 자체는 계속 필요
# 작업 중 끼어든 알림도 queued_command 로 UserPromptSubmit 을 거치고, prompt 에는 알림 원문만 들어옴
# 화면의 "The user sent a new message while you were working:" 문장은 prompt 에 없으므로 판정 패턴에서 제외
# (2026-11-29 transcript 실측: hdit-7209-owner-type 세션의 queued_command 직후 UserPromptSubmit 훅 실행 기록)
#
# 사용법
#   sh language-reminder.sh reset   UserPromptSubmit 에서 세션별 도구 횟수를 0으로 되돌림, 하네스 메시지면 리마인더 출력
#   sh language-reminder.sh         PostToolUse 에서 횟수를 올리고 기준 이상이면 리마인더 출력

# 첫 도구 호출부터 주입하는 기준
# 1차 측정 때 영어 비율이 뛰기 시작한 4~7개 구간에 맞춘 4회였으나,
# 2차 재측정에서 리마인더 없는 1~3개 구간이 4~7개 구간과 비슷해져 1회로 낮춤(HDIT-6084, 2026-11-29)
THRESHOLD=1

# 영어 하네스 메시지 판정 패턴(grep -E, stdin JSON 원문에 적용)
# prompt 값의 시작에 고정해 알림 문장을 인용한 한국어 프롬프트는 걸리지 않게 함
# 실제 원문: You have 1 orchestration message. Run `orca orchestration check --terminal <handle>`.
HARNESS_PROMPT_PATTERN='"prompt"[[:space:]]*:[[:space:]]*"You have [0-9]+ orchestration messages?\.'

REMINDER_TEXT='응답 언어 리마인더: 도구 호출 사이의 진행 안내와 중간 보고, 최종 보고 모두 한국어로 쓴다. 코드, 경로, 식별자는 원문을 유지한다.'

input=$(cat 2>/dev/null)

# 하네스 메시지 리마인더는 상태 파일과 무관하게 출력해 session_id 가 없어도 첫 응답에 적용
is_harness=0
if [ "$1" = "reset" ] && printf '%s' "$input" | grep -Eq "$HARNESS_PROMPT_PATTERN"; then
  is_harness=1
  printf '{"hookSpecificOutput":{"hookEventName":"UserPromptSubmit","additionalContext":"%s"}}\n' "$REMINDER_TEXT"
fi

session_id=$(printf '%s' "$input" \
  | sed -n 's/.*"session_id"[[:space:]]*:[[:space:]]*"\([^"]*\)".*/\1/p' \
  | head -1 \
  | tr -cd 'A-Za-z0-9-')
[ -n "$session_id" ] || exit 0

state_dir="${TMPDIR:-/tmp}/claude-language-reminder"
mkdir -p "$state_dir" 2>/dev/null || exit 0
state="$state_dir/$session_id"

if [ "$1" = "reset" ]; then
  if [ "$is_harness" -eq 1 ]; then
    printf '%s' "$THRESHOLD" > "$state" 2>/dev/null
  else
    printf '0' > "$state" 2>/dev/null
  fi
  exit 0
fi

count=$(cat "$state" 2>/dev/null)
case "$count" in
  ''|*[!0-9]*) count=0 ;;
esac
count=$((count + 1))
printf '%s' "$count" > "$state" 2>/dev/null

[ "$count" -ge "$THRESHOLD" ] || exit 0

printf '{"hookSpecificOutput":{"hookEventName":"PostToolUse","additionalContext":"%s"}}\n' "$REMINDER_TEXT"
exit 0
