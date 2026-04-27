"""SAP OData HTTP 클라이언트 — V2/V4 지원, CSRF 자동 처리, 자체서명 인증서 허용"""

import ssl
import json
import xml.etree.ElementTree as ET
from typing import Any
from urllib.parse import quote, urlencode

import httpx


class ODataClient:
    """SAP S/4HANA OData 클라이언트

    - Basic Auth + CSRF 토큰 자동 관리
    - 자체서명 인증서 허용 (사내 SAP)
    - OData V2/V4 JSON 응답 자동 파싱
    """

    def __init__(self, host: str, client: str, user: str, password: str):
        self.host = host.rstrip("/")
        self.client = client
        self._csrf_token: str | None = None
        self._http = httpx.AsyncClient(
            auth=(user, password),
            verify=False,  # 사내 자체서명 인증서
            timeout=60.0,
            follow_redirects=True,
        )

    async def close(self):
        await self._http.aclose()

    # ── CSRF 토큰 ─────────────────────────────────────────────────

    async def fetch_csrf(self, service_root: str = "/sap/opu/odata/sap/") -> str:
        """CSRF 토큰 가져오기.

        SAP 일부 환경(CEQ 검증)은 **서비스 root별 토큰**을 요구.
        POST 시 호출자(post 메서드)가 해당 서비스 root를 넘김.
        """
        url = f"{self.host}{service_root}?sap-client={self.client}"
        resp = await self._http.head(url, headers={"x-csrf-token": "fetch"})
        self._csrf_token = resp.headers.get("x-csrf-token", "")
        return self._csrf_token

    def _write_headers(self) -> dict:
        """쓰기 요청용 공통 헤더"""
        return {
            "Accept": "application/json",
            "Content-Type": "application/json",
            "x-csrf-token": self._csrf_token or "",
        }

    # ── 기본 HTTP 메서드 ──────────────────────────────────────────

    async def get(self, path: str, params: dict | None = None) -> httpx.Response:
        """GET 요청"""
        url = f"{self.host}{path}"
        p = {"sap-client": self.client, "$format": "json"}
        if params:
            p.update(params)
        return await self._http.get(url, params=p, headers={"Accept": "application/json"})

    async def get_xml(self, path: str) -> httpx.Response:
        """GET XML 응답 (metadata 등)"""
        url = f"{self.host}{path}"
        params = {"sap-client": self.client}
        return await self._http.get(url, params=params, headers={"Accept": "application/xml"})

    async def post(self, path: str, data: dict) -> httpx.Response:
        """POST (Create Entity). CSRF는 해당 서비스 root에서 fetch."""
        # path = /sap/opu/odata/sap/<SERVICE>/<EntitySet> → service_root = /sap/opu/odata/sap/<SERVICE>/
        service_root = path.rsplit("/", 1)[0] + "/"
        if not self._csrf_token:
            await self.fetch_csrf(service_root)
        url = f"{self.host}{path}?sap-client={self.client}"
        resp = await self._http.post(url, headers=self._write_headers(), json=data)
        # CSRF 만료/거부 시 재시도 (403, x-csrf-token: Required)
        if resp.status_code == 403:
            await self.fetch_csrf(service_root)
            resp = await self._http.post(url, headers=self._write_headers(), json=data)
        return resp

    async def patch(self, path: str, data: dict) -> httpx.Response:
        """PATCH (Update Entity)"""
        if not self._csrf_token:
            await self.fetch_csrf()
        url = f"{self.host}{path}?sap-client={self.client}"
        resp = await self._http.patch(url, headers=self._write_headers(), json=data)
        if resp.status_code == 403:
            await self.fetch_csrf()
            resp = await self._http.patch(url, headers=self._write_headers(), json=data)
        return resp

    async def put(self, path: str, data: dict) -> httpx.Response:
        """PUT (Replace Entity)"""
        if not self._csrf_token:
            await self.fetch_csrf()
        url = f"{self.host}{path}?sap-client={self.client}"
        resp = await self._http.put(url, headers=self._write_headers(), json=data)
        if resp.status_code == 403:
            await self.fetch_csrf()
            resp = await self._http.put(url, headers=self._write_headers(), json=data)
        return resp

    async def delete(self, path: str) -> httpx.Response:
        """DELETE"""
        if not self._csrf_token:
            await self.fetch_csrf()
        url = f"{self.host}{path}?sap-client={self.client}"
        headers = {"x-csrf-token": self._csrf_token or ""}
        resp = await self._http.delete(url, headers=headers)
        if resp.status_code == 403:
            await self.fetch_csrf()
            headers["x-csrf-token"] = self._csrf_token or ""
            resp = await self._http.delete(url, headers=headers)
        return resp

    # ── OData 응답 파싱 ───────────────────────────────────────────

    @staticmethod
    def parse_response(resp: httpx.Response) -> dict[str, Any]:
        """OData JSON 응답 → 통합 형식으로 변환

        V2: {"d": {"results": [...]}} 또는 {"d": {...}}
        V4: {"value": [...]} 또는 {...}
        """
        if resp.status_code >= 400:
            # 에러 응답 파싱
            try:
                err = resp.json()
                msg = (
                    err.get("error", {}).get("message", {}).get("value", "")
                    or str(err)
                )
            except Exception:
                msg = resp.text[:500]
            return {"error": True, "status": resp.status_code, "message": msg}

        if not resp.text.strip():
            return {"success": True, "status": resp.status_code}

        try:
            data = resp.json()
        except Exception:
            return {"raw": resp.text[:2000]}

        # V2 형식
        if "d" in data:
            d = data["d"]
            if isinstance(d, dict) and "results" in d:
                result = {"results": d["results"], "count": len(d["results"])}
                if "__count" in d:
                    result["total_count"] = int(d["__count"])
                if "__next" in d:
                    result["next_link"] = d["__next"]
                return result
            return {"result": d}

        # V4 형식
        if "value" in data:
            result = {"results": data["value"], "count": len(data["value"])}
            if "@odata.count" in data:
                result["total_count"] = data["@odata.count"]
            if "@odata.nextLink" in data:
                result["next_link"] = data["@odata.nextLink"]
            return result

        return {"result": data}


# ── $metadata 파서 ────────────────────────────────────────────────

# OData EDMX 네임스페이스
NS = {
    "edmx": "http://schemas.microsoft.com/ado/2007/06/edmx",
    "edm": "http://schemas.microsoft.com/ado/2008/09/edm",
    # V4 네임스페이스
    "edmx4": "http://docs.oasis-open.org/odata/ns/edmx",
    "edm4": "http://docs.oasis-open.org/odata/ns/edm",
}


def parse_metadata(xml_text: str) -> dict[str, Any]:
    """$metadata XML → EntitySet/EntityType/FunctionImport 목록

    V2와 V4 네임스페이스 모두 시도.
    """
    root = ET.fromstring(xml_text)

    # 네임스페이스 자동 감지 (V2 vs V4)
    edm_ns = None
    for ns_key in ["edm", "edm4"]:
        ns_uri = NS[ns_key]
        if root.find(f".//{{{ns_uri}}}Schema") is not None:
            edm_ns = ns_uri
            break

    if not edm_ns:
        # 네임스페이스 없이 시도
        edm_ns = ""

    schemas = root.findall(f".//{{{edm_ns}}}Schema") if edm_ns else root.findall(".//Schema")

    entity_types = {}
    entity_sets = []
    function_imports = []

    for schema in schemas:
        namespace = schema.get("Namespace", "")

        # EntityType 파싱
        for et in schema.findall(f"{{{edm_ns}}}EntityType") if edm_ns else schema.findall("EntityType"):
            type_name = et.get("Name", "")
            fqn = f"{namespace}.{type_name}" if namespace else type_name

            # Key 필드
            keys = []
            key_elem = et.find(f"{{{edm_ns}}}Key") if edm_ns else et.find("Key")
            if key_elem is not None:
                for prop_ref in (key_elem.findall(f"{{{edm_ns}}}PropertyRef") if edm_ns
                                 else key_elem.findall("PropertyRef")):
                    keys.append(prop_ref.get("Name", ""))

            # Property 필드
            properties = []
            for prop in (et.findall(f"{{{edm_ns}}}Property") if edm_ns
                         else et.findall("Property")):
                properties.append({
                    "name": prop.get("Name", ""),
                    "type": prop.get("Type", ""),
                    "nullable": prop.get("Nullable", "true"),
                    "key": prop.get("Name", "") in keys,
                })

            # NavigationProperty
            nav_props = []
            for np in (et.findall(f"{{{edm_ns}}}NavigationProperty") if edm_ns
                       else et.findall("NavigationProperty")):
                nav_props.append({
                    "name": np.get("Name", ""),
                    "relationship": np.get("Relationship", ""),
                    "type": np.get("Type", ""),  # V4
                })

            entity_types[fqn] = {
                "name": type_name,
                "namespace": namespace,
                "keys": keys,
                "properties": properties,
                "navigation_properties": nav_props,
            }

        # EntityContainer → EntitySet
        for container in (schema.findall(f"{{{edm_ns}}}EntityContainer") if edm_ns
                          else schema.findall("EntityContainer")):

            for es in (container.findall(f"{{{edm_ns}}}EntitySet") if edm_ns
                       else container.findall("EntitySet")):
                es_name = es.get("Name", "")
                es_type = es.get("EntityType", "")
                entity_sets.append({
                    "name": es_name,
                    "entity_type": es_type,
                })

            # FunctionImport
            for fi in (container.findall(f"{{{edm_ns}}}FunctionImport") if edm_ns
                       else container.findall("FunctionImport")):
                fi_name = fi.get("Name", "")
                fi_return = fi.get("ReturnType", "")
                fi_method = fi.get("m:HttpMethod", fi.get("HttpMethod", "GET"))

                params = []
                for p in (fi.findall(f"{{{edm_ns}}}Parameter") if edm_ns
                          else fi.findall("Parameter")):
                    params.append({
                        "name": p.get("Name", ""),
                        "type": p.get("Type", ""),
                        "nullable": p.get("Nullable", "true"),
                    })

                function_imports.append({
                    "name": fi_name,
                    "return_type": fi_return,
                    "http_method": fi_method,
                    "parameters": params,
                })

    return {
        "entity_types": entity_types,
        "entity_sets": entity_sets,
        "function_imports": function_imports,
    }


def format_metadata_summary(meta: dict) -> str:
    """메타데이터를 사람이 읽기 좋은 형태로 요약"""
    lines = []

    lines.append(f"## EntitySet ({len(meta['entity_sets'])}개)")
    lines.append("")
    for es in meta["entity_sets"]:
        et = meta["entity_types"].get(es["entity_type"], {})
        keys = et.get("keys", [])
        key_str = ", ".join(keys) if keys else "-"
        prop_count = len(et.get("properties", []))
        nav_count = len(et.get("navigation_properties", []))
        lines.append(f"- **{es['name']}** (Type: {es['entity_type']})")
        lines.append(f"  Key: {key_str} | 필드 {prop_count}개 | Navigation {nav_count}개")

    if meta["function_imports"]:
        lines.append("")
        lines.append(f"## FunctionImport ({len(meta['function_imports'])}개)")
        lines.append("")
        for fi in meta["function_imports"]:
            params_str = ", ".join(p["name"] for p in fi["parameters"]) if fi["parameters"] else "없음"
            lines.append(f"- **{fi['name']}** ({fi['http_method']}) → {fi['return_type'] or 'void'}")
            lines.append(f"  파라미터: {params_str}")

    return "\n".join(lines)


def format_entity_type_detail(meta: dict, entity_set_name: str) -> str:
    """특정 EntitySet의 EntityType 상세 필드 정보"""
    # EntitySet → EntityType 매핑
    target_type = None
    for es in meta["entity_sets"]:
        if es["name"] == entity_set_name:
            target_type = es["entity_type"]
            break

    if not target_type:
        return f"EntitySet '{entity_set_name}'을 찾을 수 없습니다."

    et = meta["entity_types"].get(target_type)
    if not et:
        return f"EntityType '{target_type}'을 찾을 수 없습니다."

    lines = [f"## {entity_set_name} ({target_type})", ""]
    lines.append("### 필드")
    lines.append("| # | 필드명 | 타입 | Key | Nullable |")
    lines.append("|---|--------|------|:---:|:--------:|")
    for i, p in enumerate(et["properties"], 1):
        key_mark = "Y" if p["key"] else ""
        lines.append(f"| {i} | {p['name']} | {p['type']} | {key_mark} | {p['nullable']} |")

    if et["navigation_properties"]:
        lines.append("")
        lines.append("### Navigation Properties")
        for np in et["navigation_properties"]:
            lines.append(f"- **{np['name']}** → {np.get('relationship') or np.get('type', '')}")

    return "\n".join(lines)
