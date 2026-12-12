#!/usr/bin/env python3
"""커리어 위키에 커밋할 파일의 민감 자료 점검.

규칙은 ../references/sensitive.md 참고. 걸린 줄이 있으면 종료 코드 1.

사용:
    sensitive_check.py <파일> [<파일> ...]

차단 목록:
    $CAREER_WIKI_DIR/.private/denylist.txt (한 줄에 하나, # 주석)
"""

import os
import re
import sys
from pathlib import Path

# 회사 내부 서비스 도메인. 공개 채용 공고 URL은 통과시키기 위해 허용 목록이 아닌 차단 목록 방식
INTERNAL_URL = re.compile(
    r"https?://[^\s)>\]|`\"']*("
    r"atlassian\.net|notion\.so|notion\.site|app\.notion\.com|slack\.com|datadoghq|"
    r"figma\.com|github\.com/dev-rsquare|homedot|rsquare|amazonaws\.com|"
    r"localhost|127\.0\.0\.1|swagger"
    r")[^\s)>\]|`\"']*",
    re.I,
)

PATTERNS = [
    ("사내 URL", INTERNAL_URL),
    ("이메일", re.compile(r"[\w.+-]+@[\w-]+\.[\w.-]+")),
    ("토큰/키", re.compile(
        r"gh[opsu]_[A-Za-z0-9]{20,}|AKIA[0-9A-Z]{16}|xox[abpr]-[\w-]+|"
        r"sk-[A-Za-z0-9]{20,}|eyJ[\w-]{10,}\.[\w-]{10,}\.[\w-]+"
    )),
    ("Jira 계정 ID", re.compile(r"\b\d{6}:[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}\b")),
    ("AWS 호스트", re.compile(r"[\w.-]+\.(rds|s3|elb|cache)\.[\w.-]*amazonaws\.com|\bcfzqkrob2juu\b", re.I)),
    ("내부 IP", re.compile(r"\b(10\.\d{1,3}|172\.(1[6-9]|2\d|3[01])|192\.168)\.\d{1,3}\.\d{1,3}\b")),
    # 단어 중간 매칭("결재함과 선임")을 막으려 앞쪽 한글 경계 요구
    ("이름 호칭", re.compile(
        r"(?<![가-힣])(?!(?:패키지|태스크|윈도우|파일|버전|상태|프로젝트|커뮤니티|고객|입주민|관리자)\s?)"
        r"[가-힣]{2,3}(?:님|\s?책임(?![가-힣])|\s?(?:선임|매니저|팀장|파트장|수석)(?:이|은|는|과|와|께|의|에게|님)?(?![가-힣]))"
    )),
]

OK_MARK = "sensitive-ok:"


def load_denylist():
    """차단 목록 파일에서 검사할 말 목록 로드"""
    wiki = os.environ.get("CAREER_WIKI_DIR")
    if not wiki:
        return []
    path = Path(wiki).expanduser() / ".private" / "denylist.txt"
    if not path.exists():
        return []
    words = []
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if line and not line.startswith("#"):
            words.append(line)
    return words


def check(path, denylist):
    """파일 하나의 걸린 줄 목록 반환"""
    hits = []
    try:
        text = Path(path).read_text(encoding="utf-8")
    except (UnicodeDecodeError, IsADirectoryError, FileNotFoundError):
        return hits
    for no, line in enumerate(text.splitlines(), 1):
        if OK_MARK in line:
            continue
        for label, pat in PATTERNS:
            for m in pat.finditer(line):
                hits.append((path, no, label, m.group(0)))
        for word in denylist:
            if word in line:
                hits.append((path, no, "차단 목록", word))
    return hits


def main(argv):
    if len(argv) < 2:
        print(__doc__)
        return 2
    denylist = load_denylist()
    hits = []
    for p in argv[1:]:
        hits.extend(check(p, denylist))
    for path, no, label, value in hits:
        print(f"{path}:{no}: {label}: {value[:80]}")
    if hits:
        print(f"\n민감 자료 의심 {len(hits)}건. references/sensitive.md 기준으로 고치거나, "
              f"오탐이면 줄 끝에 <!-- {OK_MARK} <이유> --> 를 붙인다.", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
