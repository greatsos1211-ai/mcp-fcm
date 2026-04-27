# MCP-FCM 학습 노트 — Q&A 정리

> **작성**: 2026-04-27 · 정승혜 (FCM 리더)
> **주제**: MCP 아키텍처, AI 개념, SAP 통합 — IT 팀장·SAP 개발자가 AI를 이해하기 위한 학습 기록
> **출처**: FCM AI PoC 세션 (Open WebUI + Ollama + mcp-fcm + SAP CEQ)

## 목차

1. [AI 핵심 개념 9가지](#1-ai-핵심-개념-9가지)
2. [MCP 아키텍처 — SSE vs Streamable HTTP](#2-mcp-아키텍처--sse-vs-streamable-http)
3. [왜 서버가 필요한가 — 스크립트 vs 서버](#3-왜-서버가-필요한가--스크립트-vs-서버)
4. [자연어 → SAP 전표 전체 흐름](#4-자연어--sap-전표-전체-흐름)
5. [하드코딩 → 자연어 변환 시 무엇이 변하나](#5-하드코딩--자연어-변환-시-무엇이-변하나)
6. [mcp-fcm 소스 코드 분석](#6-mcp-fcm-소스-코드-분석)
7. [Hexagonal 리팩토링 — Function Group 분리 패턴](#7-hexagonal-리팩토링--function-group-분리-패턴)
8. [맥락 이해력 5-Layer 전략](#8-맥락-이해력-5-layer-전략)
9. [RAG 본질 — 벡터DB와 임베딩](#9-rag-본질--벡터db와-임베딩)
10. [LoRA Fine-tuning 깊이 보기](#10-lora-fine-tuning-깊이-보기)
11. [학습 순서 추천](#11-학습-순서-추천)
12. [부록 — 참고 자료](#12-부록--참고-자료)

---

## 1. AI 핵심 개념 9가지

| 용어 | 한 줄 정의 | SAP 비유 / 예시 |
|---|---|---|
| **LLM** | AI가 자연어를 이해·응답하는 핵심 엔진 (예: ChatGPT, Claude). 본 PoC는 **로컬 실행** → 데이터 외부 유출 0 | — |
| **35B / 70B** | AI 모델 파라미터 수 (Billion). 35B = 350억개. 클수록 똑똑하나 메모리·GPU 더 필요 | — |
| **Ollama** | 로컬 PC에서 LLM을 무료로 실행하는 도구 (오픈소스) | SAP에서 RFC를 받는 SAP Gateway 같은 게 LLM 측에 있는 것 |
| **Open WebUI** | Ollama용 채팅 화면 (ChatGPT 같은 UI). 오픈소스, 사내 PC | SAP GUI |
| **MCP** (Model Context Protocol) | AI ↔ 다른 시스템(SAP) 표준 통신 규약. Anthropic 2024 발표, 업계 표준화 중 | **SAP의 BAPI 표준** — 어디서든 같은 호출 패턴 |
| **mcpo** | MCP를 일반 REST API로 변환하는 브리지. Open WebUI가 MCP를 직접 못 쓰므로 중간에 위치 | RFC Gateway → SOAP/REST 변환기 |
| **RAG** (Retrieval Augmented Generation) | "답할 때 회사 매뉴얼 보고 답해" — 자료 검색 후 AI에게 참고용으로 주입. **환각 차단 + 출처 추적** | 신입 직원이 매뉴얼 옆에 두고 답변 |
| **LoRA** (Low-Rank Adaptation) | "회사 데이터로 가볍게 추가 학습" — 베이스 35B 모델 + 200MB 어댑터 = 회사 전용 모델 | **SAP BADI Enhancement** (표준 안 건드리고 회사 로직만 추가) |
| **GPU** | AI 추론용 가속 칩. NVIDIA A100/H100 = 데이터센터급 (1,500만~5,000만원). Mac Studio M4 Ultra = 통합 메모리 192GB까지 | — |

---

## 2. MCP 아키텍처 — SSE vs Streamable HTTP

### 중요 정정

- **잘못된 인식**: "mcp-fcm은 SSE로 되어 있다"
- **실제**: `server.py:442` `mcp.run(transport="streamable-http")` — **Streamable HTTP** 사용

### 트랜스포트 비교

| 트랜스포트 | 시기 | 특징 | 사용처 |
|---|---|---|---|
| **stdio** | MCP 초기 | 표준 입출력. 로컬 프로세스 통신 | Claude Desktop 등 |
| **SSE** (Server-Sent Events) | 2024년 초~중 | HTTP 단방향 스트리밍 + 별도 POST 엔드포인트. **deprecated 추세** | 구버전 호환 |
| **Streamable HTTP** | MCP 2024-11-05 spec | **단일 엔드포인트**, 양방향 가능, 세션 stateful | **mcp-fcm 사용** |

### 결론

mcp-fcm은 **이미 최신 트랜스포트** 사용 중. 유지보수·확장성 관점에서 옳은 선택.

> 로그(`mcp_fcm.log`)에 "Closing SSE writer"가 보이는 건 Streamable HTTP **내부 구현**이 SSE 메커니즘을 일부 사용하는 흔적. 외부 프로토콜은 Streamable HTTP.

---

## 3. 왜 서버가 필요한가 — 스크립트 vs 서버

### 핵심 한 줄

> **MCP가 클라이언트-서버 모델이고, 멱등성 캐시·CSRF·도구 목록 등 "계속 유지해야 할 상태"가 있기 때문.**

### 비교

| 구분 | 스크립트 | 서버 |
|---|---|---|
| 비유 | **한 번 쓰는 메모지** | **콜센터 직원** (자리 지키고 전화 받음) |
| 실행 | `python script.py` → 결과 → 끝 | `python server.py` → **계속 대기** |
| 호출 | 본인이 cmd에서 | 다른 프로세스가 네트워크로 |
| 상태 | 매번 새로 (휘발) | 메모리에 유지 |
| 동시 처리 | 1건 | 여러 요청 병렬 |

### ABAP 비유 — 가장 명확

| ABAP | mcp-fcm |
|---|---|
| ABAP 리포트 (SE38) — `SUBMIT` 한 번 실행 | 스크립트 |
| **ABAP RFC 함수** (SE37, Remote-enabled) — 다른 시스템이 부를 수 있게 등록 | **mcp-fcm 서버** |
| **SAP RFC Gateway** — 외부 호출의 입구 | **포트 8091 (Streamable HTTP 입구)** |
| 다른 SAP가 RFC 호출 | LLM이 mcp-fcm 호출 |

→ **mcp-fcm 서버 ≈ ABAP RFC 함수가 등록된 SAP Gateway**.

### 서버가 "지키는" 것들

| 항목 | 의미 |
|---|---|
| 포트 8091 | LLM이 들어올 입구 |
| 등록된 도구 목록 | 2개 도구 schema 메모리 보관 |
| 멱등성 캐시 | 24시간 내 BELNR 중복 차단 |
| CSRF 토큰 | SAP 토큰 재사용 (만료 시 재발급) |
| 로깅 | TOOL CALL 진입·진출 추적 |

### 매번 스크립트 실행하면 안 되는 이유

| 문제 | 발생 |
|---|---|
| 시작 시간 5초 (Python import 등) | 매번 사용자 5초 대기 추가 |
| 멱등성 캐시 휘발 | 같은 client_ref_id 재호출 시 BELNR 또 발번 = 사고 |
| CSRF 토큰 매번 재발급 | SAP 부하 + 지연 |
| 동시 호출 불가 | 1명씩 처리 |
| LLM이 도구 발견 불가 | ListToolsRequest 받을 곳 없음 |

---

## 4. 자연어 → SAP 전표 전체 흐름

### A. 서버 시작 — **한 번만** (개발자가 `python server.py` 입력)

```
[T=0초]   python server.py 입력
          ↓
[T=0.1초] Python 인터프리터 시작
          ├ import json, logging, time
          ├ from mcp.server.fastmcp import FastMCP   ← MCP SDK 로드
          └ from odata_client import ODataClient     ← ⭐ odata_client.py 한 번 로드
          ↓
[T=0.5초] 로깅 설정 (server.py:19~37)
          └ logs/mcp_fcm.log 파일 열림
          ↓
[T=0.6초] FastMCP 인스턴스 생성 (line 56~65)
          └ host=127.0.0.1, port=8091
          ↓
[T=0.7초] @mcp.tool() 데코레이터가 함수 등록
          ├ post_fi_card_expense (line 84)
          └ post_check_login (line 283)
          ↓
[T=1.0초] mcp.run(transport="streamable-http") (line 442)
          └ uvicorn 서버 시작 → 포트 8091 대기
          ↓
[T=1.0~∞] ⏳ HTTP 요청 들어올 때까지 무한 대기
          (config_test.json은 아직 안 읽음! ⭐)
```

### B. 사용자 한 번 발화 — **반복**

```
[T=10:00] 현업이 Open WebUI에 입력
          "사번 11221024가 ... 77000원 결제했어. 전표 생성해줘."
          ↓
[T=10:01] Open WebUI → Ollama (qwen3.5:35b) 추론
          ↓
[T=10:02] LLM이 도구 목록 요청 → ListToolsRequest → mcpo → mcp-fcm
          ← server.py가 등록된 2개 도구 schema 응답
          ↓
[T=10:50] LLM 매칭 → CallToolRequest({pernr, doc_date, amount, merchant})
          ↓
[T=10:51] ⭐ post_fi_card_expense 함수 진입 (server.py:84)
          ├ Step 1. 입력 정규화 + UUID 생성 (line 119~126)
          │   └ client_ref_id = "36c3b00d-..."
          ├ Step 2. 비즈니스 필드 결정 (line 142~179)
          │   └ Bukrs="1200", Lifnr="0000501383" (PoC 하드코딩)
          │   └ Wrbtr=77000, Wmwst=7000 (계산)
          ├ Step 3. ⭐ load_test_config() (line 184)
          │   └ config_test.json **여기서 처음 읽음** ⭐
          ├ Step 4. ODataClient(host, ...) 생성 (line 197~198)
          │   └ httpx.AsyncClient 인스턴스화
          ├ Step 5. ⭐ await sap.post(path, fields) (line 219)
          │   └ odata_client.py:71의 post() 진입
          │       ├ fetch_csrf() — HEAD 요청으로 토큰
          │       └ httpx → SAP HTTPS POST + body
          │           ← {"d":{"Belnr":"3100000034","MsgType":"S"}}
          ├ Step 6. 응답 파싱 + 멱등성 캐시 저장 (line 242~247)
          └ 마크다운 문자열 return
          ↓
[T=10:52] 마크다운 → mcpo → Open WebUI → LLM
          ↓
[T=10:55] LLM이 한국어로 정리 → "전표 3100000034 생성 완료..."
          ↓
[T=10:56] 사용자 화면 표시
```

### 헷갈리기 쉬운 포인트

| 헷갈림 | 진실 |
|---|---|
| "server.py → odata_client.py 읽고 올라간다?" | ❌ — `import`는 서버 시작 시 **한 번만**. 호출은 도구 실행 시마다 |
| "config.json은 언제?" | 🟢 **매 도구 호출마다** 다시 읽음 (line 184). 운영 시는 시작 시 한 번만 캐시 권장 |
| "프로그램이 어떻게 시작?" | 🟢 `python server.py` → uvicorn 서버 시작 → 8091 대기 → HTTP 요청 도착 시마다 함수 호출 |

---

## 5. 하드코딩 → 자연어 변환 시 무엇이 변하나

### "75필드 4-Layer" 다시 보기

| 분류 | 개수 | 채우는 곳 | 자연어 영향 |
|---|:---:|---|---|
| **현업 발화에서 추출** | 4개 | 사용자가 말한 사번/일자/금액/가맹점 | ✅ 변함 |
| **하드코딩 (PoC)** | 5개 | server.py:73~81 (Lifnr/Hkont/Kostl/Mwskz/Bukrs) | ❌ 자연어로 못 받음 |
| **자동 계산** | 4개 | 부가세 1/11, 회계연도 등 | ❌ 룰로 결정 |
| **시스템 자동** | 나머지 | EntryDate, User 등 | ❌ 자동 |

### 현실적 — Phase 4의 진짜 답은 **룰 lookup**

> 현업이 "**계정코드 51107011**"을 외워서 말하지 않습니다. **"스타벅스"** 라고 말하면 서버가 알아서 G/L 결정해야 함.

| 하드코딩 (현재) | Phase 4 변화 |
|---|---|
| `Bukrs="1200"` (회사코드) | **사번 → HR 테이블** lookup |
| `Lifnr="0000501383"` (카드사) | **사번 → ZCARD_MASTER** lookup |
| `Kostl="M003"` (코스트센터) | **사번 → 부서 → 코스트센터** lookup |
| `Hkont="0051107011"` (G/L) | **가맹점 → ZTFI_ACCT_RULE** 룰 결정 |
| `Mwskz="V5"` (세금코드) | **가맹점 + 거래유형** 룰 결정 |

→ 자연어가 길어지는 게 아니라 **서버 내부 로직이 똑똑해지는 것**.

---

## 6. mcp-fcm 소스 코드 분석

### 6.1 `server.py` (442줄) — 메인 서버

```
구조:
├ 로깅 설정 (line 19~37)
├ 설정 로드 (line 40~51) — config_test.json 평문 (PoC용)
├ FastMCP 인스턴스 생성 (line 56~65) — port 8091
├ Phase 3 PoC 기본값 (line 73~81) — Lifnr/Hkont/Kostl 하드코딩
├ Tool 1: post_fi_card_expense (line 84~278) — 6단계 처리
├ Tool 2: post_check_login (line 283~415) — 4단계 통신 진단
└ 진입점 (line 429~442) — mcp.run(transport="streamable-http")
```

**학습 포인트**:
- `@mcp.tool()` 데코레이터: 함수 docstring이 LLM에 노출됨 (in-context 학습)
- 인자 타입 힌트가 LLM 인자 추출에 사용됨
- Tool 함수는 마크다운 문자열을 return → Open WebUI에 그대로 렌더링
- `_idempotency_cache: dict` → in-memory (재시작 시 휘발). 운영엔 SQLite/DB 필요

### 6.2 `odata_client.py` (356줄) — HTTP 클라이언트

```
구조:
├ ODataClient 클래스 (line 12~170)
│   ├ httpx.AsyncClient 래핑
│   ├ Basic Auth + CSRF 토큰 자동 관리
│   ├ verify=False (사내 자체서명 인증서 허용 — 운영 시 재검토 필요)
│   └ HTTP 메서드: get/get_xml/post/patch/put/delete
├ parse_metadata (line 185~295) — $metadata XML → dict
└ format_metadata_summary (line 298~355) — 사람 가독 형식
```

**학습 포인트**:
- `verify=False` → 사내 자체서명 OK. 운영 시 SSL pinning 검토 필요
- CSRF 토큰: SAP가 POST 거부(403) 시 토큰 만료 → 자동 재시도
- 서비스 root별 토큰 (line 36) — CEQ에서 발견된 quirk
- V2/V4 OData 모두 파싱 (V2: `d.results` / V4: `value`)
- `parse_metadata` / `format_*`는 거의 안 쓰임 — `mcp-sap-odata`에서 복사한 잔재 (**dead code 후보**)

### 6.3 `requirements.txt` (2줄)

```
mcp>=1.0.0
httpx>=0.27.0
```

- 의존성 매우 적음 = 유지보수 쉬움
- mcp >=1.0 = 정식 1.x 버전 (Streamable HTTP 지원)
- `pyrfc` 없음 = RFC 직접 호출 안 함 (OData만)

### 6.4 아키텍처 강점·약점·개선

#### ✅ 강점 (그대로 유지)

| 항목 | 평가 |
|---|---|
| 1 서버 + N tool 패턴 | 트랜잭션마다 서버 안 만듦. 거버넌스 적음 |
| Streamable HTTP | MCP 최신 권장 트랜스포트. 미래 호환 |
| Hexagonal 분리 의도 | CLAUDE.md에 명시. 코드는 일체형이나 방향 OK |
| 로깅 풍부 | TOOL CALL 진입·진출 추적 가능 |
| 멱등성 가드 | client_ref_id로 중복 BELNR 차단 |
| OData V2/V4 모두 처리 | 미래 호환 |
| CSRF 자동 재시도 | SAP quirk 흡수 |

#### ⚠️ 약점 (운영 이전 전 해결 필요)

| 항목 | 문제 | 해결안 |
|---|---|---|
| Tool 함수 200줄 | 가독성↓ + 테스트 어려움 | Hexagonal 분리 |
| PoC 기본값 하드코딩 | Lifnr/Hkont/Kostl이 line 75~81에 박힘 | 룰 테이블 도입 |
| in-memory 멱등성 캐시 | 서버 재시작 시 휘발 | SQLite 또는 ZFIT_MCP_LOG |
| `verify=False` | TLS 검증 비활성. MITM 위험 | 사내 CA 인증서 |
| `config_test.json` 평문 비번 | PoC OK, 운영 안 됨 | DPAPI 또는 Vault |
| 테스트 코드 0건 | 회귀 검증 어려움 | pytest + httpx-mock |
| `parse_metadata` dead code | 사용 안 됨 | 별도 파일 분리 또는 삭제 |

---

## 7. Hexagonal 리팩토링 — Function Group 분리 패턴

### 핵심 한 줄

> **"한 함수가 모든 일 하는 구조"를 "역할별로 나누는 구조"로 바꾸는 것**.

### ABAP 비유

| ABAP 세계 | Python/MCP 세계 |
|---|---|
| 한 PERFORM에서 SELECT + 계산 + 출력 다 함 (못 짠 리포트) | 현재 server.py — `post_fi_card_expense` 200줄 |
| Function Group 분리: `RFC_*` (외부 호출) / `Z_CALC_*` (계산) / `Z_FORMAT_*` (출력) | Hexagonal로 리팩토링한 server.py |
| BADI Enhancement 패턴 | Adapter/Domain/Infrastructure 3-레이어 |

### 3-레이어 구조

```
┌─────────────────────────────────────────────────┐
│ ① Adapter (입구) — LLM이 호출하는 곳            │
│   @mcp.tool()                                   │
│   post_fi_card_expense(...)                     │
│   post_fi_general_expense(...)                  │
│   post_fi_reverse_document(...)                 │
└──────────────┬──────────────────────────────────┘
               ↓ 비즈니스 의도 전달
┌─────────────────────────────────────────────────┐
│ ② Domain (핵심 로직) — 회사 회계 룰             │
│   build_card_fields()                           │
│   build_general_fields()                        │
│   determine_account_from_merchant()             │
│   resolve_lifnr_from_pernr()                    │
│   calc_vat()                                    │
└──────────────┬──────────────────────────────────┘
               ↓ SAP 14필드 dict
┌─────────────────────────────────────────────────┐
│ ③ Infrastructure (외부) — 외부 시스템 호출      │
│   _sap_post()                                   │
│   _idempotency_cache_check()                    │
│   _format_response_markdown()                   │
└─────────────────────────────────────────────────┘
```

**핵심 룰**: 위 → 아래만 호출. 아래는 위를 모름. 옆 레이어 안 부름.

### Before / After 코드

#### Before (현재)

```python
@mcp.tool()
async def post_fi_card_expense(pernr, doc_date, amount, merchant,
                                bukrs="", scenario_hint="", client_ref_id=""):
    # 200줄 - 위 13가지 일 다 함
    if not client_ref_id:
        client_ref_id = str(uuid.uuid4())
    if client_ref_id in _idempotency_cache: ...
    amount_int = int(amount)
    wmwst = round(amount_int / 11)
    fields = {"Bukrs": bukrs or "1200", "Lifnr": "0000501383", ...}
    cfg = load_test_config()
    sap = ODataClient(...)
    resp = await sap.post(path, fields)
    payload = resp.json()
    ...
```

#### After (Hexagonal)

```python
# ── ① Adapter ────────────────────────────────
@mcp.tool()
async def post_fi_card_expense(pernr, doc_date, amount, merchant, client_ref_id=""):
    """법인카드 전표 생성 — 사번/일자/금액/가맹점만 받으면 됨"""
    fields = build_card_fields(pernr, doc_date, amount, merchant)
    return await _execute_posting(fields, client_ref_id, label="법인카드")

@mcp.tool()
async def post_fi_general_expense(pernr, doc_date, amount, vendor, hkont, client_ref_id=""):
    """일반경비 전표 생성"""
    fields = build_general_fields(pernr, doc_date, amount, vendor, hkont)
    return await _execute_posting(fields, client_ref_id, label="일반경비")

# ── ② Domain ─────────────────────────────────
def build_card_fields(pernr, doc_date, amount, merchant) -> dict:
    """카드 입력 → SAP 14필드"""
    amt = int(amount)
    return {
        "Bukrs": resolve_company_code(pernr),
        "Lifnr": resolve_card_company(pernr),
        "Hkont": determine_account_from_merchant(merchant),
        "Kostl": resolve_cost_center(pernr),
        "Wrbtr": str(amt),
        "Wmwst": str(calc_vat(amt, rate=10)),
        # ...
    }

def calc_vat(amount: int, rate: int = 10) -> int:
    """부가세 계산 — 한국 10% 기본"""
    return round(amount / (100/rate + 1))

# ── ③ Infrastructure ─────────────────────────
async def _execute_posting(fields: dict, client_ref_id: str, label: str) -> str:
    """SAP POST + 멱등성 + 응답 포매팅 — 모든 도구 공유"""
    client_ref_id = client_ref_id or str(uuid.uuid4())
    if cached := _idempotency_cache.get(client_ref_id):
        return _format_cached(cached, label)
    cfg = load_config()
    async with ODataClient(**cfg) as sap:
        resp = await sap.post(POSTING_PATH, fields)
    result = _parse_sap_response(resp)
    if result.success:
        _idempotency_cache[client_ref_id] = result
    return _format_markdown(result, label, fields)
```

### 4가지 효과

1. **새 도구 추가 시 코드 폭발 방지**: 새 도구 5줄 + `build_*` 30줄 = 35줄로 끝
2. **단위 테스트 가능**: `calc_vat(11000) == 1000` 1줄로 검증 가능
3. **변경 영향 작음**: SAP 변경 = ③만 / 룰 변경 = ②만 / 톤 변경 = ①만
4. **가독성 향상**: Tool docstring 짧아짐 (LLM 매칭 노이즈 감소)

### 언제 해야 하나

| 시점 | 권장 |
|---|---|
| Phase 1 (현재, 1 도구) | 안 해도 OK. PoC 수준 |
| **Phase 4 (Tool 합류 직전)** | ⭐ **필수** — 안 하면 코드 폭발 |
| 운영 이전 (mcp-fcm-prod) | ⭐ **필수** — 테스트 코드 동반 |

---

## 8. 맥락 이해력 5-Layer 전략

### 핵심 메시지

> **70B 모델 사기 전 ①~④를 단계적 적용** — 회사 특화 35B(LoRA)가 일반 70B를 이길 가능성이 큼.

### 5-Layer

| Layer | 작업 | 비용 | 기간 | ROI |
|:-:|---|:-:|:-:|:-:|
| **①** | Tool docstring에 발화 예시 8~10개 박제. LLM이 in-context 학습 → 도구 매칭 정확도 30~50% 상승 | 0원 | 즉시 | 🟢 |
| **②** | System Prompt — FCM 페르소나 + 디폴트(오늘/KRW/1200) + 어휘사전 + 모호함 처리 룰 | 0원 | 즉시 | 🟢 |
| **③** | **전표 자료 정리·검색 (RAG)** — FCM이 이미 가진 자료를 AI가 참고하게 정리. 새로 만들 거 없음 | 0원 | 1~2주 | 🟢 |
| **④** | **LoRA Fine-tuning** — 회사 데이터로 어댑터 학습. **"전표 생성 특화"의 진짜 답** | 50~100만원 | 1~2개월 | 🟡 |
| **⑤** | 70B 모델 교체 — ①~④ 한 후에도 부족하면. **마지막 수단** | 1.5~5천만원 | 3~6개월 | 🟡 |

---

## 9. RAG 본질 — 벡터DB와 임베딩

### 한 문장으로

| 도구 | 본질 | SAP 비유 |
|---|---|---|
| **bge-m3** | 단어·문장을 **"의미 좌표"** 로 바꿔주는 변환기 | SE11 도메인이 "단어 → 정의"라면, 임베딩은 **"단어 → 좌표"** |
| **ChromaDB** | 좌표 저장 + **"의미가 비슷한 것 찾기"** | SE16N의 정확 일치 vs 벡터 DB의 의미 일치. "스타벅스" 검색 시 "별다방·이디야"도 함께 |

### 좌표 예시

```
"스타벅스" → [0.23, -0.41, 0.87, ..., 0.12]   ← 1024차원 좌표
"별다방"   → [0.21, -0.38, 0.85, ..., 0.14]   ← 좌표 가까움 = 의미 비슷
"택시"     → [-0.55, 0.71, 0.02, ..., -0.33]  ← 좌표 멀음 = 의미 다름
```

### RAG 4단계 흐름

| # | 단계 | 내용 |
|:-:|---|---|
| 1 | 미리 한 번 (셋업 시) | FCM 회계 매뉴얼 → bge-m3가 좌표 변환 → ChromaDB에 저장 |
| 2 | 사용자 질문 (실시간) | "스타벅스 어떻게 처리해?" → bge-m3가 좌표 변환 |
| 3 | 의미 검색 | ChromaDB가 가까운 매뉴얼 페이지 top 3 추출 |
| 4 | AI에게 전달 | "이 3페이지 보고 답해" → 매뉴얼 기반 답변 + 출처 표시 |

### 도구 스펙

#### bge-m3
- 라이선스: Apache 2.0 (상업 OK)
- 출처: BAAI (베이징 AI 연구원), HuggingFace 공개
- 차원·입력: 1024차원, 8K 토큰까지
- 메모리: ~1.5GB (Q8 가중치)
- 언어: 한·중·영 등 100+
- 설치: `ollama pull bge-m3` 한 줄

#### ChromaDB
- 라이선스: Apache 2.0
- 형태: Python 임베디드 (별도 서버 X)
- 영속화: SQLite/DuckDB
- 기능: 의미 유사도 + 메타데이터 필터
- 규모: 1M~10M 벡터까지
- 설치: `pip install chromadb` 한 줄

### FCM이 실제 해야 할 일 (셋업 체크리스트)

| # | 단계 | 작업 |
|:-:|---|---|
| 1 | **환경 준비 (자동)** | `ollama pull bge-m3` + `pip install chromadb` 두 명령 |
| 2 | **자료 정리 (가장 큰 작업, 80%)** | 계정결정표·부가세룰·메시지사전·사규를 텍스트로 정리 |
| 3 | 인덱싱 코드 (Python ~100줄) | 자료 → bge-m3 임베딩 → ChromaDB 저장 |
| 4 | mcp-fcm 통합 (Python ~50줄) | 검색 함수 추가 + 도구 description에 RAG 사용 명시 |

→ **80%가 회계팀 자료 정리**. 코드 작업은 작음.

---

## 10. LoRA Fine-tuning 깊이 보기

### Full FT vs LoRA

| 항목 | Full Fine-tuning | LoRA |
|---|---|---|
| 학습 파라미터 | 350억개 (35B 전체) | 3,500만개 (0.1%) |
| GPU | A100 8대 | A100 1대 |
| 시간 | 1~수주 | 1~2일 |
| 비용 | 수천만~수억 | 수십만~100만원 |
| 결과 파일 | 70GB (전체 모델) | 200MB 어댑터만 |
| 가능 주체 | 대기업·연구소 | **개인·소팀** |

### LoRA 4단계

| # | 단계 | 핵심 |
|:-:|---|---|
| 1 | **데이터셋** (가장 어려운 부분) | 과거 BKPF/BSEG 1,000~5,000건 → 자연어 발화 reverse-engineer. 사람 수동 / GPT-4 자동생성 / 운영 누적 3가지 병행 |
| 2 | **학습** | rank=16~32, alpha=32, target=attention layers. A100 1대 1~2일 (대여 50~100만원). QLoRA(4-bit)로 RTX 4090 24GB도 가능 |
| 3 | **평가** | ① 검증셋 정량 (BLEU·BERTScore) ② 현업 5명 블라인드 ③ 도구 호출 회귀 테스트. 한국어 자연도는 현업 평가가 결정적 |
| 4 | **자산화** | **데이터셋이 진짜 자산**. 베이스 모델 교체 시 어댑터만 재학습 1~2일 |

### LoRA가 "다운그레이드"가 아닌 이유

- 모델에 **완전히 새로운 능력** 가르치기 → Full FT 우위
- 기존 능력의 **스타일·도메인 적응** → **LoRA로 충분 + 더 적합**

→ **FCM 케이스 = 후자**. qwen3.5는 이미 한국어·회계 일반 지식 알고 있음. "코스맥스 회계 톤·룰"만 입히면 됨.

### "못 해서 LoRA"가 아니라 "이 목적엔 LoRA가 옳아서"

Anthropic·OpenAI·메타도 **고객 도메인 적응에는 LoRA를 권장**. 업계 표준.

---

## 11. 학습 순서 추천

```
1단계 (오늘): MCP 표준 이해
   └─ MCP 공식 문서 https://modelcontextprotocol.io/ "Concepts" 페이지
   └─ 핵심: Tools, Resources, Prompts, Transports

2단계 (오늘): server.py 정독
   └─ 위 line 번호 가이드 따라가며 한 함수씩
   └─ FastMCP 데코레이터가 어떻게 도구 선언으로 변환되는지

3단계 (오늘~내일): odata_client.py 정독
   └─ httpx.AsyncClient 비동기 패턴
   └─ CSRF 토큰 라이프사이클

4단계 (내일): 실행해 보기
   └─ python server.py
   └─ 로그 보면서 LLM 호출 흐름 추적
   └─ Open WebUI 채팅 → 로그에서 ListToolsRequest → CallToolRequest 확인

5단계 (내일+): MCP SDK 소스 한번 훑어보기
   └─ pip install mcp 한 후 site-packages/mcp/ 둘러보기
   └─ FastMCP 클래스 내부 — Tool 등록·디스패치 로직
   └─ Streamable HTTP 핸들러 — uvicorn + Starlette 기반
```

---

## 12. 부록 — 참고 자료

### 본 PoC 산출물
- **HTML 보고서**: `C:\mcp-fcm\docs\mcp_fcm_architecture.html` (FCM AI 사용 현황 보고)
- **이 학습 노트**: `C:\mcp-fcm\docs\학습_MCP_FCM.md`
- **CLAUDE.md**: `C:\mcp-fcm\CLAUDE.md` (개발자용 아키텍처 가이드)
- **이어받기**: `C:\mcp-fcm\_이어받기.md` (다음 세션 진입점)

### 코드
- `C:\mcp-fcm\server.py` (442줄)
- `C:\mcp-fcm\odata_client.py` (356줄)
- `C:\mcp-fcm\requirements.txt`
- `C:\mcp-fcm\config_test.json` (PoC 평문)
- `C:\mcp-fcm\config.json` (DPAPI 암호화)

### 로그
- `C:\mcp-fcm\logs\mcp_fcm.log`
  - 2026-04-26 19:05~20:54: BELNR 31~34 4건 발번 검증
  - "▶ TOOL CALL" / "◀ RETURN" 마커로 함수 진입·종료 추적

### 자매 프로젝트
- `C:\mcp-sap-odata\` — raw OData CRUD 디버깅용 (자격증명 공유)
- `C:\Users\jungsh\Downloads\vscode\SAP_Maintenance\20_development\챗봇_PoC\` — 직전 RAG PoC (메시지_사전_v1.md 60+건 보유)

### 외부 참고
- MCP 공식: https://modelcontextprotocol.io/
- Anthropic MCP 발표 (2024-11): Streamable HTTP spec
- bge-m3 모델: HuggingFace BAAI/bge-m3
- ChromaDB: https://docs.trychroma.com/
- Ollama: https://ollama.com/

---

## 핵심 결론 5가지

1. **mcp-fcm은 Streamable HTTP** (SSE 아님). MCP 최신 권장 트랜스포트 사용 중.
2. **서버가 필요한 이유** = MCP가 클라이언트-서버 모델 + 멱등성 캐시·CSRF·도구 목록 등 상태 유지. ABAP RFC 함수가 SAP Gateway에 등록되어 있어야 외부에서 부를 수 있는 것과 같음.
3. **자연어 추출은 4개**. 나머지 70개는 서버 내부 룰 lookup (Phase 4에서 하드코딩 → 마스터/룰 전환).
4. **70B 모델 사기 전 5-Layer ①~④** — Tool 정의 → System Prompt → 자료 정리(RAG) → LoRA. 회사 특화 35B+LoRA가 일반 70B를 이길 가능성 큼.
5. **데이터셋·RAG 인덱스가 영구 자산** — 모델이 바뀌어도(qwen3.5 → 4.0 → EXAONE 등) 회사 데이터는 누적·재사용.

---

> **이 노트는 보고용이 아닌 개발자·팀장 학습용** — 정승혜 리더가 다회차 시뮬레이션을 위해 정리한 Q&A.
> 향후 새 팀원 온보딩 시 활용 가능.
