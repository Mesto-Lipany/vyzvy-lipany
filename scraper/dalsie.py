"""Ďalšie zdroje výziev mimo Mapy partnerstva.

Každý zdroj v config.json (`dalsie_zdroje`) je buď:
  - "stranka": webová stránka so zoznamom výziev (Envirofond, FPU, MK SR, ÚSVRK, Fond na podporu športu…)
  - "ipl": archív Informačnej poradenskej linky MIRRI SR – PDF prehľady vyhlásených výziev
           zo všetkých zdrojov (ministerstvá, fondy, VÚC, nadácie). Číta sa najnovší(e) PDF.

Weby sa líšia a menia, preto ich nečítame pevným parserom: AI (lacný model) zo stránky
vytiahne zoznam výziev. Stránka sa znova vyhodnocuje len vtedy, keď sa zmení jej obsah.
"""
from __future__ import annotations

import base64
import hashlib
import re
from datetime import date
from urllib.parse import urljoin, urlparse

import requests
from bs4 import BeautifulSoup

from .mapa import Vyzva, UA, _kraje_v_texte

ZOZNAM_TOOL = {
    "name": "zoznam_vyziev",
    "description": "Výzvy a dotačné programy nájdené v zdroji.",
    "input_schema": {
        "type": "object",
        "properties": {
            "vyzvy": {"type": "array", "items": {"type": "object", "properties": {
                "nazov": {"type": "string"},
                "vyhlasovatel": {"type": "string"},
                "url": {"type": ["string", "null"], "description": "Odkaz na detail výzvy, ak je v zdroji."},
                "datum_ukoncenia": {"type": ["string", "null"], "description": "YYYY-MM-DD alebo null."},
                "stav": {"type": "string", "enum": ["otvorená", "pripravovaná", "ukončená", "neznámy"]},
                "ziadatelia": {"type": "string", "description": "Oprávnení žiadatelia, ak sú uvedení."},
                "poznamka": {"type": "string", "description": "Stručne zameranie, alokácia, územie."}},
                "required": ["nazov", "stav"]}},
        },
        "required": ["vyzvy"],
    },
}


def _get(url: str, timeout=60) -> requests.Response:
    r = requests.get(url, headers={"User-Agent": UA, "Accept-Language": "sk"}, timeout=timeout)
    r.raise_for_status()
    return r


def text_stranky(html: str, zaklad: str, max_znakov: int = 40000) -> str:
    """Text stránky, odkazy prepíše na 'text [url]' aby ich AI vedela priradiť."""
    soup = BeautifulSoup(html, "html.parser")
    for z in soup(["script", "style", "noscript", "svg", "header", "footer", "nav"]):
        z.decompose()
    for a in soup.find_all("a", href=True):
        href = urljoin(zaklad, a["href"])
        if href.startswith("http") and a.get_text(strip=True):
            a.replace_with(f"{a.get_text(' ', strip=True)} [{href}]")
    hlavny = soup.find("main") or soup.find("article") or soup.body or soup
    riadky = [r.strip() for r in hlavny.get_text("\n").split("\n") if r.strip()]
    return "\n".join(riadky)[:max_znakov]


def odkazy_na_dokumenty(html: str, zaklad: str) -> list[dict]:
    soup = BeautifulSoup(html, "html.parser")
    out, videne = [], set()
    for a in soup.find_all("a", href=True):
        href = urljoin(zaklad, a["href"])
        if href.lower().split("?")[0].endswith((".pdf", ".docx", ".doc", ".odt")) and href not in videne:
            videne.add(href)
            out.append({"url": href, "nazov": a.get_text(" ", strip=True) or href.rsplit("/", 1)[-1]})
    prior = ("výzv", "vyzv", "príručk", "priruck", "príloh", "priloh", "podmienk", "zásad", "metodik")
    out.sort(key=lambda d: (0 if any(p in d["nazov"].lower() or p in d["url"].lower() for p in prior) else 1))
    return out


def najnovsie_ipl(archiv_url: str, pocet: int = 2) -> list[str]:
    """PDF odkazy z archívu IPL v poradí, v akom sú na stránke (najnovšie hore)."""
    html = _get(archiv_url).text
    odkazy = []
    for a in BeautifulSoup(html, "html.parser").find_all("a", href=True):
        href = urljoin(archiv_url, a["href"])
        if href.lower().endswith(".pdf") and "ipl" in href.lower() and href not in odkazy:
            odkazy.append(href)
    return odkazy[:pocet]


def slug_pre(zdroj: str, nazov: str, url: str | None) -> str:
    kluc = (url or "") + "|" + re.sub(r"\W+", " ", nazov.lower()).strip()
    return "ext-" + hashlib.sha1(f"{zdroj}|{kluc}".encode()).hexdigest()[:12]


def normalizuj_nazov(n: str) -> str:
    return re.sub(r"[^a-z0-9áäčďéíĺľňóôŕšťúýž]+", " ", n.lower()).strip()[:70]


def extrahuj(analyzator, zdroj: dict, obsah: list[dict]) -> list[dict]:
    """AI vytiahne zoznam výziev zo stránky/PDF."""
    from .analyza import _vynut_nastroj
    pokyn = {"type": "text", "text":
             f"Dnes je {date.today().isoformat()}. Zdroj: {zdroj['nazov']} ({zdroj['url']}).\n"
             "Vypíš všetky výzvy / dotačné programy, ktoré sú v zdroji uvedené ako otvorené alebo pripravované. "
             "Ukončené vynechaj. Ak je v zdroji odkaz na detail výzvy, uveď ho presne. Nevymýšľaj výzvy, "
             "ktoré v zdroji nie sú. Pri prehľade IPL uveď aj vyhlasovateľa (ministerstvo, fond, nadácia, VÚC)."}
    return _vynut_nastroj(analyzator.client, analyzator.c["model_triedenie"],
                          "Si presný extraktor údajov o dotačných výzvach na Slovensku.",
                          [{"role": "user", "content": obsah + [pokyn]}], ZOZNAM_TOOL,
                          max_tokens=8000).get("vyzvy", [])


def nacitaj_zdroje(cfg: dict, stav: dict, analyzator, dnes: date) -> list[Vyzva]:
    """Vráti výzvy zo všetkých ďalších zdrojov (s cache podľa odtlačku obsahu)."""
    cache = stav.setdefault("zdroje", {})
    vysledok: list[Vyzva] = []
    for zdroj in cfg.get("dalsie_zdroje", []):
        if zdroj.get("vypnute"):
            continue
        try:
            if zdroj.get("typ") == "ipl":
                pdfs = najnovsie_ipl(zdroj["url"], zdroj.get("pocet_pdf", 2))
                surove = [_get(u).content for u in pdfs]
                odtlacok = hashlib.sha256(b"".join(surove)).hexdigest()[:16]
                obsah = [{"type": "document", "title": u.rsplit("/", 1)[-1],
                          "source": {"type": "base64", "media_type": "application/pdf",
                                     "data": base64.standard_b64encode(b).decode()}}
                         for u, b in zip(pdfs, surove)]
            else:
                html = _get(zdroj["url"]).text
                txt = text_stranky(html, zdroj["url"])
                odtlacok = hashlib.sha256(txt.encode()).hexdigest()[:16]
                obsah = [{"type": "text", "text": f"OBSAH STRÁNKY {zdroj['url']}:\n{txt}"}]
        except Exception as e:
            print(f"  ! zdroj {zdroj['nazov']}: {e}")
            polozky = cache.get(zdroj["url"], {}).get("vyzvy", [])  # použiť posledné známe
        else:
            if cache.get(zdroj["url"], {}).get("odtlacok") == odtlacok:
                polozky = cache[zdroj["url"]]["vyzvy"]
            else:
                try:
                    polozky = extrahuj(analyzator, zdroj, obsah)
                    cache[zdroj["url"]] = {"odtlacok": odtlacok, "vyzvy": polozky}
                    print(f"  {zdroj['nazov']}: {len(polozky)} výziev")
                except Exception as e:
                    print(f"  ! extrakcia {zdroj['nazov']}: {e}")
                    polozky = cache.get(zdroj["url"], {}).get("vyzvy", [])
        for p in polozky:
            if p.get("stav") == "ukončená":
                continue
            koniec = p.get("datum_ukoncenia")
            if koniec:
                try:
                    if date.fromisoformat(koniec) < dnes:
                        continue
                except ValueError:
                    koniec = None
            url = p.get("url") or zdroj["url"]
            popis = "\n".join(f"{k}: {p.get(k)}" for k in
                              ("nazov", "vyhlasovatel", "stav", "datum_ukoncenia", "ziadatelia", "poznamka") if p.get(k))
            v = Vyzva(slug=slug_pre(zdroj["nazov"], p["nazov"], p.get("url")), nazov=p["nazov"], url=url,
                      stav=p.get("stav", ""), datum_ukoncenia=koniec,
                      uzemia=_kraje_v_texte(p.get("poznamka", "")),
                      vyhlasovatel=p.get("vyhlasovatel") or zdroj.get("vyhlasovatel", ""),
                      ziadatelia=p.get("ziadatelia", ""), oficialny_odkaz=url if p.get("url") else "",
                      zdroj=zdroj["nazov"], text_zoznam=f"[{zdroj['nazov']}]\n{popis}")
            if v.uzemia and "PSK" not in v.uzemia and len(v.uzemia) < 8:
                continue
            vysledok.append(v)
    return vysledok


def odstran_duplicity(mapa_vyzvy: list[Vyzva], dalsie: list[Vyzva]) -> list[Vyzva]:
    """Vyhodí z ďalších zdrojov výzvy, ktoré už sú na Mape partnerstva (podľa odkazu alebo názvu)."""
    odkazy = {v.oficialny_odkaz for v in mapa_vyzvy if v.oficialny_odkaz}
    nazvy = {normalizuj_nazov(v.nazov) for v in mapa_vyzvy}
    out, videne = [], set()
    for v in dalsie:
        n = normalizuj_nazov(v.nazov)
        if v.oficialny_odkaz in odkazy or n in nazvy or n in videne:
            continue
        videne.add(n)
        out.append(v)
    return out


def dopln_detail(v: Vyzva) -> Vyzva:
    """Pri externej výzve stiahne stránku detailu (ak je to HTML) ako podklad pre AI."""
    v.text_detail = v.text_zoznam
    if not v.oficialny_odkaz or v.oficialny_odkaz.lower().endswith(".pdf"):
        return v
    try:
        r = _get(v.oficialny_odkaz, timeout=45)
        if "html" in r.headers.get("content-type", ""):
            v.text_detail = v.text_zoznam + "\n\nSTRÁNKA VÝZVY:\n" + text_stranky(r.text, v.oficialny_odkaz, 12000)
    except Exception as e:
        print(f"    ! detail {v.oficialny_odkaz}: {e}")
    return v


def dokumenty_vyzvy(v: Vyzva) -> list[dict]:
    """Odkazy na dokumenty výzvy z externej stránky (alebo samotné PDF)."""
    u = v.oficialny_odkaz
    if not u:
        return []
    if u.lower().split("?")[0].endswith(".pdf"):
        return [{"url": u, "nazov": v.nazov}]
    try:
        r = _get(u, timeout=45)
        if "html" in r.headers.get("content-type", ""):
            host = urlparse(u).netloc
            return [d for d in odkazy_na_dokumenty(r.text, u) if urlparse(d["url"]).netloc.endswith(host.split(".", 1)[-1])]
    except Exception:
        pass
    return []
