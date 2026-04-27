# Phase 2 방향성 · 피어 리뷰 · 결정 사항

> **작성**: 2026-04-27 · 정승혜 (FCM 리더)
> **세션 주제**: 추천 메시지 + 전표 위주 RAG / AWS 클라우드 운영 / 챗봇_PoC 자산 활용 / 피어 리뷰
> **선행 문서**: `학습_MCP_FCM.md` (AI/MCP 개념 학습) / `mcp_fcm_architecture.html` (FCM AI 사용 현황 보고)
> **산출물**: `assets_inventory.md` (자산 인벤토리) / `config/suggested_prompts.yaml` (추천 메시지)

---

## 목차

1. [Phase 2 핵심 방향 — 3대 결정](#1-phase-2-핵심-방향--3대-결정)
2. [업무 워크플로우 — SAP raw + 사용자 보충 + 룰 lookup](#2-업무-워크플로우--sap-raw--사용자-보충--룰-lookup)
3. [추천 메시지 (Suggested Prompts) — 진입점](#3-추천-메시지-suggested-prompts--진입점)
4. [전표 위주 RAG — 자료 정리 우선순위](#4-전표-위주-rag--자료-정리-우선순위)
5. [AWS 클라우드 운영 + OAuth 2.0 (Phase 6)](#5-aws-클라우드-운영--oauth-20-phase-6)
6. [챗봇_PoC 자산 점검 — 정직 평가](#6-챗봇_poc-자산-점검--정직-평가)
7. [피어 리뷰 — LLM 자연어 파싱 가능성](#7-피어-리뷰--llm-자연어-파싱-가능성)
8. [다회차 시뮬레이션 — 6관점](#8-다회차-시뮬레이션--6관점)
9. [일정 재조정 — Phase A~F](#9-일정-재조정--phase-af)
10. [결정 필요 질문 5가지 + 누락 항목 6가지](#10-결정-필요-질문-5가지--누락-항목-6가지)
11. [위험 요소 및 대응](#11-위험-요소-및-대응)
12. [다음 액션](#12-다음-액션)

---

## 1. Phase 2 핵심 방향 — 3대 결정

### 결정 1 — 추천 메시지 + RAG (사용자 진입 장벽 ↓)

> "법인카드 미생성 조회 (이번달)" 같은 정해진 발화를 카드 형태로 노출. 사용자가 클릭하면 정해진 도구가 정확히 호출되도록.

- **이유**: LLM 자유 발화 매칭 정확도 70% → 추천 클릭 시 95%+
- **관리**: `config/suggested_prompts.yaml` 한 군데 (회사 자산화)

### 결정 2 — 전표 위주로 시작 (다른 영역 미루기)

- 이번 단계는 **법인카드 전표 (Phase 2)** 와 **일반경비 + OCR 우남증빙 (Phase 3)** 까지
- SSO AD 비번 초기화 (Phase 4) 는 FCM 영역 외 → 본업 우선
- RAG 자료도 전표 관련만 우선 (메시지사전·계정결정·부가세·사규)

### 결정 3 — AWS 클라우드 운영 (Phase 6)

- Kerberos/SPNEGO는 사내 AD 종속 → AWS 부적합
- **OAuth 2.0** + AWS Cognito + Secrets Manager + PrivateLink 조합
- 챗봇_PoC가 처음부터 **AWS Prescriptive Guidance** 따라 설계 → 정합

---

## 2. 업무 워크플로우 — SAP raw + 사용자 보충 + 룰 lookup

### 핵심 흐름 (Phase 2 — 카드)

```
[1] AI가 SAP에서 카드 raw 사용내역 조회
    "사번 11221024가 이번 주 쓴 카드 보여줘"
    → ZFITCARD_AQ에서 BELNR='' (미처리) 조회
    → AI가 표 형식으로 사용자에게 표시

[2] 사용자가 raw 보면서 추가 정보 입력
    "1번 마케팅팀 회의비, 2번 출장 식대"
    → 룰로 결정 안 되는 것만 사용자 보충

[3] AI가 종합
    SAP raw (사번·일자·가맹점·금액) +
    사용자 보충 (목적·동석자) +
    룰 lookup (회사·G/L·코스트센터·부가세) =
    14필드 완성

[4] SAP에 POST
    SAP가 검증 (룰 위반·한도 초과) → 전표 생성 → BELNR

[5] 결과 회신
    "전표 3100000035 생성됐어요"
```

### 75필드 분류 (갱신)

| 분류 | 출처 | 예시 |
|---|---|---|
| **SAP raw** (조회로 알고 있음) | ZCARD_USAGE / ZFITCARD_AQ | 사번, 카드번호, 일자, 가맹점, 금액 |
| **사용자 보충** (룰 외) | Open WebUI 대화 | 회의 목적, 동석자, 영수증 |
| **룰 lookup** (패턴화) | RAG 자료 + SAP 마스터 | 회사코드(사번→), G/L(가맹점→), 코스트센터(사번→), 부가세 |
| **시스템 자동** | 서버 코드 | EntryDate, User, client_ref_id |

→ **사용자 부담 최소** + **SAP raw 신뢰** + **룰 자동화**

### 패턴화의 의미

> 회의비·식대·교통비·접대비 등 거래 카테고리별 처리 패턴이 회사 룰로 정해져 있음. **가맹점 → 카테고리 매핑만 잡히면** G/L·부가세·코스트센터 모두 자동.

---

## 3. 추천 메시지 (Suggested Prompts) — 진입점

### 4 카테고리 × 약 15개 추천 발화

| 카테고리 | 추천 메시지 (대표) |
|---|---|
| **[1] 법인카드 워크플로우** | • 내 사용자 정보 확인<br>• 내 카드 목록 보여줘<br>• 법인카드 미생성 조회 (이번달/이전달)<br>• 내 카드 사용내역 (이번 주) |
| **[2] 전표 생성** | • GL 계정 추천 (가맹점 기반)<br>• 전표 사전 검증 (DRY-RUN)<br>• 선택 거래 전표 생성 (DRY-RUN)<br>• 선택 거래 전표 실제 생성 (HITL) |
| **[3] 역분개** | • 역분개 가능 여부 확인 (READ-only)<br>• 역분개 실행 (HITL 2-step) |
| **[4] 도움말 / 진단** | • SAP 에러 메시지 해석<br>• 전표 처리 FAQ<br>• SAP 통신 상태 확인<br>• T코드 가이드 |

### 운영 룰 — System Prompt 박제

`suggested_prompts.yaml` 안에 명시된 룰셋:

```yaml
runtime_rules:
  date_conversion:
    "오늘": today
    "이번달": current_month
    "이전달": last_month
    # ...
  defaults:
    pernr: ${session_user}     # 자동 주입
    bukrs: "1200"              # 코스맥스
  hitl_triggers:
    amount_threshold_krw: 5000000   # 5백만원
    sensitive_categories: ["entertainment"]
    bulk_count_threshold: 10
  hallucination_guard:
    gl_whitelist_source: gl_master.json
    enforcement: strict        # GL 17개 외 거부
```

→ **위치**: `C:\mcp-fcm\config\suggested_prompts.yaml` (12.2 KB, 작성 완료)

---

## 4. 전표 위주 RAG — 자료 정리 우선순위

### 인덱싱 우선순위 (RAG 첫 구축)

| # | 자료 | 출처 | 우선순위 |
|:-:|---|---|:---:|
| 1 | **메시지 사전 60+건** | `메시지_사전_v1.md` (직전 챗봇_PoC) | ⭐⭐⭐ |
| 2 | **FAQ 4종** | 자금팀·전표결재·현업겸직·운영이슈 | ⭐⭐⭐ |
| 3 | **GL 마스터 17개** (환각 차단) | `gl_master.json` | ⭐⭐⭐ |
| 4 | **PPT 가이드** | ZFIR0132·ZFIR0053 프로세스 | ⭐⭐⭐ |
| 5 | **계정 결정 룰** | 가맹점 → 카테고리 → G/L | ⭐⭐⭐ (회사 매뉴얼 정리) |
| 6 | **부가세 룰** | 공제·불공제·간이·면세사업자 | ⭐⭐ |
| 7 | **사번 → Kostl** | HR 마스터 (PA0001 → ORGEH → T527X) | ⭐⭐⭐ (lookup) |
| 8 | **카드 데이터 패턴** | `08_전수분석/11_card_aq_distribution.md` | ⭐⭐ |
| 9 | **75필드 매핑** | `CHATBOT_FIELD_MAPPING.md` | ⭐⭐ (개발자용) |
| 10 | **T-code 가이드** | `T코드_가이드_전표사이클.md` | ⭐ |

### 기술 스택 — 챗봇_PoC 검증 끝

- **임베딩**: `bge-m3` (BAAI, Apache 2.0, 한·중·영, 8K 토큰, 1.5GB)
- **벡터 DB**: `ChromaDB` (Apache 2.0, Python 임베디드, SQLite/DuckDB 영속화)
- **인덱싱 코드**: 챗봇_PoC `embed_knowledge.py` 거의 그대로 재사용

### 셋업 작업 (1~2주)

```
1. ollama pull bge-m3              (반나절)
2. pip install chromadb            (수 분)
3. 자료 정리 (회계팀 분담)         (5~7일, 가장 큰 작업)
4. 인덱싱 코드 (Python ~100줄)     (1~2일)
5. mcp-fcm 검색 함수 통합 (~50줄)  (1~2일)
```

---

## 5. AWS 클라우드 운영 + OAuth 2.0 (Phase 6)

### 권장 스택

| 레이어 | 옵션 | 이유 |
|---|---|---|
| **사용자 인증** | AWS Cognito + 사내 IdP SAML federation | 사내 AD → Cognito → Open WebUI 단일 로그인 |
| **SAP 호출 인증** | OAuth 2.0 (S/4HANA 1809+) | 토큰 기반, refresh 자동, 클라우드 native |
| **Secret 관리** | AWS Secrets Manager | DPAPI 대체, rotation 자동 |
| **사내 SAP 접근** | AWS PrivateLink 또는 VPN 게이트웨이 | 사내 SAP를 AWS에서 안전 호출 |
| **로그·감사** | CloudWatch + S3 | ZFIT_MCP_LOG와 통합 |
| **컨테이너** | Docker + ECS/Fargate | mcp-fcm 컨테이너화 |
| **Auto-scaling** | ECS Service / Lambda | LLM 사용량 비례 |
| **DR** | 멀티 AZ + RDS/DynamoDB | 멱등성 캐시 영속화 |

### Kerberos vs OAuth 2.0 — AWS 환경 비교

| 항목 | Kerberos/SPNEGO | OAuth 2.0 (AWS 권장) |
|---|:---:|:---:|
| 환경 | 사내 (AD) 종속 | **사내·클라우드 모두** |
| AWS 적합도 | ❌ (NTP·DNS·AD trust 복잡) | ✅ |
| SAP 버전 | 모든 NW 7.x+ | S/4HANA 1809+ |
| 사용자 첫 인증 | 0회 (Windows 자동) | 1회 (브라우저 redirect) |
| 미래 호환성 | 사내 한정 | **클라우드 확장 OK** |

→ **AWS 운영이라면 OAuth 2.0 정답**. Kerberos는 사내 한정 옵션 (잠시 PoC라면 가능).

### DPAPI vs SSO 차이

| | DPAPI (현재) | SSO/OAuth |
|---|---|---|
| 본질 | **비밀번호 보관 보안** | **비밀번호 자체 제거** |
| 로그인 | 여전히 Basic Auth | 토큰 기반 |
| 운영 | 비번 정기 갱신 필요 | 토큰 자동 갱신 |

→ DPAPI는 PoC 보안. 운영은 SSO/OAuth.

---

## 6. 챗봇_PoC 자산 점검 — 정직 평가

### 종합 — 80% 주장은 과장, 실제 60% (코드) / 100% (자료)

| 카테고리 | 자산 수 | 그대로 재사용 | 재구성 필요 |
|---|:---:|:---:|:---:|
| 코드 | 5건 | 1 (gl_master.json) | 4 (card_api.py 등 MCP wrapping) |
| RAG 자료 | 10+건 | **10+ (100%)** | 0 |
| 설계 문서 | 10+건 | 10+ (참조 100%) | 0 |
| 분석 자료 | 4건 | 4 (참조 100%) | 0 |
| 운영 가이드 | 5+건 | 5+ (참조 100%) | 0 |

→ **자료·문서는 100%, 코드는 60%**. 종합 약 70%.

### 7단계 워크플로우 — 검증 완료 (CEQ 실호출)

`PoC_개발완료_20260419.md`에서 **백소현/우정사업본부 93,510원** 시나리오로 검증:

```
Step 1: /get_user_context        → 백소현/연구경영2팀/Kostl=R025/경(CoGS)
Step 2: /get_card_list           → ZFIT1080에서 카드 55건
Step 3: /get_card_transactions   → 미처리 1건 (우정사업본부 93,510원)
Step 4: 코스트센터 선택          → R025
Step 5: /suggest_gl_account      → 0061310010 세금과공과 (환각 차단 통과)
Step 6: /check_fi_document       → 검증 OK, BELNR(가)=PV2604190623
Step 7: /post_fi_document        → DRY-RUN 성공, ZFIT0002·0003 구조
```

→ **이게 정확히 mcp-fcm Phase 2의 도구들**. MCP 표준으로 wrapping만 하면 됨.

### 핵심 SAP 객체

| SAP 객체 | 역할 | 활용 |
|---|---|---|
| **ZFITCARD_AQ** | 카드 매입내역 자동 적재 | Phase 2 read source |
| **ZFIT1080** | 사번 → 카드 권한 | 카드 리스트 조회 |
| **ZFIR0132 / ZFIR0064 / ZFIR0210** | 카드 등록·상신·권한 T-code | Phase별 활용 |
| **ZFIT0002 / ZFIT0003** | 전표 헤더·아이템 | INSERT 대상 |
| **ZFCM_CARD_POSTING_SRV** | OData 서비스 (현재 mcp-fcm 사용) | ✅ 검증됨 |

### Phase 2 일정 추정 (자산 기반)

| 작업 | 일정 |
|---|---|
| 환경 셋업 (ChromaDB + bge-m3) | 반나절 |
| RAG 인덱싱 (메시지사전·FAQ·GL·PPT) | 3~5일 |
| Tool docstring + System Prompt 보강 | 2~3일 |
| 7개 도구 MCP wrapping (1개씩 점진) | 2~3주 |
| 통합 테스트 (백소현 시나리오 회귀) | 1주 |
| **합계** | **3~4주** |

→ 신규 빌드 (6~8주) 대비 **절반**.

→ 상세는 `assets_inventory.md` 참조.

---

## 7. 피어 리뷰 — LLM 자연어 파싱 가능성

### 시나리오별 정확도 예상 (qwen3.5:35b 단독)

| 시나리오 | 발화 예시 | 정확도 | 위험 |
|---|---|:---:|---|
| 단순 4필드 명시 | "사번 11221024가 어제 스타벅스 7천원 결제, 전표 생성" | **95%** | 거의 없음 |
| 모호한 명령 | "법인카드 미생성 보여줘" | **70%** | 사번·기간·법인 추출 — **세션 컨텍스트 필요** |
| 한국어 일자 | "이번달", "지난달", "최근 일주일" | **80%** | LLM 마음대로 해석. **System Prompt 룰 필요** |
| 멀티턴 지시어 | "1번이랑 3번 회의비로 처리" | **60%** | 직전 결과 매핑 — chat history 의존 |
| 룰 외 가맹점 | "○○○○○에서 1만원" | **50%** | LLM 추정 시 환각 위험 |
| 카테고리 모호 | "스타벅스 7천원 — 회의비? 식대?" | **60%** | RAG + HITL 필수 |
| 거액·이상 | "1억 결제 전표 생성" | 추출 95%, 검증 100% | **HITL 자동 차단** |

### 보강 효과 (5-Layer)

| 보강 단계 | 정확도 |
|---|:---:|
| 베이스 (qwen3.5:35b 단독) | 70~80% |
| + Tool docstring 발화 예시 | 80~85% |
| + System Prompt (페르소나·디폴트·일자 룰) | 85~90% |
| + RAG (가맹점·GL·메시지사전) | 90~93% |
| + LoRA (회사 발화 패턴 학습) | 93~96% |
| + **HITL** (사용자 확인) | **99%+** (실 운영 안전) |

→ **HITL 없으면 운영 불가**. 100%는 불가능. **추천 메시지·RAG·LoRA·HITL 다 동원해야 90%+**.

---

## 8. 다회차 시뮬레이션 — 6관점

### 현업 — "내가 뭘 해야 하나?"

**Before** (ZFIR0132): T-code 진입 → 카드 선택 → 14필드 입력 → 저장 → 상신. 1건당 5분.

**After** (mcp-fcm): 추천 메시지 클릭 → 리스트 → 카테고리 선택(필요시) → 확인. 1건당 30초~1분.

→ **시간 1/5 단축**. 자동화 Level 4 (예외만 사용자 개입).

### IT — "기술 가능? 유지보수?"

| 항목 | 평가 |
|---|:---:|
| 기술 구현 | ✅ 챗봇_PoC 7단계 검증 완료 |
| 유지보수 부담 | ⚠️ 중간 — RAG 자료 월 1회 갱신 |
| 모니터링 | TOOL CALL 성공률, RAG 정확도, LLM 매칭 |
| 장애 대응 | 멱등성 캐시 영속화(SQLite/RDS) 필수 |

⚠️ **RAG 자료 거버넌스가 핵심**.

### 감사 — "이력? 승인?"

| 요건 | 충족? |
|---|:---:|
| 모든 도구 호출 기록 | ✅ ZFIT_MCP_LOG |
| 사용자별 추적 | ⚠️ OAuth 도입 전엔 모호 |
| HITL (validate → execute) | ✅ 역분개·거액 |
| DRY-RUN 사전 검증 | ✅ |
| RAG 출처 추적 | ✅ ChromaDB 메타데이터 |

⚠️ **OAuth 도입 전엔 사용자별 추적 모호**.

### 경영진 — "ROI?"

| 항목 | 추정 |
|---|---|
| 절감 시간 | 일 200건 × 4분 = **일 13시간** |
| 인건비 환산 | 시간 3만원 × 13h × 240일 = **연 9,360만원** |
| 개발 비용 | 2~3개월 × 2명 = **2,000만원** |
| AWS 인프라 (연) | **1,200~2,400만원** |
| **순 ROI 1년차** | **약 6,000만원 절감** |
| **2년차+** | 연 7,000만원+ |

### 시간경과 — "3개월 뒤?"

| 변화 | 대응 |
|---|---|
| 새 가맹점 등장 | RAG 자료 갱신 (월간) |
| 회계 룰 변경 | 매뉴얼 업데이트 + 재인덱싱 |
| LLM 모델 업데이트 | LoRA 재학습 (분기) |
| SAP CTS 릴리스 | OData 호환성 검증 |

⚠️ **분기 LoRA 재학습 + 회계팀 자료 거버넌스 = 운영 인력 필수**.

### 다시 사용자 — "결국 할 일?"

```
1. 추천 메시지 클릭 (1초)
2. AI가 미생성 카드 5건 리스트 (5초)
3. 룰로 카테고리 자동 추천 (회의비/식대/교통비)
4. "1, 3번 OK / 2번은 식대 → 회의비 변경"
5. AI 검증 → BELNR 발번
```

→ 이전 14필드 입력 → **추가 정보 1~2개만**. **자동화 Level 4 달성**.

---

## 9. 일정 재조정 — Phase A~F

### 기존 (제안 — 과함) vs 재조정 (현실적)

```
[Phase A — 점검만, 이번 주]
  └ 챗봇_PoC 자산 인벤토리 (1일) ✅ 완료 (assets_inventory.md)
  └ 결과 기반 Phase B 1주 계획 확정 (반나절)

[Phase B — 환경·자료 준비, 2~3주]
  ├ ChromaDB + bge-m3 설치 (반나절)
  ├ 메시지사전·FAQ·GL마스터 ChromaDB 인덱싱 (3~5일)
  ├ Tool docstring 발화 예시 + System Prompt 보강 (3~5일)
  └ 추천 메시지 + 의도 매칭 정확도 검증 (3~5일)
     ⭐ 70~80% 정확도 예상 — 보강 효과 실측 필요

[Phase C — 도구 wrapping, 4~6주]
  ├ get_user_context — 1주
  ├ get_card_list / get_card_transactions — 2주 (SAP OData 가능성 검토)
  ├ post_fi_document (DRY-RUN 우선) — 1주
  └ HITL 2-step 검증 — 1주

[Phase D — 광범위 테스트, 1개월]
  └ FCM 8명 분담 실 사용 → 정확도·이슈 수집

[Phase E — 운영 이전, 후반]
  ├ AWS OAuth 2.0 + Cognito
  ├ Secrets Manager 이전
  ├ 컨테이너화 (Docker + ECS)
  └ PrivateLink 사내 SAP 연결

[Phase F — LoRA 학습, 6개월+ 누적 후]
  └ 운영 데이터 1,000+건 누적 후 LoRA 시드
```

→ **총 3~4개월** (Phase A~D), 그 후 운영 이전 + LoRA.

---

## 10. 결정 필요 질문 5가지 + 누락 항목 6가지

### 결정 필요 질문 (시작 전)

| # | 질문 | 영향 | 담당 |
|:-:|---|---|---|
| **Q1** | SAP 측에서 ZFITCARD_AQ → OData 서비스 빌드 가능? | Phase 2 가능 여부 | BASIS·ABAP |
| **Q2** | 현업 사용자가 Open WebUI에 본인 사번으로 로그인하나? | 사번 자동 vs 매번 명시 | IT 인프라 |
| **Q3** | AWS 운영 이전 시점은 언제? | OAuth 2.0 도입 일정 | 임원 |
| **Q4** | 운영 1차 = 서비스 계정 OK? OAuth 필수? | 감사 요건 | 감사·보안 |
| **Q5** | 회계팀이 RAG 자료 정기 갱신 가능? (월 1회) | 운영 거버넌스 | 회계팀 |

→ **Q1, Q2가 가장 결정적**.

### 누락된 설계 항목

| # | 항목 | 영향 | 결정 시점 |
|:-:|---|---|---|
| 1 | 세션 컨텍스트 주입 (사번 자동) | 매 발화마다 사번 명시 vs 자동 채움 | Phase 2 시작 전 |
| 2 | 권한 관리 (ZFIT1080) | 본인 카드만 보도록 | Phase 2 |
| 3 | 한국어 일자 변환 룰 | "이번달" → 정확 변환 | System Prompt 박제 (✅ suggested_prompts.yaml) |
| 4 | 결재 통합 (ZFIR0064) | mcp-fcm이 결재상신까지? | Phase 5+ |
| 5 | 감사 로그 (ZFIT_MCP_LOG) | 모든 호출 → SAP 기록 | 운영 이전 필수 |
| 6 | 동시성·잠금 | 같은 카드 두 명 동시 처리 | Phase 2 |

---

## 11. 위험 요소 및 대응

| # | 위험 | 영향 | 대응 |
|:-:|---|:---:|---|
| 1 | SAP 측 OData 서비스 빌드 필요 | 🔴 높음 | BASIS·ABAP 협의 (1~2주) |
| 2 | 세션 컨텍스트 주입 미해결 | 🔴 높음 | Open WebUI ↔ mcp-fcm 사용자 식별 설계 |
| 3 | qwen3.5:35b 의도 매칭 정확도 70% | 🟡 중간 | 추천 메시지·RAG·HITL 다 동원 |
| 4 | 회계팀 자료 정리 부담 | 🟡 중간 | 점진적 — 가맹점 50개부터 시작 |
| 5 | AWS 인프라 비용 | 🟡 중간 | 사용량 모니터링, 캐싱 강화 |
| 6 | OAuth 2.0 SAP 측 활성화 시간 | 🟡 중간 | BASIS와 미리 협의 (3~4주 소요 가능) |
| 7 | 현업 학습 곡선 | 🟢 낮음 | 추천 메시지로 진입 장벽 ↓ |

---

## 12. 다음 액션

### 즉시 가능 (제 작업, 환경 의존 없음)
- ✅ **챗봇_PoC 자산 인벤토리** — `assets_inventory.md` (완료)
- ✅ **suggested_prompts.yaml** — `config/suggested_prompts.yaml` (완료)
- ✅ **방향성·결정 정리** — 본 문서 (완료)

### 외부 협의 필요 (FCM·SAP·임원)
- 🔲 **Q1 협의** — ZFITCARD_AQ OData 가능 여부 (BASIS·ABAP, 1~2주)
- 🔲 **Q2 협의** — Open WebUI ↔ mcp-fcm 세션 식별 (IT 인프라)
- 🔲 **Q3 결정** — AWS 운영 이전 시점 (임원)
- 🔲 **Q4 결정** — 서비스 계정 vs OAuth 운영 1차 (감사·보안)
- 🔲 **Q5 합의** — 회계팀 RAG 자료 갱신 주기 (회계팀)

### 환경 셋업 필요 (제 작업 가능, 환경 준비 후)
- 🔲 **ChromaDB + bge-m3 설치 + RAG 인덱싱** (1~2주)
- 🔲 **LLM 의도 매칭 정확도 검증 PoC** (10개 발화 실측, 1주)

### 운영 이전 (Phase 6)
- 🔲 **AWS 인프라 설계 문서** — OAuth 2.0 + Cognito + PrivateLink + ECS

---

## 부록 — 본 세션의 산출물 (디스크 저장 위치)

| 파일 | 위치 | 크기 | 용도 |
|---|---|:---:|---|
| **이 문서** (Phase 2 방향성·검토) | `C:\mcp-fcm\docs\Phase2_방향성_검토.md` | ~17KB | 세션 정리 |
| 자산 인벤토리 | `C:\mcp-fcm\docs\assets_inventory.md` | 11.9KB | 챗봇_PoC 자산 매핑 |
| 추천 메시지 | `C:\mcp-fcm\config\suggested_prompts.yaml` | 12.2KB | UX 진입점 + 운영 룰 |
| 학습 노트 (이전 세션) | `C:\mcp-fcm\docs\학습_MCP_FCM.md` | 27.4KB | AI/MCP 개념 학습 |
| FCM AI 사용 현황 보고 | `C:\mcp-fcm\docs\mcp_fcm_architecture.html` | ~80KB | 임원·팀장 보고 |
| CLAUDE.md (개발자 가이드) | `C:\mcp-fcm\CLAUDE.md` | — | 아키텍처 가이드 |
| 이어받기 | `C:\mcp-fcm\_이어받기.md` | — | 다음 세션 진입점 |

---

## 핵심 결론 5가지

1. **Phase 2 방향 = 추천 메시지 + 전표 위주 RAG + AWS OAuth**. 챗봇_PoC가 처음부터 AWS Prescriptive Guidance 따라 설계되어 있어 정합.

2. **챗봇_PoC 자산 재사용 비율 자료 100% / 코드 60%** (총 70%). 80% 주장은 과장. 실제 Phase 2는 **3~4주 작업** (신규 빌드 6~8주 대비 절반).

3. **LLM 자연어 파싱 정확도 = 70~80%** (qwen3.5:35b 단독). 보강 5-Layer 다 동원하면 90%+, **HITL 없으면 운영 불가**.

4. **시작 전 결정 필수 5가지** — ZFITCARD_AQ OData, 세션 식별, AWS 시점, 운영 1차 인증, RAG 거버넌스. **Q1·Q2가 결정적**.

5. **자동화 Level 4** (예외만 사용자 개입) 달성 가능. 현업 시간 1/5 단축, 연 6,000만원+ 절감 추정.

---

> **본 문서는 Phase 2 시작 전 의사결정 회의 자료**. Q1~Q5 답이 정해지면 Phase B 본격 시작.
