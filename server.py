"""mcp-fcm — FCM 팀 SAP 비즈니스 트랜잭션 MCP 서버

Phase 1 도구:
  - post_fi_card_expense  : 법인카드 전표 생성 (ZFIR0132, shell 단계)
  - post_check_login      : SAP 로그인/통신 진단 (DPAPI 우회, config_test.json)

raw OData CRUD 디버깅은 자매 프로젝트 mcp-sap-odata 사용.
"""

import json
import logging
import time
from pathlib import Path

from mcp.server.fastmcp import FastMCP

from odata_client import ODataClient

# ── 로깅 ──────────────────────────────────────────────────────────

LOG_DIR = Path(__file__).parent / "logs"
LOG_DIR.mkdir(exist_ok=True)

_fmt = logging.Formatter("%(asctime)s [%(levelname)s] %(name)s: %(message)s")
_file_h = logging.FileHandler(LOG_DIR / "mcp_fcm.log", encoding="utf-8")
_file_h.setFormatter(_fmt)
_console_h = logging.StreamHandler()
_console_h.setFormatter(_fmt)
logging.basicConfig(level=logging.INFO, handlers=[_file_h, _console_h], force=True)

# FastMCP/MCP 내부 로그 강제 노출 — LLM이 tools/list만 했는지 tools/call까지 했는지 구분용
logging.getLogger("mcp").setLevel(logging.DEBUG)
logging.getLogger("mcp.server").setLevel(logging.DEBUG)
logging.getLogger("mcp.server.fastmcp").setLevel(logging.DEBUG)
logging.getLogger("mcp.server.lowlevel").setLevel(logging.DEBUG)

log = logging.getLogger("mcp-fcm")


# ── 설정 (Phase 1 진단용 — DPAPI 우회 평문 비번) ──────────────────

TEST_CONFIG_PATH = Path(__file__).parent / "config_test.json"


def load_test_config() -> dict:
    if not TEST_CONFIG_PATH.exists():
        raise FileNotFoundError(
            f"테스트 설정 없음: {TEST_CONFIG_PATH} — host/client/user/password 채우기"
        )
    with open(TEST_CONFIG_PATH, "r", encoding="utf-8") as f:
        return json.load(f)


# ── MCP 서버 ──────────────────────────────────────────────────────

mcp = FastMCP(
    "mcp-fcm",
    instructions=(
        "FCM 팀 SAP 비즈니스 트랜잭션 MCP. "
        "현업이 자연어로 부탁하면 LLM이 tool을 호출 → SAP에 데이터 생성/변경. "
        "Phase 1: 법인카드 전표 생성, SAP 통신 진단."
    ),
    host="127.0.0.1",
    port=8091,  # mcp-sap-odata(8090)와 충돌 방지
)


# ── Tool: 법인카드 전표 생성 (Phase 3 — 진짜 SAP POST) ──────────

# 멱등성 in-memory store. 운영 시 SQLite/ZFIT_MCP_LOG로 교체.
_idempotency_cache: dict[str, dict] = {}

# Phase 3 PoC 검증값 (2026-04-26 CEQ에서 BELNR 3100000030 생성 성공 시점).
# 운영 이전 시 사번 → Lifnr/Hkont/Kostl 매핑 테이블 조회로 교체 (ZCMT0030 등).
_PHASE3_DEFAULTS = {
    "bukrs": "1200",
    "lifnr": "0000501383",   # 카드사 Lifnr
    "hkont": "0051107011",   # 회의비 G/L 계정 (Bukrs 1200 유효)
    "kostl": "M003",         # 코스트센터
    "mwskz": "V5",           # 공제 세금코드
}


@mcp.tool()
async def post_fi_card_expense(
    pernr: str,
    doc_date: str,
    amount: str,
    merchant: str,
    bukrs: str = "",
    scenario_hint: str = "",
    client_ref_id: str = "",
) -> str:
    """법인카드 사용내역으로 회계 전표를 생성합니다 (실제 SAP 전표 발번).

    SAP `ZFCM_CARD_POSTING_SRV` OData 서비스로 POST → 진짜 BELNR 반환.
    24h 이내 동일 client_ref_id 재호출 시 캐시된 BELNR 반환 (멱등).
    SAP 비즈니스 검증 실패 시 SAP가 한국어로 알려주는 메시지(MsgType='E') 그대로 노출.

    Args:
        pernr: 사번 8자리 (예: '11221024')
        doc_date: 사용일자 YYYYMMDD (예: '20260418')
        amount: 사용금액 KRW 정수 (예: '50000'). 부가세는 1/11로 자동 계산 (10%)
        merchant: 가맹점명 (예: '스타벅스 강남점') — 전표 텍스트 BKTXT에 반영
        bukrs: 회사코드 (미지정 시 PoC 기본값 1200)
        scenario_hint: '일반'/'PG'/'취소'/'불공제' (현 단계 미사용, Phase 4 대비)
        client_ref_id: 멱등성 UUID (미지정 시 서버 자동 생성)
    """
    # ── Step 0. 진입 ────────────────────────────────────────────
    log.info("┌─────────────────────────────────────────────────────────────")
    log.info("│ ▶ TOOL CALL: post_fi_card_expense")
    log.info(f"│   pernr={pernr!r} doc_date={doc_date!r} amount={amount!r}")
    log.info(f"│   merchant={merchant!r} bukrs={bukrs!r} scenario_hint={scenario_hint!r}")
    log.info(f"│   client_ref_id={client_ref_id!r}")

    out = ["## 법인카드 전표 생성 (Phase 3 OData)\n"]

    # ── Step 1. 입력 정규화 + 멱등성 키 ────────────────────────
    log.info("├─ Step 1. 입력 정규화 + 멱등성 키 처리")
    if not client_ref_id:
        import uuid
        client_ref_id = str(uuid.uuid4())
        log.info(f"│   client_ref_id 자동 생성: {client_ref_id}")
    else:
        log.info(f"│   client_ref_id 사용자 지정: {client_ref_id}")

    if client_ref_id in _idempotency_cache:
        cached = _idempotency_cache[client_ref_id]
        log.info(f"│   ✅ 멱등성 hit — 기존 BELNR 반환: {cached.get('Belnr')}")
        out.append("### ♻️ 멱등성 — 기존 결과 반환 (24h 내 동일 client_ref_id)")
        out.append(f"- BELNR: **`{cached.get('Belnr')}`**")
        out.append(f"- Gjahr: `{cached.get('Gjahr')}` / Bukrs: `{cached.get('Bukrs')}`")
        log.info("│ ◀ RETURN: 멱등성 캐시 응답")
        log.info("└─────────────────────────────────────────────────────────────")
        return "\n".join(out)

    out.append("### Step 1. 입력 처리")
    out.append(f"- 사번: `{pernr}` / 가맹점: `{merchant}` / 일자: `{doc_date}` / 금액: `{amount}`")
    out.append(f"- client_ref_id: `{client_ref_id}` (신규)\n")

    # ── Step 2. 비즈니스 필드 결정 ─────────────────────────────
    log.info("├─ Step 2. 비즈니스 필드 결정")
    try:
        amount_int = int(amount)
        wmwst = round(amount_int / 11)  # 한국 부가세 10% — 11000원 = 부가세 1000원
        wrbtr = amount_int
    except ValueError as e:
        log.error(f"│   ❌ amount 파싱 실패: {e}")
        out.append(f"### ❌ Step 2. amount 형식 오류 — `{amount}` (정수 문자열이어야 함)")
        return "\n".join(out)

    bukrs_use = bukrs or _PHASE3_DEFAULTS["bukrs"]
    gjahr = doc_date[:4] if len(doc_date) >= 4 else "2026"
    bktxt = (f"카드 {merchant}")[:25]  # ZFCM BKTXT max 25자

    fields = {
        "Belnr": "",
        "Gjahr": gjahr,
        "Bukrs": bukrs_use,
        "Lifnr": _PHASE3_DEFAULTS["lifnr"],
        "Wrbtr": str(wrbtr),
        "Wmwst": str(wmwst),
        "Mwskz": _PHASE3_DEFAULTS["mwskz"],
        "Hkont": _PHASE3_DEFAULTS["hkont"],
        "Kostl": _PHASE3_DEFAULTS["kostl"],
        "Bldat": doc_date,
        "Budat": doc_date,
        "Bktxt": bktxt,
        "MsgType": "",
        "Message": "",
    }
    log.info(f"│   bukrs={bukrs_use} gjahr={gjahr} wrbtr={wrbtr} wmwst={wmwst}")
    log.info(f"│   lifnr={fields['Lifnr']} hkont={fields['Hkont']} kostl={fields['Kostl']}")

    out.append("### Step 2. 비즈니스 필드 결정")
    out.append(f"- 회사코드: `{bukrs_use}` / 회계연도: `{gjahr}`")
    out.append(f"- 총액(Wrbtr): **{wrbtr:,}원** / 부가세(Wmwst, 자동 1/11): **{wmwst:,}원**")
    out.append(f"- 카드사(Lifnr): `{fields['Lifnr']}` / G/L(Hkont): `{fields['Hkont']}`")
    out.append(f"- 코스트센터(Kostl): `{fields['Kostl']}` / 세금(Mwskz): `{fields['Mwskz']}`\n")

    # ── Step 3. config 로드 + SAP 클라이언트 ──────────────────
    log.info("├─ Step 3. config_test.json 로드 + SAP 클라이언트")
    try:
        cfg = load_test_config()
    except Exception as e:
        log.exception("│   ❌ config 로드 실패")
        out.append(f"### ❌ Step 3. config 로드 실패\n```\n{type(e).__name__}: {e}\n```")
        return "\n".join(out)
    if cfg.get("password") == "여기에_평문비밀번호_입력":
        log.warning("│   ❌ password placeholder 미교체")
        out.append("### ❌ Step 3. config_test.json password placeholder 미교체")
        return "\n".join(out)
    log.info(f"│   host={cfg['host']} client={cfg['client']} user={cfg['user']}")
    out.append("### Step 3. SAP 자격증명")
    out.append(f"- Host: `{cfg['host']}` / Client: `{cfg['client']}` / User: `{cfg['user']}`\n")

    sap = ODataClient(host=cfg["host"], client=str(cfg["client"]),
                      user=cfg["user"], password=cfg["password"])

    # ── Step 4. SAP POST (CSRF 자동 처리) ─────────────────────
    path = "/sap/opu/odata/sap/ZFCM_CARD_POSTING_SRV/ZCardDocumentSet"
    log.info("├─ Step 4. SAP POST")
    log.info(f"│   📥 IN : POST {cfg['host']}{path}")
    log.info(f"│         body fields: {list(fields.keys())}")

    out.append("### Step 4. SAP POST")
    out.append("#### 📥 IN — Request")
    out.append("```http")
    out.append(f"POST {cfg['host']}{path}?sap-client={cfg['client']}")
    out.append("Content-Type: application/json")
    out.append(f"Authorization: Basic *** (user={cfg['user']})")
    out.append("```")
    out.append("```json")
    out.append(json.dumps(fields, ensure_ascii=False, indent=2))
    out.append("```\n")

    try:
        t0 = time.time()
        resp = await sap.post(path, fields)
        ms = int((time.time() - t0) * 1000)
        log.info(f"│   📤 OUT: HTTP {resp.status_code} ({ms}ms) body={len(resp.text):,}자")

        out.append("#### 📤 OUT — Response")
        out.append(f"- HTTP **{resp.status_code}** ({ms}ms)")
        out.append(f"- Body 길이: **{len(resp.text):,} bytes**\n")

        # ── Step 5. 응답 분석 ──────────────────────────────────
        log.info("├─ Step 5. 응답 분석 (MsgType 분기)")
        try:
            payload = resp.json()
        except Exception as e:
            log.error(f"│   ❌ JSON 파싱 실패: {e}")
            out.append(f"### ❌ Step 5. JSON 파싱 실패\n```\n{resp.text[:500]}\n```")
            return "\n".join(out)

        d = payload.get("d", {}) if isinstance(payload, dict) else {}
        belnr = d.get("Belnr", "")
        msg_type = d.get("MsgType", "")
        message = d.get("Message", "")
        log.info(f"│   Belnr={belnr!r} MsgType={msg_type!r} Message={message!r}")

        if msg_type == "S" and belnr:
            log.info(f"│   ✅ 전표 생성 성공: BELNR={belnr}")
            _idempotency_cache[client_ref_id] = {
                "Belnr": belnr, "Gjahr": d.get("Gjahr"), "Bukrs": d.get("Bukrs"),
            }
            out.append("### Step 5. 응답 분석")
            out.append("- MsgType: `S` (Success)")
            out.append(f"- Message: `{message}`\n")
            out.append("### 🎉 전표 생성 완료")
            out.append("| 항목 | 값 |")
            out.append("|---|---|")
            out.append(f"| **BELNR** | **`{belnr}`** |")
            out.append(f"| Gjahr | `{d.get('Gjahr')}` |")
            out.append(f"| Bukrs | `{d.get('Bukrs')}` |")
            out.append(f"| 금액 | {wrbtr:,}원 (부가세 {wmwst:,}원 포함) |")
            out.append(f"\n→ SAP GUI 조회: **FB03 → {d.get('Bukrs')} / {belnr} / {d.get('Gjahr')}**")
        elif msg_type == "E":
            log.warning(f"│   ❌ SAP 비즈니스 에러: {message}")
            out.append("### ❌ Step 5. SAP 비즈니스 검증 실패")
            out.append("- MsgType: `E` (Error)")
            out.append(f"- **SAP 메시지**: {message}")
            out.append("\n_입력 데이터 또는 마스터 데이터 확인 필요_")
        else:
            log.warning(f"│   ⚠️ 비정상 응답: msg_type={msg_type!r}")
            out.append("### ⚠️ Step 5. 예상치 못한 응답")
            out.append(f"```json\n{json.dumps(d, ensure_ascii=False, indent=2)[:500]}\n```")

    except Exception as e:
        log.exception("│   ❌ POST 예외")
        out.append(f"### ❌ Step 4~5. 네트워크/예외\n```\n{type(e).__name__}: {e}\n```")
    finally:
        await sap.close()

    result = "\n".join(out)
    log.info(f"│ ◀ RETURN: post_fi_card_expense ({len(result)}자)")
    log.info("└─────────────────────────────────────────────────────────────")
    return result


# ── Tool: SAP 통신 진단 ─────────────────────────────────────────

@mcp.tool()
async def post_check_login() -> str:
    """SAP 로그인 + 통신 풀 검증 (4단계 진단).

    'SAP 살아있어?' / 'SAP 통신 테스트' / 'SAP 데이터 조회 가능?' 같은 발화에서 호출.
    config_test.json(평문)을 사용. SAP 측 수정 없이 표준 catalog service만 호출.

    검증 단계:
      1. config 로드 (평문 비번)
      2. SAP HTTPS 연결 ($metadata HEAD)
      3. Basic Auth 통과 + Server 헤더 확인
      4. 실제 데이터 조회 (catalog ServiceCollection 5건 — JSON 응답)
    """
    log.info("┌─────────────────────────────────────────────────────────────")
    log.info("│ ▶ TOOL CALL: post_check_login (인자 없음)")
    log.info("├─ Step 1. config_test.json 로드 시도")

    lines = ["## SAP 통신 풀 검증 (로그인 + 데이터 조회)\n"]

    # Step 1. 설정 로드
    try:
        cfg = load_test_config()
        host = cfg["host"]
        client = str(cfg["client"])
        user = cfg["user"]
        password = cfg["password"]
        label = cfg.get("system_label", "(라벨없음)")
        if password == "여기에_평문비밀번호_입력":
            log.warning("│   ❌ password placeholder 미교체")
            lines.append("### ❌ Step 1. config_test.json")
            lines.append("- password 필드가 placeholder 그대로입니다.\n")
            log.info("└─ (placeholder 비번으로 조기 종료)")
            return "\n".join(lines)
        log.info(f"│   ✅ host={host} client={client} user={user} pwdlen={len(password)}")
        lines.append("### ✅ Step 1. config_test.json 로드")
        lines.append(f"- 시스템: `{label}`")
        lines.append(f"- Host: `{host}`")
        lines.append(f"- Client: `{client}`")
        lines.append(f"- User: `{user}`")
        lines.append(f"- 비번 길이: {len(password)}자\n")
    except FileNotFoundError as e:
        log.error(f"│   ❌ config_test.json 없음: {e}")
        lines.append("### ❌ Step 1. 설정 파일 없음")
        lines.append(f"```\n{e}\n```\n")
        log.info("└─ (설정파일 없음으로 종료)")
        return "\n".join(lines)
    except Exception as e:
        log.exception("│   ❌ config 로드 예외")
        lines.append("### ❌ Step 1. config 로드 실패")
        lines.append(f"```\n{type(e).__name__}: {e}\n```\n")
        log.info("└─ (config 예외로 종료)")
        return "\n".join(lines)

    # Step 2~3. SAP 호출
    endpoint = "/sap/opu/odata/iwfnd/catalogservice/$metadata"
    log.info(f"├─ Step 2. SAP 호출 → GET {host}{endpoint} (Basic Auth: {user})")
    sap = ODataClient(host=host, client=client, user=user, password=password)
    try:
        lines.append("### Step 2. SAP HTTPS 연결 시도")
        lines.append(f"- 엔드포인트: `{endpoint}`")
        t0 = time.time()
        resp = await sap.get_xml(endpoint)
        ms = int((time.time() - t0) * 1000)
        status = resp.status_code
        server_hdr = resp.headers.get("server", "(없음)")
        csrf = resp.headers.get("x-csrf-token", "")
        csrf_short = (csrf[:24] + "...") if len(csrf) > 24 else (csrf or "(없음)")
        log.info(f"│   응답: HTTP {status} ({ms}ms) server={server_hdr!r} body={len(resp.text)}자")

        if status == 200:
            lines.append(f"- ✅ 연결 성공 ({ms}ms)\n")
            lines.append("### ✅ Step 3. 인증 + 응답")
            lines.append("- HTTP 상태: **200 OK**")
            lines.append(f"- Server: `{server_hdr}`")
            lines.append(f"- CSRF: `{csrf_short}` (Basic Auth 통과)")
            lines.append(f"- 본문 길이: {len(resp.text)}자\n")

            # Step 4. 데이터 조회 검증 (catalog ServiceCollection top 5) — 단순 smoke test
            data_path = "/sap/opu/odata/iwfnd/catalogservice/ServiceCollection"
            log.info(f"├─ Step 4. 데이터 조회 검증 → GET {data_path}?$top=5")
            try:
                t1 = time.time()
                resp2 = await sap.get(data_path, {"$top": "5"})
                ms2 = int((time.time() - t1) * 1000)
                log.info(f"│   응답: HTTP {resp2.status_code} ({ms2}ms) body={len(resp2.text):,}자")
                if resp2.status_code == 200:
                    results = (resp2.json().get("d") or {}).get("results") or []
                    lines.append(f"### ✅ Step 4. 데이터 조회 OK ({ms2}ms, {len(results)}건)")
                    lines.append(f"- 엔드포인트: `{data_path}?$top=5`\n")
                    if results:
                        lines.append("| # | Service ID | Title |")
                        lines.append("|---|---|---|")
                        for i, it in enumerate(results[:5], 1):
                            sid = it.get("ID") or "?"
                            title = (it.get("Title") or "")[:50]
                            lines.append(f"| {i} | `{sid}` | {title} |")
                    lines.append("\n### 🎉 SAP 통신 풀 검증 — 로그인 + 데이터 조회 OK")
                else:
                    lines.append(f"### ⚠️ Step 4. 데이터 조회 실패 — HTTP {resp2.status_code}")
                    lines.append("\n### ✅ Step 3까지는 정상 — 데이터 권한만 확인 필요")
            except Exception as e:
                log.exception("│   ❌ Step 4 예외")
                lines.append(f"### ⚠️ Step 4. 예외 — `{type(e).__name__}: {e}`")
                lines.append("\n### ✅ Step 3까지는 정상")
        elif status == 401:
            lines.append(f"- ❌ 인증 실패 ({ms}ms)\n")
            lines.append("### ❌ Step 3. 401 Unauthorized")
            lines.append("- User/Password 또는 client 잘못됨")
            lines.append(f"- 본문: `{resp.text[:200]}`\n")
        elif status == 403:
            lines.append(f"- ⚠️ 권한 부족 ({ms}ms)\n")
            lines.append("### ⚠️ Step 3. 403 Forbidden")
            lines.append("- 로그인은 성공, catalog service 접근권한 없음")
            lines.append(f"- Server: `{server_hdr}`\n")
        else:
            lines.append(f"- ❓ 비정상 상태 ({ms}ms)\n")
            lines.append(f"### ❓ Step 3. HTTP {status}")
            lines.append(f"- Server: `{server_hdr}`")
            lines.append(f"- Body: `{resp.text[:300]}`\n")

    except Exception as e:
        log.exception("│   ❌ SAP 호출 예외")
        lines.append("- ❌ 예외 발생\n")
        lines.append("### ❌ Step 2~3. 네트워크/SSL 에러")
        lines.append(f"```\n{type(e).__name__}: {e}\n```")
        lines.append("- 흔한 원인: VPN 미연결, host DNS 안 됨, 방화벽, SSL 인증서")
    finally:
        await sap.close()

    result = "\n".join(lines)
    log.info(f"│ ◀ RETURN: post_check_login ({len(result)}자)")
    log.info("└─────────────────────────────────────────────────────────────")
    return result


# ── 진입점 ────────────────────────────────────────────────────────

def _registered_tools() -> list[str]:
    """등록된 tool 이름 리스트. FastMCP 버전 차이 흡수."""
    mgr = getattr(mcp, "_tool_manager", None) or getattr(mcp, "tool_manager", None)
    if mgr is None:
        return []
    t = getattr(mgr, "_tools", None) or getattr(mgr, "tools", None) or {}
    return list(t.keys())


if __name__ == "__main__":
    tools = _registered_tools()
    log.info("=" * 70)
    log.info("mcp-fcm 시작 — Streamable HTTP @ 127.0.0.1:8091")
    log.info(f"등록 Tools ({len(tools)}개): {tools or '(자동 조회 실패)'}")
    log.info("=" * 70)
    log.info("진단 신호 가이드:")
    log.info("  • 'Processing request of type ListToolsRequest'    → LLM이 도구 목록 조회")
    log.info("  • 'Processing request of type CallToolRequest'     → LLM이 도구 호출 시도")
    log.info("  • '┌──...▶ TOOL CALL'                              → 실제 도구 함수 진입")
    log.info("  • CallToolRequest는 있는데 ▶ TOOL CALL이 없으면     → MCP 라우팅 문제")
    log.info("  • ListToolsRequest만 있고 CallToolRequest 없으면    → LLM이 호출 결정 안 함 (모델 hallucination)")
    log.info("=" * 70)
    mcp.run(transport="streamable-http")
