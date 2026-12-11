"""Čítanie výziev z Mapy partnerstva (mapapartnerstva.gov.sk).

Parser zámerne nespolieha na CSS triedy (WordPress šablóna sa môže zmeniť).
Výzvy hľadá podľa odkazov `?vyzvy=<slug>` a polia v detaile podľa textových
nadpisov ("Kód výzvy", "Dátum vyhlásenia", ...).
"""
from __future__ import annotations

import hashlib
import re
import time
from dataclasses import dataclass, field, asdict
from datetime import date
from urllib.parse import urlparse, parse_qs, urljoin

import requests
from bs4 import BeautifulSoup, Tag

UA = "LipanyVyzvyBot/1.0 (+mesto Lipany; kontakt v README)"
KRAJE = ["BSK", "TTSK", "ŽSK", "TSK", "BBSK", "NSK", "PSK", "KSK"]

# nadpis v detaile -> kľúč
POLIA = {
    "oprávnený žiadateľ": "ziadatelia",
    "oprávnení žiadatelia": "ziadatelia",
    "oprávnené územia": "uzemia",
    "oprávnené územie": "uzemia",
    "dátum vyhlásenia": "datum_vyhlasenia",
    "dátum ukončenia": "datum_ukoncenia",
    "dátum uzavretia": "datum_ukoncenia",
    "typ výzvy": "typ",
    "kód výzvy": "kod",
    "vyhlasovateľ výzvy": "vyhlasovatel",
    "program": "program",
    "tematická kategória": "temy",
    "stav výzvy": "stav",
    "url výzvy": "url_text",
    "aktualizované": "aktualizovane",
}


@dataclass
class Vyzva:
    slug: str
    nazov: str = ""
    url: str = ""
    stav: str = ""
    datum_vyhlasenia: str | None = None   # ISO
    datum_ukoncenia: str | None = None    # ISO alebo None (priebežná)
    uzemia: list[str] = field(default_factory=list)
    vyhlasovatel: str = ""
    program: str = ""
    temy: list[str] = field(default_factory=list)
    typ: str = ""
    kod: str = ""
    ziadatelia: str = ""
    oficialny_odkaz: str = ""
    zdroj: str = "Mapa partnerstva"
    text_zoznam: str = ""
    text_detail: str = ""

    def odtlacok(self) -> str:
        zdroj = (self.text_detail or self.text_zoznam).encode("utf-8")
        return hashlib.sha256(zdroj).hexdigest()[:16]

    def to_dict(self) -> dict:
        d = asdict(self)
        d.pop("text_detail", None)
        d.pop("text_zoznam", None)
        return d


def _session() -> requests.Session:
    s = requests.Session()
    s.headers.update({"User-Agent": UA, "Accept-Language": "sk,en;q=0.5"})
    return s


def stiahni(url: str, session: requests.Session | None = None, pokusy: int = 3) -> str:
    s = session or _session()
    posledna = None
    for i in range(pokusy):
        try:
            r = s.get(url, timeout=60)
            r.raise_for_status()
            r.encoding = r.encoding or "utf-8"
            return r.text
        except requests.RequestException as e:  # pragma: no cover - sieť
            posledna = e
            time.sleep(3 * (i + 1))
    raise RuntimeError(f"Nepodarilo sa stiahnuť {url}: {posledna}")


def parse_datum(text: str | None) -> str | None:
    if not text:
        return None
    m = re.search(r"(\d{1,2})\s*[./]\s*(\d{1,2})\s*[./]\s*(\d{4})", text)
    if not m:
        return None
    d, mth, y = map(int, m.groups())
    try:
        return date(y, mth, d).isoformat()
    except ValueError:
        return None


def _vsetky_datumy(text: str) -> list[str]:
    out = []
    for m in re.finditer(r"\d{1,2}\s*[./]\s*\d{1,2}\s*[./]\s*\d{4}", text):
        iso = parse_datum(m.group(0))
        if iso:
            out.append(iso)
    return out


def _kraje_v_texte(text: str) -> list[str]:
    najdene = []
    for k in KRAJE:
        if re.search(rf"(?<![A-ZŽ]){k}(?![A-Z])", text):
            najdene.append(k)
    if "Prešovský" in text and "PSK" not in najdene:
        najdene.append("PSK")
    return najdene


def _slug(href: str) -> str | None:
    q = parse_qs(urlparse(href).query)
    v = q.get("vyzvy")
    return v[0] if v else None


def _blok_vyzvy(a: Tag, slug: str) -> Tag:
    """Najväčší predok odkazu, ktorý obsahuje odkazy iba na túto jednu výzvu."""
    blok = a
    for rodic in a.parents:
        if rodic.name in ("body", "html", "[document]"):
            break
        slugy = {_slug(x.get("href", "")) for x in rodic.find_all("a", href=True)}
        slugy.discard(None)
        if len(slugy) > 1:
            break
        blok = rodic
    return blok


def parsuj_zoznam(html: str, zaklad: str) -> list[Vyzva]:
    soup = BeautifulSoup(html, "html.parser")
    vysledok: dict[str, Vyzva] = {}
    for a in soup.find_all("a", href=True):
        slug = _slug(a["href"])
        if not slug or slug in vysledok:
            continue
        blok = _blok_vyzvy(a, slug)
        text = " ".join(blok.get_text(" ").split())
        nazov = " ".join(a.get_text(" ").split())
        if len(nazov) < 6:  # napr. ikonka „detail“
            nadpis = blok.find(["h1", "h2", "h3", "h4", "strong"])
            nazov = " ".join(nadpis.get_text(" ").split()) if nadpis else nazov
        stav = ""
        for s in ("Vyhlásená", "Ukončená", "Zrušená", "Uzavretá", "Plánovaná"):
            if s.lower() in text.lower():
                stav = s
                break
        datumy = _vsetky_datumy(text)
        v = Vyzva(
            slug=slug,
            nazov=nazov,
            url=urljoin(zaklad, a["href"]),
            stav=stav,
            datum_vyhlasenia=datumy[0] if datumy else None,
            datum_ukoncenia=datumy[1] if len(datumy) > 1 else None,
            uzemia=_kraje_v_texte(text),
            text_zoznam=text[:3000],
        )
        vysledok[slug] = v
    return list(vysledok.values())


def _hlavny_obsah(soup: BeautifulSoup) -> Tag:
    """Najmenší element, ktorý obsahuje 'Kód výzvy' aj 'Dátum vyhlásenia'."""
    kandidat = None
    for t in soup.find_all(string=re.compile(r"Kód výzvy", re.I)):
        for rodic in t.parents:
            if not isinstance(rodic, Tag):
                continue
            txt = rodic.get_text(" ")
            if re.search(r"Dátum vyhlásenia", txt, re.I):
                if kandidat is None or len(txt) < len(kandidat.get_text(" ")):
                    kandidat = rodic
                break
    return kandidat or soup.find("main") or soup.find("article") or soup.body or soup


def parsuj_detail(html: str, v: Vyzva) -> Vyzva:
    soup = BeautifulSoup(html, "html.parser")
    for zbytocne in soup(["script", "style", "noscript"]):
        zbytocne.decompose()
    obsah = _hlavny_obsah(soup)
    riadky = [r.strip() for r in obsah.get_text("\n").split("\n") if r.strip()]

    hodnoty: dict[str, list[str]] = {}
    aktualne = None
    for r in riadky:
        kluc_txt = r.rstrip(":").strip().lower()
        hlavicka, _, zvysok = r.partition(":")
        if kluc_txt in POLIA:
            aktualne = POLIA[kluc_txt]
            hodnoty.setdefault(aktualne, [])
            continue
        if hlavicka.strip().lower() in POLIA and zvysok.strip():
            aktualne = POLIA[hlavicka.strip().lower()]
            hodnoty.setdefault(aktualne, []).append(zvysok.strip())
            continue
        if aktualne and len(hodnoty[aktualne]) < 25:
            hodnoty[aktualne].append(r)

    def spoj(k: str) -> str:
        return " ".join(hodnoty.get(k, [])).strip()

    # názov: zo zoznamu; nadpis z detailu len ak chýba (h1 na webe je často len „Mapa partnerstva“)
    if len(v.nazov) < 6 or "mapa partnerstva" in v.nazov.lower():
        for h in obsah.find_all(["h1", "h2", "h3"]) + soup.find_all(["h1", "h2"]):
            t = " ".join(h.get_text(" ").split())
            if len(t) > 6 and "mapa partnerstva" not in t.lower() and t.lower().rstrip(":") not in POLIA:
                v.nazov = t
                break
    if hodnoty.get("datum_vyhlasenia"):
        v.datum_vyhlasenia = parse_datum(spoj("datum_vyhlasenia")) or v.datum_vyhlasenia
    if "datum_ukoncenia" in hodnoty:
        v.datum_ukoncenia = parse_datum(spoj("datum_ukoncenia"))  # prázdne = priebežná
    if hodnoty.get("uzemia"):
        v.uzemia = _kraje_v_texte(spoj("uzemia")) or v.uzemia
    v.vyhlasovatel = spoj("vyhlasovatel") or v.vyhlasovatel
    v.program = spoj("program") or v.program
    if hodnoty.get("temy"):
        v.temy = [t for t in hodnoty["temy"] if len(t) > 2]
    v.typ = spoj("typ") or v.typ
    v.kod = spoj("kod") or v.kod
    v.ziadatelia = spoj("ziadatelia") or v.ziadatelia
    if hodnoty.get("stav"):
        v.stav = spoj("stav").split(" ")[0] or v.stav

    # oficiálny odkaz – externý odkaz v hlavnom obsahu, prednostne ITMS21+
    externe = []
    for a in obsah.find_all("a", href=True):
        host = urlparse(a["href"]).netloc
        if host and "mapapartnerstva" not in host and not any(
            s in host for s in ("facebook", "twitter", "linkedin", "instagram", "youtube")
        ):
            externe.append(a["href"])
    externe.sort(key=lambda h: (0 if "itms21" in h else 1))
    if externe:
        v.oficialny_odkaz = externe[0]

    v.text_detail = "\n".join(riadky)[:8000]
    return v


def nacitaj_vyzvy(zaklad: str, s_detailom=None, pauza: float = 1.0) -> list[Vyzva]:
    """Stiahne zoznam; detail stiahne len pre výzvy, pre ktoré s_detailom(v) vráti True."""
    s = _session()
    vyzvy = parsuj_zoznam(stiahni(zaklad, s), zaklad)
    for v in vyzvy:
        if s_detailom is None or s_detailom(v):
            try:
                parsuj_detail(stiahni(v.url, s), v)
            except Exception as e:  # pragma: no cover - sieť
                print(f"  ! detail {v.slug}: {e}")
            time.sleep(pauza)
    return vyzvy
