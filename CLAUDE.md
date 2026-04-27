# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## 개요

`mcp-fcm` — FCM 팀 SAP 비즈니스 트랜잭션 MCP 서버. **Open WebUI / Claude Code 같은 LLM 클라이언트가 한국어 자연어로 호출하면 SAP에 회계 전표 등의 데이터를 생성**하는 비즈니스 의도(intent) 단위 도구 모음.

**자매 프로젝트**:
- `C:\mcp-sap-odata\` — 개발자용 raw OData CRUD 도구 (디버깅·서비스 탐색용). 본 프로젝트와 **자격증명 공유** (`config.json` 동일 구조 + DPAPI 비밀번호).

## 운영 모델

**1 서버 + N tool** 구조. 트랜잭션 단위로 서버를 쪼개지 않습니다 (확장 시 거버넌스 부담). 새 트랜잭션이 합류하면 `server.py`에 `@mcp.tool()` 추가.

| Tool | T-code/프로세스 | 상태 |
|------|----------------|:---:|
| `post_fi_card_expense` | ZFIR0132 (법인카드) | ✅ **Build Step 3 OData 검증** — 2026-04-26 CEQ에서 BELNR 31~34 4건 생성 |
| `post_check_login` | SAP 로그인·통신 진단 | ✅ 4단계 풀 검증 |
| `post_fi_general_expense` | ZFIR0053 (일반경비) | 🔲 다음 합류 대상 |
| `post_fi_reverse_document` | 역분개 | 🔲 (HITL 2-step 필수) |
| `post_fi_clear_open_item` | 반제 | 🔲 |
| `post_fi_validate_reverse` | 역분개 사전검증 (HITL pre-check) | 🔲 |

> **Open Issue**: `post_fi_card_expense` 응답은 성공이나, SAP에 저장된 금액이 **입력의 100배**(77,000 → 7,700,000) — `Wrbtr` CURR(15,2) 송신 시 `Waers="KRW"` 누락. payload에 `Waers` 명시 + ABAP 측 TCURX(KRW)=0 처리 분기 필요.

## 실행

```bash
# 의존성 설치 (.venv 권장, mcp-sap-odata와 별도 venv 가능)
pip install -r requirements.txt

# 최초 1회 — 설정 (mcp-sap-odata에서 그대로 복사해 옴)
# config.json은 mcp-sap-odata와 동일한 DPAPI 암호화 비밀번호 포맷 사용

# 서버 실행 (Streamable HTTP, 8091 포트)
python server.py
```

**포트**: 8091 (mcp-sap-odata는 8090). 두 서버 동시 실행 가능.

## 아키텍처 핵심

### Tool 시그니처 = 현업이 알아야 할 입력만
LLM이 한국어 발화에서 추출 가능한 **비즈니스 입력**만 파라미터로 받습니다. EntitySet/Field/Service 같은 SAP 내부 식별자는 **노출하지 않음**. 예: `fi_create_card_expense(pernr, doc_date, amount, merchant, ...)`. SAP 측에서 필요한 75개 필드는 서버 내부에서 채웁니다 (시나리오 자동판정 → build_normal/build_pg/build_cancel/...).

이 원칙은 v2.6 PoC 설계의 `CHATBOT_FIELD_MAPPING.md` Phase 1과 정합. tool description에 `ZFIR0132` 같은 개발 코드는 부가 설명에만 두고, LLM 매칭은 동사(`create`)와 객체(`card_expense`) 위주.

### 백엔드 분리 — Build Step 별 swap 가능
Tool 시그니처를 **고정**하고 내부 구현(백엔드)만 단계적으로 교체. **이는 기술 빌드 단계** (개발자 관점) — 비즈니스 TO-BE Phase(임원 보고용)와 명명 분리:

```
Build Step 1: shell — 입력 echo만, SAP 호출 없음 (도구 배선 검증)              [✅ 통과]
Build Step 2: RFC Z_FI_DOCUMENT_POSTING 직접 호출                              [SKIP — OData가 동일 RFC 호출]
Build Step 3: OData ZFCM_CARD_POSTING_SRV/ZCardDocumentSet (현재)              [✅ 2026-04-26 BELNR 31~34 생성]
Build Step 4: Waers 100x 수정 + 시나리오 분기 (정상/PG/취소/불공제)              [→ 다음]
Build Step 5: Tool 합류 (general_expense, reverse, clear) + HITL                [예정]
Build Step 6: 운영 인프라 (DPAPI→Vault, in-memory→ZFIT_MCP_LOG, SSO/OAuth2)    [예정]
```

Build Step 전환 시 LLM 프롬프트, Open WebUI 설정, 현업 사용 방식 **변경 없음** — 같은 tool 같은 파라미터.

### TO-BE Phase (비즈니스 로드맵 — 임원 보고용)
`docs/architecture.html` 참조. **Build Step과 별도 명명**:
- **TO-BE Phase 1**: PoC 전표 생성 완료 (= Build Step 1~3)
- **TO-BE Phase 2**: 법인카드 미생성 전표 리스트 조회 + 일괄 생성
- **TO-BE Phase 3**: OCR 영수증 → 일반경비 전표 + 우남증빙 자동 업로드
- **TO-BE Phase 4**: SSO AD 연동 + 비밀번호 초기화 (FCM 영역 외 확장 시범)

> 용어 혼동 방지: "Phase"가 단독 등장하면 **TO-BE Phase**(비즈니스), "Build Step"은 **기술 빌드 단계**(개발자). 보고서·코드 주석에서 항상 prefix 명시.

### Tool 시그니처 분리 + 백엔드 공유 (Hexagonal 패턴)
- **LLM-facing 레이어** (Adapter): 비즈니스 의도별 tool 분리. `post_fi_card_expense`, `post_fi_general_expense`, `post_fi_reverse_document` ...
- **백엔드 도메인 레이어** (Core): SAP 호출/멱등성/로깅은 공유 함수. `_sap_post()`, `_resolve_lifnr_from_pernr()`, `_determine_hkont_from_merchant()`
- LLM은 명확한 도구 선택 + 개발자는 SAP 호출 로직 한 곳에서 유지보수 + 감사 추적성 확보 (어떤 업무에서 호출했는지 트레이서블)
- "도구 1개 = 기능 1개" 원칙(memory)과 정합. 인자 분기형 범용 도구 ❌

### 자격증명 공유 — `mcp-sap-odata`와 같은 `config.json`
`config.json`의 DPAPI 암호화 포맷은 자매 프로젝트(`mcp-sap-odata`, `mcp-abap-crud` 등)와 동일. 같은 머신에서 같은 SAP 사용자로 호출됩니다. 비밀번호 변경 시 둘 다 갱신 필요 (현재 수동 동기화).

`odata_client.py`를 `mcp-sap-odata`에서 그대로 복사해 사용 — Build Step 3 OData 백엔드 합류 시 즉시 활용.

### Open WebUI 연결 — `mcpo` 브리지
Open WebUI는 MCP 프로토콜을 직접 못 말합니다. `mcpo`로 OpenAPI 변환 후 연결:

```
[Open WebUI]
   ↓ OpenAPI/REST
[mcpo]                                  ← 별도 프로세스 (port 8000)
   ↓ MCP Streamable HTTP
[mcp-fcm 서버 (이 프로젝트)]            ← port 8091
   ↓ RFC/OData
[SAP CEQ]
```

mcpo 실행 예: `mcpo --port 8000 --server-type streamable-http --url http://localhost:8091/mcp/`

## 작업 시 주의

- **Tool 추가 = `server.py`에 `@mcp.tool()` 함수 추가**. 별도 모듈 분리 안 함 (Build Step 5+에서 도구 50개 넘으면 그때 분리 검토).
- **시그니처 변경 금지** (Build Step 1 → 2 → 3 백엔드 swap 시). 현업/LLM 영향 차단이 핵심 가치.
- **client_ref_id 멱등성** — UUID v4. 24h 내 동일 ID 재호출 시 기존 BELNR 반환. v2.6 설계의 `ClientRefId UNIQUE 제약`과 정합.
- **로그**: `logs/mcp_fcm.log`. 로그 형식은 v2.6 `ZFIT_MCP_LOG` 테이블과 호환되게 향후 정렬 예정.
- 한국어 주석 + 한국어 에러 메시지 (현업/LLM이 직접 보는 출력).
