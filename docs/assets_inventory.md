# 챗봇_PoC 자산 인벤토리 — mcp-fcm 재사용 매핑

> **작성**: 2026-04-27 · 정승혜 (FCM 리더)
> **목적**: 직전 챗봇_PoC(`SAP_Maintenance/20_development/챗봇_PoC/`) 자산을 mcp-fcm Phase 2~6에 어떻게 재활용할지 결정 근거 작성
> **근거**: 자산이 풍부하나 아키텍처 변환(FastAPI → MCP) + SAP 측 추가 작업 필요 → **실제 재사용 약 60%**

---

## 1. 종합 — 재사용 비율 정직 평가

| 카테고리 | 자산 수 | 그대로 재사용 | 재구성 필요 | SAP 측 추가 작업 |
|---|:---:|:---:|:---:|:---:|
| 코드 | 5 | 1 (gl_master.json) | 4 (card_api.py 등 MCP wrapping) | 0 |
| RAG 자료 | 10+ | **10+ 그대로** | 0 | 0 |
| 설계 문서 | 10+ | 10+ 그대로 (참조) | 0 | SEGW 빌드 가능성 |
| 분석 자료 | 4 | 4 그대로 (참조) | 0 | 0 |
| 운영 가이드 | 5+ | 5+ 그대로 (참조) | 0 | 0 |
| **종합** | **34+** | **30+ (88%)** | **4 (12%)** | **1~2건** |

**해석**:
- **자료·문서·분석 = 100% 재사용** (RAG 인덱싱 + 참조)
- **코드 = 60% 재사용** (gl_master.json 그대로 + card_api.py는 MCP로 재구성)
- **SAP 측** = ZFITCARD_AQ OData 서비스 빌드 가능성 (현재 RFC_READ_TABLE만 가능)

---

## 2. 코드 자산 (5건)

| 파일 | 역할 | mcp-fcm 활용 | 재사용 |
|---|---|---|:---:|
| `card_api.py` | FastAPI 직접 — 7단계 엔드포인트 (`/get_user_context`, `/check_fi_document`, `/post_fi_document` 등) | **MCP `@mcp.tool()`로 wrapping**. 비즈니스 로직은 90% 그대로, 인터페이스만 변환 | ⚠️ 60% (재구성) |
| `card_demo.html` | Step 1~7 워크플로우 UI (CORS 회피용) | mcp-fcm은 Open WebUI 사용 → 별도 UI 불필요. **참고용** | 🔲 미사용 (Open WebUI 대체) |
| `gl_master.json` | G/L 마스터 17개 (환각 차단 화이트리스트) | **100% 그대로 사용** — RAG 인덱싱 + 검증 | ✅ 100% |
| `chatbot.py` | RAG 기반 메시지 사전 챗봇 (FastAPI) | mcp-fcm에 RAG 검색 함수 추가 시 **embed/search 로직 참고** | ⚠️ 50% (참고) |
| `embed_knowledge.py` | ChromaDB 인덱싱 스크립트 | **거의 그대로 재사용** — 자료 경로만 변경 | ✅ 90% |

---

## 3. RAG 자료 (10+ 건) — **모두 100% 재사용**

| 파일 | 건수/규모 | RAG 우선순위 | mcp-fcm 활용 |
|---|---|:---:|---|
| `메시지_사전_v1.md` | 60+ 건 | ⭐⭐⭐ | SAP 에러 메시지 → 한국어 해석. `interpret_sap_message` 도구 |
| `자금팀_FAQ.md` | 다수 | ⭐⭐⭐ | 전표 처리 일반 FAQ |
| `전표결재_FAQ.md` | 다수 | ⭐⭐⭐ | 결재 흐름 (ZFIR0064 관련) |
| `현업_겸직전표_FAQ.md` | 다수 | ⭐⭐ | 겸직자 특수 케이스 |
| `운영 이슈대응_FAQ.md` | 다수 | ⭐⭐ | 운영 트러블슈팅 |
| `T코드_가이드_전표사이클.md` | 1 | ⭐⭐⭐ | SAP 트랜잭션 코드 안내 |
| `PPT_ZFIR0132_법인카드.md` | 14 슬라이드 | ⭐⭐⭐ | 법인카드 전표 프로세스 가이드 |
| `PPT_ZFIR0053_경비전표.md` | 다수 | ⭐⭐ | 일반경비 전표 (Phase 3 대비) |
| `증빙_다운로드_안내.md` | 1 | ⭐⭐ | 증빙 첨부 (Phase 3 우남증빙 연계) |
| `메시지_원문수집_로컬_v2.md` | 1 | ⭐ | 메시지 사전 수집 방법론 (참고) |
| `_internal_운영담당자_대응매뉴얼.md` | 1 | ⭐⭐ | 운영자 대응 룰 |

→ **메시지 사전 + FAQ 4종 + PPT 가이드 = RAG 첫 인덱싱 대상 (1주 내 가능)**

---

## 4. 설계·분석 문서 (10+ 건) — 참조용 (비인덱싱)

### 4.1 핵심 설계서 — `10_odata_posting/`

| 파일 | 활용 시점 | 우선순위 |
|---|---|:---:|
| `CHATBOT_FIELD_MAPPING.md` | 75필드 매핑 표준. **Phase 2 도구 설계 직접 참조** | ⭐⭐⭐ |
| `DESIGN_v2.md` | v2.6 설계 — SAP OData 불변 레이어 | ⭐⭐⭐ |
| `OPERATIONS_MANUAL.md` | 운영 매뉴얼 v2 | ⭐⭐ |
| `TEST_SCENARIOS.md` | 테스트 시나리오 | ⭐⭐ |
| `SEGW_WORK_GUIDE.md` | SAP SEGW 빌드 가이드 (개발자) | ⭐⭐ |
| `SETUP.md` | 환경 셋업 | ⭐ |
| `_이어받기.md` | 다음 세션 진입점 | ⭐ |

### 4.2 데이터 분석 — `08_전수분석/`

| 파일 | 핵심 발견 | 활용 |
|---|---|---|
| `11_card_aq_distribution.md` | 3년 18만건 분포 + 1700(NBT) 이질성 + 법인 미배정 27,500~30,000건 | **가맹점→카테고리 룰 통계 근거** |
| `12_bkpf_blart_matrix.md` | BKPF 전표유형(BLART) 매트릭스 | 전표 유형별 처리 룰 |
| `00_INDEX.md` | 전수분석 인덱스 | 네비게이션 |
| `_이어받기.md` | 분석 이어받기 | 향후 갱신 시 |

### 4.3 RFC 매핑 — `09_rfc_poc/`

| 파일 | 활용 |
|---|---|
| `01_z_fi_document_posting_mapping.md` | RFC `Z_FI_DOCUMENT_POSTING` 매핑. **OData에서 같은 RFC 호출하므로 필드 매핑 그대로** |

### 4.4 아키텍처·인프라

| 파일 | 활용 |
|---|---|
| `아키텍처_보고자료.md` | 임원 보고용 (mcp-fcm HTML 보고서와 시너지) |
| `Phase2_설계.md` | Phase 2 설계 — mcp-fcm Phase 2와 정합성 검증 |
| `LLM 기반 SAP MCP 연동 및 최적 모델 제안 (1).md` | LLM 모델 선택 근거 (qwen3.5:35b) |
| `장비사양_비교_전략_20260422.md` | 하드웨어 사양 비교 |
| `논리증명_장비사양_20260422.md` | 사양 근거 |
| `AI 에이전트를 위한 장비요청.md` | 장비 요청서 |

---

## 5. 운영·시연 가이드 (5+ 건)

| 파일 | 활용 |
|---|---|
| `PoC_개발완료_20260419.md` | **CEQ 실호출 검증 보고** — 7단계 워크플로우 검증 결과 (사번 122130129 / 우정사업본부 93,510원) |
| `시뮬레이션_시나리오.md` | 시연 시나리오 |
| `메일_승인요청.md` | 승인 요청 메일 템플릿 |
| `대화내용.txt` | 대화 로그 (참고) |
| `인수인계 정리_설효진.xlsx` | 인수인계 자료 (Excel) |
| `설치가이드_윈도우.md` / `설치가이드_맥미니.md` | 환경 셋업 |

---

## 6. 핵심 SAP 객체 (PPT_ZFIR0132 발췌)

| SAP 객체 | 종류 | 역할 | mcp-fcm Phase |
|---|---|---|:---:|
| **ZFITCARD_AQ** | Z-table | 카드 매입내역 자동 적재 (I/F: FIIF0003) | **Phase 2 read source** |
| **ZFIT1080** | Z-table | 사번 → 카드 권한 매핑 | 사번별 카드 조회 |
| **FK01** | T-code | 공급업체 등록 (카드사 Lifnr) | 마스터 데이터 |
| **ZFIR0210** | T-code | 카드 접근권한 등록 | 마스터 데이터 |
| **ZFIR0132** | T-code | 카드 전표 등록 | mcp-fcm이 대체 |
| **ZFIR0064** | T-code | 전표 상신 (결재) | Phase 5+ |
| **ZFIT0002** / **ZFIT0003** | Z-table | 전표 헤더·아이템 | INSERT 대상 |
| **ZFCM_CARD_POSTING_SRV** | OData | 카드 전표 생성 서비스 (현재 mcp-fcm 사용) | ✅ 검증됨 |

---

## 7. 재사용 시 SAP 측 협의 필요 사항

### 🔴 Critical — Phase 2 시작 전 결정 필요

| # | 항목 | 협의 대상 | 영향 |
|:-:|---|---|---|
| 1 | **ZFITCARD_AQ → OData 서비스 빌드** | BASIS · ABAP 팀 | 챗봇_PoC는 RFC_READ_TABLE 사용. mcp-fcm은 OData 권장. 신규 SEGW 빌드 가능성 |
| 2 | **세션 사용자 식별** (사번 자동 주입) | IT 인프라 팀 | Open WebUI ↔ mcp-fcm 사용자 식별 메커니즘 |
| 3 | **ZFIT1080 권한 룰** | 보안팀 | 사용자가 본인 카드만 보도록 권한 체크 |

### 🟡 Medium — Phase 후반

| # | 항목 | 시점 |
|:-:|---|---|
| 4 | **ZFIT_MCP_LOG 테이블** (감사 로그 통합) | 운영 이전 |
| 5 | **OAuth 2.0 활성화** (S/4HANA SOAUTH2) | AWS 운영 이전 |
| 6 | **AWS PrivateLink ↔ 사내 SAP** | AWS 운영 이전 |

---

## 8. mcp-fcm Phase 2 작업 추정 — 자산 기반

| 작업 | 자산 활용 | 신규 작업 | 일정 |
|---|---|---|---|
| 환경 셋업 (ChromaDB + bge-m3) | 챗봇_PoC `requirements.txt` 참고 | 거의 없음 | 반나절 |
| RAG 인덱싱 (메시지사전·FAQ·GL마스터·PPT) | **자료 그대로** | embed_knowledge.py 약간 수정 | 3~5일 |
| Tool docstring 발화 예시 | `CHATBOT_FIELD_MAPPING.md` 참고 | 도구 description 작성 | 2~3일 |
| `get_user_context` MCP wrapping | card_api.py `/get_user_context` 로직 | FastMCP 형식 | 1~2일 |
| `get_card_list` MCP wrapping | ZFIT1080 read 로직 | 같은 패턴 | 1~2일 |
| `get_card_transactions` MCP wrapping | ZFITCARD_AQ read 로직 | **OData 가능 시 1~2일 / RFC 유지 시 3~5일** | 1~5일 |
| `suggest_gl_account` MCP wrapping | gl_master.json + 키워드 매칭 | 환각 차단 로직 | 1~2일 |
| `check_fi_document` MCP wrapping | IFRS 18 검증 로직 | 같은 패턴 | 2~3일 |
| `post_fi_document` MCP wrapping | DRY-RUN 옵션 + ZFIT0002/0003 INSERT | 같은 패턴 | 2~3일 |
| 통합 테스트 (7단계 끝-끝) | 챗봇_PoC 시나리오 (백소현/우정사업본부) | 같은 시나리오로 회귀 | 1주 |
| **합계** | | | **3~4주** |

→ **자산 풍부 → Phase 2 작업 3~4주 (신규 빌드 시 6~8주 대비 절반)**

---

## 9. 결론

| 평가 항목 | 결과 |
|---|---|
| **재사용 자산 풍부도** | ✅ **매우 풍부** (자료 100% / 코드 60%) |
| **mcp-fcm Phase 2 시작 가능?** | ✅ **즉시 가능** — 환경 셋업·RAG 인덱싱부터 |
| **SAP 측 협의 필수 항목** | 🔴 ZFITCARD_AQ OData / 세션 사용자 / ZFIT1080 권한 |
| **예상 일정** | Phase 2 = **3~4주**, Phase 3 OCR = 추가 1~2개월 |
| **신규 개발 비중** | 약 40% (MCP wrapping + 환각 차단 재구현) |

---

## 10. 다음 액션 — 우선순위

| # | 작업 | 담당 | 일정 |
|:-:|---|---|---|
| 1 | RAG 인덱싱 우선순위 4종 (메시지사전·FAQ 4·GL마스터·PPT) ChromaDB 인덱싱 | mcp-fcm 개발 | 3~5일 |
| 2 | SAP 협의 — ZFITCARD_AQ OData 가능 여부 / 세션 식별 / ZFIT1080 권한 | BASIS·인프라 협의 | 1~2주 (병렬) |
| 3 | `suggested_prompts.yaml` 초안 (7단계 워크플로우 매핑) | mcp-fcm 개발 | 반나절 |
| 4 | LLM 의도 매칭 정확도 검증 PoC (10개 발화로 실측) | mcp-fcm 개발 | 1주 |
| 5 | Phase 2 도구 wrapping (1~2개씩 점진) | mcp-fcm 개발 | 3~4주 |

→ **1, 2 동시 시작 권장**. 1은 본인 작업, 2는 외부 의존이라 시간 차이 보완.

---

## 부록 — 챗봇_PoC 폴더 구조

```
C:\Users\jungsh\Downloads\vscode\SAP_Maintenance\20_development\챗봇_PoC\
├── README.md                                      ← 전체 개요
├── PoC_개발완료_20260419.md                         ← 7단계 검증 보고
├── card_api.py / card_demo.html                    ← FastAPI + UI (PoC 1)
├── chatbot.py / embed_knowledge.py                 ← RAG 챗봇 (PoC 2)
├── gl_master.json                                  ← GL 17개 화이트리스트
├── 메시지_사전_v1.md (60+건)                          ← RAG 자료 ⭐⭐⭐
├── 자금팀·전표결재·현업겸직·운영이슈_FAQ.md (4종)        ← RAG 자료 ⭐⭐⭐
├── PPT_ZFIR0132_법인카드.md / PPT_ZFIR0053_경비전표.md ← 프로세스 가이드
├── T코드_가이드_전표사이클.md / 증빙_다운로드_안내.md     ← 보충 가이드
├── 08_전수분석/                                    ← 3년 18만건 데이터 분석
│   ├── 11_card_aq_distribution.md (가맹점·법인 분포)
│   ├── 12_bkpf_blart_matrix.md
│   └── _이어받기.md
├── 09_rfc_poc/                                     ← RFC 매핑 (Z_FI_DOCUMENT_POSTING)
│   └── 01_z_fi_document_posting_mapping.md
├── 10_odata_posting/                               ← OData 설계 (mcp-fcm 직결)
│   ├── DESIGN_v2.md (v2.6 설계 ⭐)
│   ├── CHATBOT_FIELD_MAPPING.md (75필드 매핑 ⭐⭐⭐)
│   ├── OPERATIONS_MANUAL.md
│   ├── TEST_SCENARIOS.md
│   ├── SEGW_WORK_GUIDE.md
│   ├── SETUP.md
│   └── _이어받기.md
├── 아키텍처_보고자료.md / Phase2_설계.md
├── 시뮬레이션_시나리오.md / _internal_운영담당자_대응매뉴얼.md
└── 설치가이드_윈도우.md / 설치가이드_맥미니.md
```

> **이 인벤토리는 살아 있는 문서** — Phase 2 진행 중 자산 활용 결과 확인 후 갱신.
