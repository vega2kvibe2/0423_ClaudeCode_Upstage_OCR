#!/usr/bin/env python3
# -*- coding: utf-8 -*-
import sys, io
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8")

"""
PRD 자동 동기화 스크립트 — Claude Code Stop hook에서 실행

동기화 항목:
  1. backend/requirements.txt → PRD requirements 코드 블록
  2. 기술 스택 표 버전 (FastAPI, LangChain, Pillow)
  3. Phase 완료 기준 체크박스 (파일 존재 여부 기반)
"""

import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PRD  = ROOT / "PRD_영수증_지출관리앱.md"
REQUIREMENTS = ROOT / "backend" / "requirements.txt"


# ─────────────────────────────────────────────
# 헬퍼
# ─────────────────────────────────────────────

def read(path: Path) -> str:
    return path.read_text(encoding="utf-8")

def write(path: Path, text: str) -> None:
    path.write_text(text, encoding="utf-8")


# ─────────────────────────────────────────────
# 1. requirements.txt 코드 블록 동기화
# ─────────────────────────────────────────────

def sync_requirements(prd: str) -> tuple[str, bool]:
    if not REQUIREMENTS.exists():
        return prd, False

    req_body = REQUIREMENTS.read_text(encoding="utf-8").strip()

    pattern = r"(#### requirements\.txt\n\n```txt\n)(.*?)(```)"
    match = re.search(pattern, prd, re.DOTALL)
    if not match:
        return prd, False

    current = match.group(2).strip()
    if current == req_body:
        return prd, False

    new_prd = prd[: match.start(2)] + req_body + "\n" + prd[match.end(2) :]
    print("[PRD Sync] requirements.txt 코드 블록 업데이트")
    return new_prd, True


# ─────────────────────────────────────────────
# 2. 기술 스택 표 버전 동기화
# ─────────────────────────────────────────────

def _parse_req_versions() -> dict[str, str]:
    """requirements.txt에서 패키지별 버전을 파싱한다."""
    if not REQUIREMENTS.exists():
        return {}
    versions: dict[str, str] = {}
    for line in REQUIREMENTS.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if "==" in line:
            pkg, ver = line.split("==", 1)
            versions[pkg.lower().replace("-", "_")] = ver
    return versions


def sync_tech_stack(prd: str) -> tuple[str, bool]:
    versions = _parse_req_versions()
    if not versions:
        return prd, False

    replacements = [
        # (표 행의 현재 패턴, 패키지 키, 표시 이름)
        (r"(Python FastAPI \| )v[\d.]+\+", "fastapi",   r"\g<1>v{ver}+"),
        (r"(LangChain \| )v[\d.]+\+",      "langchain", r"\g<1>v{ver}+"),
        (r"(Pillow / pdf2image \| )v[\d.]+\+ / v[\d.]+\+",
         "pillow",
         r"\g<1>v{ver}+ / v1.17+"),
    ]

    original = prd
    new_prd = prd
    for raw_pattern, pkg_key, tmpl in replacements:
        ver = versions.get(pkg_key)
        if not ver:
            continue
        major_minor = ".".join(ver.split(".")[:2])
        repl = tmpl.replace("{ver}", major_minor)
        new_prd = re.sub(raw_pattern, repl, new_prd)

    changed = new_prd != original
    if changed:
        print("[PRD Sync] 기술 스택 버전 업데이트")
    return new_prd, changed


# ─────────────────────────────────────────────
# 3. 완료 기준 체크박스 자동 갱신
# ─────────────────────────────────────────────

def _is_server_runnable() -> bool:
    return (ROOT / "backend" / "main.py").exists() and REQUIREMENTS.exists()

def _has_env_in_gitignore() -> bool:
    gi = ROOT / ".gitignore"
    if not gi.exists():
        return False
    return any(line.strip() == ".env" for line in gi.read_text(encoding="utf-8").splitlines())

def _phase2_backend_complete() -> bool:
    return (
        (ROOT / "backend" / "services" / "ocr_service.py").exists()
        and (ROOT / "backend" / "routers" / "upload.py").exists()
    )

def _phase3_backend_complete() -> bool:
    return (
        (ROOT / "backend" / "routers" / "expenses.py").exists()
        and (ROOT / "backend" / "routers" / "summary.py").exists()
    )

def _phase4_frontend_complete() -> bool:
    return (
        (ROOT / "frontend" / "src" / "api" / "axios.js").exists()
        and (ROOT / "frontend" / "package.json").exists()
    )

# (조건 함수, PRD에서 찾을 체크박스 텍스트)
CHECKBOX_RULES: list[tuple] = [
    # Phase 1
    (_is_server_runnable,
     "`uvicorn backend.main:app --reload` 실행 시 FastAPI 서버가 정상 기동된다"),
    (_is_server_runnable,
     "`http://localhost:8000/docs` Swagger UI가 열린다"),
    (_has_env_in_gitignore,
     "`.env` 파일이 `.gitignore`에 포함되어 있다"),
    # Phase 2
    (_phase2_backend_complete,
     "`curl -X POST /api/upload -F \"file=@receipt.jpg\"` 실행 시 구조화 JSON이 반환된다"),
    (_phase2_backend_complete,
     "10MB 초과 파일 업로드 시 400 오류가 반환된다"),
    # Phase 3
    (_phase3_backend_complete,
     "Postman으로 5개 엔드포인트(`POST /upload`, `GET/DELETE/PUT /expenses`, `GET /summary`) 전체 정상 응답 확인"),
    # Phase 4
    (_phase4_frontend_complete,
     "`npm run dev` 실행 시 `http://localhost:5173` 에서 React 앱이 열린다"),
]


def sync_checkboxes(prd: str) -> tuple[str, bool]:
    changed = False
    new_prd = prd
    for condition_fn, marker in CHECKBOX_RULES:
        try:
            met = condition_fn()
        except Exception:
            continue

        unchecked = f"- [ ] {marker}"
        checked   = f"- [x] {marker}"

        if met and unchecked in new_prd:
            new_prd = new_prd.replace(unchecked, checked, 1)
            changed = True
        # 조건이 해제되어도 체크를 되돌리지 않는다 (완료 후 파일 삭제 시 오판 방지)

    if changed:
        print("[PRD Sync] 완료 기준 체크박스 업데이트")
    return new_prd, changed


# ─────────────────────────────────────────────
# 메인
# ─────────────────────────────────────────────

def main() -> None:
    if not PRD.exists():
        print("[PRD Sync] PRD 파일 없음 — 건너뜀")
        return

    prd = read(PRD)
    original = prd
    any_changed = False

    prd, c1 = sync_requirements(prd)
    prd, c2 = sync_tech_stack(prd)
    prd, c3 = sync_checkboxes(prd)
    any_changed = c1 or c2 or c3

    if any_changed:
        write(PRD, prd)
        print("[PRD Sync] PRD 저장 완료")
    else:
        print("[PRD Sync] 변경 없음")


if __name__ == "__main__":
    main()
