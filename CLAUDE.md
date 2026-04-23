# CLAUDE.md

이 파일은 Claude Code(claude.ai/code)가 이 저장소에서 작업할 때 참고하는 가이드입니다.

## 프로젝트 개요

**영수증 지출 관리 앱** — 영수증 이미지/PDF를 업로드하면 LangChain을 통해 Upstage Vision LLM으로 자동 파싱하고, 결과를 JSON 파일에 저장하는 1일 스프린트 MVP 웹 앱. 데이터베이스 없이 파일 기반 저장만 사용한다.

- **프론트엔드**: React 18 + Vite 5 + TailwindCSS 3 + Axios
- **백엔드**: Python FastAPI + LangChain + Upstage `document-digitization-vision`
- **저장소**: `backend/data/expenses.json` (JSON 배열에 누적 저장)
- **배포**: Vercel (프론트 정적 빌드 + 백엔드 Python 서버리스)

## 개발 명령어

### 백엔드

```bash
# 저장소 루트에서 — 가상환경 생성 및 패키지 설치
python -m venv venv
source venv/bin/activate  # Windows: venv\Scripts\activate
pip install -r backend/requirements.txt

# 개발 서버 실행
uvicorn backend.main:app --reload
# Swagger UI: http://localhost:8000/docs
```

### 프론트엔드

```bash
cd frontend
npm install
npm run dev      # http://localhost:5173
npm run build    # 프로덕션 빌드 결과물 → frontend/dist/
```

### 환경변수

`.env.example` → `.env`로 복사 후 값 입력:

| 변수명 | 위치 | 비고 |
|---|---|---|
| `UPSTAGE_API_KEY` | 백엔드 | OCR 호출에 필수 |
| `VITE_API_BASE_URL` | 프론트 빌드 | 프로덕션에서는 `""`(동일 도메인 상대 경로) 사용 |
| `DATA_FILE_PATH` | 백엔드 | `VERCEL=1` 감지 시 `/tmp/expenses.json` 자동 적용 |

## 아키텍처

### 데이터 흐름

```
사용자가 영수증(JPG/PNG/PDF) 업로드
  → POST /api/upload (multipart/form-data)
  → ocr_service.parse_receipt()
      → 이미지 Base64 인코딩 (PDF는 pdf2image로 변환 후 인코딩)
      → LangChain Chain: ChatUpstage + PromptTemplate + JsonOutputParser
      → 구조화 JSON 반환
  → storage_service.append_expense() → expenses.json
  → 프론트엔드 ParsePreview(인라인 편집) → 사용자 저장 확인
  → GET /api/expenses → 대시보드 카드 목록 표시
```

### 백엔드 레이어 구조

```
backend/
├── main.py                    # FastAPI 앱, CORS 설정, 라우터 등록
├── routers/
│   ├── upload.py              # POST /api/upload
│   ├── expenses.py            # GET/DELETE/PUT /api/expenses[/{id}]
│   └── summary.py             # GET /api/summary
├── services/
│   ├── ocr_service.py         # LangChain + Upstage 연동 로직
│   └── storage_service.py     # expenses.json 읽기/쓰기 (load/save/append)
└── data/expenses.json         # 영속 저장소 (JSON 배열)
```

### 프론트엔드 페이지/컴포넌트 구조

```
frontend/src/
├── pages/
│   ├── Dashboard.jsx          # / — SummaryCard + FilterBar + ExpenseCard 그리드
│   ├── UploadPage.jsx         # /upload — DropZone → ProgressBar → ParsePreview
│   └── ExpenseDetail.jsx      # /expense/:id — ReceiptImage + EditForm + 삭제
├── components/
│   ├── DropZone.jsx           # 드래그 앤 드롭 업로드, 파일 선택 시 API 호출
│   ├── ParsePreview.jsx       # OCR 결과 인라인 편집 폼
│   ├── ExpenseCard.jsx        # 대시보드 그리드 카드
│   ├── SummaryCard.jsx        # 총 지출 / 이번달 / 카테고리별 요약
│   ├── FilterBar.jsx          # 날짜 범위 필터
│   ├── Header.jsx
│   ├── Badge.jsx              # 카테고리 색상 뱃지
│   ├── Modal.jsx              # 삭제 확인 다이얼로그
│   ├── Toast.jsx              # 3초 자동 소멸 성공/오류/정보 알림
│   └── ProgressBar.jsx        # OCR 처리 진행 표시
└── api/axios.js               # Axios 인스턴스 (baseURL: VITE_API_BASE_URL)
```

## API 엔드포인트

| 메서드 | 경로 | 설명 |
|---|---|---|
| POST | `/api/upload` | 영수증 파일 업로드 및 OCR 파싱 결과 반환 |
| GET | `/api/expenses` | 전체 지출 목록 조회; `?from=YYYY-MM-DD&to=YYYY-MM-DD` 날짜 필터 |
| DELETE | `/api/expenses/{id}` | UUID로 지출 항목 삭제 |
| PUT | `/api/expenses/{id}` | 지출 항목 부분 수정 |
| GET | `/api/summary` | 합계 통계; `?month=YYYY-MM` 월별 필터 |

## 지출 JSON 스키마

```json
{
  "id": "uuid-v4",
  "created_at": "ISO-8601 UTC",
  "store_name": "string",
  "receipt_date": "YYYY-MM-DD",
  "receipt_time": "HH:MM | null",
  "category": "식료품|외식|교통|쇼핑|의료|기타",
  "items": [{ "name": "string", "quantity": 0, "unit_price": 0, "total_price": 0 }],
  "subtotal": 0,
  "discount": 0,
  "tax": 0,
  "total_amount": 0,
  "payment_method": "string | null",
  "raw_image_path": "uploads/..."
}
```

## 주요 제약사항 및 알려진 리스크

- **Vercel 서버리스**: 파일 시스템이 비지속적 — 컨테이너 재시작 시 `expenses.json` 초기화됨. 클라이언트 `localStorage` 병행 저장 또는 Railway/Render 배포로 대응.
- **PDF 지원**: `pdf2image`는 Poppler 설치가 필요. Vercel에서는 `/tmp` 경로 사용 및 Poppler 가용성 확인 필수; 필요 시 이미지 전용 업로드로 폴백.
- **OCR 시스템 프롬프트**: LLM이 JSON만 반환하도록 명시적으로 지시해야 함. LangChain `JsonOutputParser`로 강제 파싱.
- **파일 검증**: 최대 10MB, 허용 MIME 타입 `image/jpeg`, `image/png`, `application/pdf`. 클라이언트가 아닌 업로드 라우터에서 서버 측 재검증 필수.
- **CORS**: FastAPI에서 Vercel 프론트엔드 origin을 허용해야 함. 개발 중에는 `allow_origins=["*"]` 사용 가능.

## 디자인 토큰 (TailwindCSS)

- 주요 색상: `indigo-600` / hover `indigo-700`
- 배경: `gray-50`; 카드 표면: `white`; 테두리: `gray-200`
- 오류: `red-500`; 성공: `green-500`; 경고: `amber-500`
- 폰트: `Pretendard` → 폴백 `Noto Sans KR` → 시스템 sans-serif
- 콘텐츠 최대 너비: `max-w-4xl mx-auto px-4`
- `tailwind.config.js` 커스텀 키프레임: `slide-up`, `scale-in`, `fade-in`

## 바이브 코딩 3원칙 (PRD 기반)

1. **코딩 전에 "완료 기준" 정의** — 각 기능 구현 전 체크리스트를 먼저 요청한다.
2. **새 기술 도입 전 조사 먼저** — `langchain-upstage`, `pdf2image`, Vercel Python 서버리스, Vite 환경변수 주입은 `context7`로 먼저 조사한 뒤 코드를 작성한다.
3. **버그 수정 전 원인 분석 먼저** — 에러 발생 시 수정 전에 근본 원인과 수정 방향을 먼저 설명하고 동의 후 진행한다.

### 답변은 반드시 한국어로 해야 합니다.
### 나의 git user.name은 vega2kvibe2 , git user.email vega2kvibe2@gmail.com 입니다. 