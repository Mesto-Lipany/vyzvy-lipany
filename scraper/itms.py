"""Detail výzvy z ITMS21+ (verejné Open Data API) a jej dokumenty.

Štruktúra JSON z API sa môže meniť, preto ju nečítame podľa pevnej schémy:
celý (skrátený) JSON ide do AI a odkazy na dokumenty hľadáme rekurzívne.
"""
from __future__ import annotations

import base64
import io
import json
import re
from urllib.parse import urlparse, parse_qs, urljoin

import requests

UA = {"User-Agent": "LipanyVyzvyBot/1.0", "Accept": "application/json"}
DOC_PRIPONY = (".pdf", ".docx", ".doc", ".rtf", ".txt")
PRIORITA_SLOV = ("výzv", "vyzv", "príručk", "priruck", "príloh", "priloh", "podmienk", "kritéri")


def itms_id(odkaz: str) -> str | None:
    if not odkaz or "itms21" not in odkaz:
        return None
    q = parse_qs(urlparse(odkaz).query)
    if "id" in q:
        return q["id"][0]
    m = re.search(r"/(\d{3,6})(?:/|$)", odkaz)
    return m.group(1) if m else None


def nacitaj_detail(odkaz: str, api_base: str, cesty: list[str]) -> tuple[dict | None, str | None]:
    """Vráti (json, použitá_url) alebo (None, None)."""
    vid = itms_id(odkaz)
    if not vid:
        return None, None
    for cesta in cesty:
        url = f"{api_base.rstrip('/')}/{cesta.format(id=vid)}"
        try:
            r = requests.get(url, headers=UA, timeout=45)
            if r.status_code == 200 and "json" in r.headers.get("content-type", ""):
                return r.json(), url
        except requests.RequestException:
            continue
    return None, None


def najdi_dokumenty(data, api_base: str) -> list[dict]:
    """Rekurzívne nájde odkazy na dokumenty v JSON-e z ITMS."""
    najdene: dict[str, dict] = {}
    koren = api_base.split("/public")[0] + "/public" if "/public" in api_base else api_base

    def pridaj(url: str, nazov: str):
        if url.startswith("/"):
            url = urljoin(koren + "/", url.lstrip("/"))
        if not url.startswith("http"):
            return
        l = url.lower()
        dokumentovy = l.split("?")[0].endswith(DOC_PRIPONY) or any(
            s in l for s in ("dokument", "priloh", "subor", "download", "file")
        )
        if dokumentovy and url not in najdene:
            najdene[url] = {"url": url, "nazov": nazov or url.rsplit("/", 1)[-1]}

    def prejdi(o, nazov=""):
        if isinstance(o, dict):
            meno = ""
            for k in ("nazov", "nazovDokumentu", "nazovSuboru", "name", "title", "popis"):
                if isinstance(o.get(k), str):
                    meno = o[k]
                    break
            for k, v in o.items():
                if isinstance(v, str) and (v.startswith("http") or v.startswith("/v1/")):
                    pridaj(v, meno or nazov or k)
                else:
                    prejdi(v, meno or nazov)
        elif isinstance(o, list):
            for x in o:
                prejdi(x, nazov)

    prejdi(data)
    docs = list(najdene.values())
    docs.sort(key=lambda d: (0 if any(s in d["nazov"].lower() for s in PRIORITA_SLOV) else 1))
    return docs


def stiahni_dokument(url: str, max_mb: int = 20) -> tuple[bytes | None, str]:
    try:
        r = requests.get(url, headers={"User-Agent": UA["User-Agent"]}, timeout=90)
        r.raise_for_status()
    except requests.RequestException as e:
        return None, f"chyba: {e}"
    if len(r.content) > max_mb * 1024 * 1024:
        return None, "príliš veľký"
    typ = r.headers.get("content-type", "")
    return r.content, typ


def dokument_na_blok(obsah: bytes, typ: str, nazov: str, max_znakov: int) -> dict | None:
    """Pripraví content block pre Claude API: PDF priamo, DOCX ako text."""
    hlavicka = obsah[:5]
    if hlavicka == b"%PDF-" or "pdf" in typ:
        try:
            from pypdf import PdfReader
            strany = len(PdfReader(io.BytesIO(obsah)).pages)
        except Exception:
            strany = 0
        if 0 < strany <= 100:
            return {
                "type": "document",
                "source": {"type": "base64", "media_type": "application/pdf",
                           "data": base64.standard_b64encode(obsah).decode()},
                "title": nazov[:200],
            }
        try:  # dlhé PDF -> text
            from pypdf import PdfReader
            text = "\n".join((p.extract_text() or "") for p in PdfReader(io.BytesIO(obsah)).pages)
            return {"type": "text", "text": f"=== DOKUMENT: {nazov} ===\n{text[:max_znakov]}"}
        except Exception:
            return None
    if hlavicka[:2] == b"PK":  # docx
        try:
            import docx  # python-docx
            d = docx.Document(io.BytesIO(obsah))
            casti = [p.text for p in d.paragraphs]
            for t in d.tables:
                for row in t.rows:
                    casti.append(" | ".join(c.text.strip() for c in row.cells))
            return {"type": "text", "text": f"=== DOKUMENT: {nazov} ===\n" + "\n".join(casti)[:max_znakov]}
        except Exception:
            return None
    try:
        return {"type": "text", "text": f"=== DOKUMENT: {nazov} ===\n{obsah.decode('utf-8')[:max_znakov]}"}
    except UnicodeDecodeError:
        return None


def skrat_json(data, max_znakov: int) -> str:
    s = json.dumps(data, ensure_ascii=False, indent=1)
    return s if len(s) <= max_znakov else s[:max_znakov] + "\n…(skrátené)"
