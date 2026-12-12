#!/usr/bin/env python3
"""커리어 위키 점검.

오류(종료 코드 1): frontmatter, index 누락, 깨진 링크, 근거 빈 성과, 민감 자료
경고(종료 코드 무관): 남은 CONFLICT, 60일 넘게 확인하지 않은 열린 공고

사용:
    lint.py [위키 경로]   # 생략하면 $CAREER_WIKI_DIR
"""

import datetime
import os
import re
import subprocess
import sys
from pathlib import Path

DERIVED = ["achievements", "stories", "decisions", "skills", "companies"]
LINK = re.compile(r"\[\[([^\]|#]+)(?:[|#][^\]]*)?\]\]")
STALE_DAYS = 60
SENSITIVE = Path.home() / ".claude/skills/chucoding/skills/sprint-retro/scripts/sensitive_check.py"


def frontmatter(text):
    """frontmatter 블록에서 name, description, last_checked 값 추출"""
    m = re.match(r"---\n(.*?)\n---\n", text, re.S)
    if not m:
        return None
    block = m.group(1)

    def get(key):
        km = re.search(rf"^[ \t]*{key}:[ \t]*(.+)$", block, re.M)
        return km.group(1).strip().strip("\"'") if km else ""

    return {"name": get("name"), "description": get("description"), "last_checked": get("last_checked")}


def resolve(wiki, target):
    """[[링크]] 대상이 실제 파일이나 폴더로 존재하는지 판정"""
    target = target.strip()
    m = re.fullmatch(r"(retro|jobmatch)-(\d+)-(\d+)-(\d+)", target)
    if m:
        kind, a, b, c = m.groups()
        folder, suffix = ("raw/retros", ".md") if kind == "retro" else ("raw/job-research", "채용매칭.md")
        return any(p.name.endswith(suffix) for p in (wiki / folder).glob(f"{a}_{b}_#{c} *"))
    if (wiki / target).exists() or (wiki / f"{target}.md").exists():
        return True
    return any((wiki / d / f"{target}.md").exists() for d in DERIVED)


def result_rows_missing_source(text):
    """성과 문서 결과 표에서 근거 칸이 빈 행 목록"""
    sec = re.search(r"^## 결과\n(.*?)(?=^## |\Z)", text, re.S | re.M)
    if not sec:
        return []
    bad = []
    for line in sec.group(1).splitlines():
        if not line.startswith("|") or re.match(r"^\|\s*-", line):
            continue
        cells = [c.strip() for c in line.strip().strip("|").split("|")]
        if cells[0] in ("지표", "") or len(cells) < 4:
            continue
        if not cells[-1]:
            bad.append(cells[0])
    return bad


def main():
    raw = sys.argv[1] if len(sys.argv) > 1 else os.environ.get("CAREER_WIKI_DIR", "")
    # 빈 값을 Path 로 바꾸면 현재 디렉터리가 되어 다른 저장소를 위키로 점검함
    wiki = Path(raw).expanduser() if raw.strip() else None
    if wiki is None or not (wiki / "AGENTS.md").exists():
        print("위키 경로를 찾지 못함. 인자나 CAREER_WIKI_DIR 를 확인", file=sys.stderr)
        return 2

    errors, warns = [], []
    index = (wiki / "index.md").read_text(encoding="utf-8") if (wiki / "index.md").exists() else ""
    index_links = set(LINK.findall(index))
    today = datetime.date.today()

    docs = [p for d in DERIVED for p in sorted((wiki / d).glob("*.md"))]
    for p in docs:
        rel = p.relative_to(wiki)
        text = p.read_text(encoding="utf-8")
        fm = frontmatter(text)
        if fm is None:
            errors.append(f"{rel}: frontmatter 없음")
            continue
        if fm["name"] != p.stem:
            errors.append(f"{rel}: name({fm['name']})이 파일명과 다름")
        if not fm["description"]:
            errors.append(f"{rel}: description 없음")
        if p.stem not in index_links:
            errors.append(f"{rel}: index.md 에 없음")
        if p.parent.name == "achievements":
            for row in result_rows_missing_source(text):
                errors.append(f"{rel}: 결과 표 '{row}' 행의 근거가 비어 있음")
        if p.parent.name == "companies" and "열림" in text and fm["last_checked"]:
            try:
                checked = datetime.date.fromisoformat(fm["last_checked"])
                if (today - checked).days > STALE_DAYS:
                    warns.append(f"{rel}: 열린 공고를 {(today - checked).days}일째 다시 확인하지 않음")
            except ValueError:
                errors.append(f"{rel}: last_checked 형식이 YYYY-MM-DD 가 아님")
        for n, line in enumerate(text.splitlines(), 1):
            if "CONFLICT:" in line:
                warns.append(f"{rel}:{n}: CONFLICT 남음")

    for p in docs + [wiki / "index.md", wiki / "profile.md"]:
        if not p.exists():
            continue
        for target in LINK.findall(p.read_text(encoding="utf-8")):
            if not resolve(wiki, target):
                errors.append(f"{p.relative_to(wiki)}: 깨진 링크 [[{target}]]")

    if SENSITIVE.exists():
        files = [str(p) for p in wiki.rglob("*")
                 if p.is_file() and p.suffix in (".md", ".json", ".html", ".css", ".txt")
                 and not any(part in (".git", ".private", "packs", "_templates") for part in p.relative_to(wiki).parts)]
        env = dict(os.environ, CAREER_WIKI_DIR=str(wiki))
        out = subprocess.run([sys.executable, str(SENSITIVE), *files], capture_output=True, text=True, env=env)
        errors += [f"민감 자료 {line}" for line in out.stdout.splitlines() if line.strip()]
        # 0(통과)과 1(걸림) 밖이면 점검 자체가 실패한 것이라 통과로 보지 않음
        # 1인데 걸린 줄이 없으면 예외로 죽은 것(트레이스백도 종료 코드 1)
        if out.returncode not in (0, 1) or (out.returncode == 1 and not out.stdout.strip()):
            errors.append(f"민감 자료 점검 실패(종료 코드 {out.returncode}): {out.stderr.strip()[:200]}")
    else:
        errors.append(f"{SENSITIVE} 가 없어 민감 자료 점검을 못 함")

    for e in errors:
        print(f"오류  {e}")
    for w in warns:
        print(f"경고  {w}")
    print(f"\n문서 {len(docs)}개, 오류 {len(errors)}건, 경고 {len(warns)}건")
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())
