"""Denný beh: Mapa partnerstva -> filtrovanie -> AI analýza -> dáta pre web.

Použitie:
  python -m scraper.pipeline              # plný beh (potrebuje ANTHROPIC_API_KEY)
  python -m scraper.pipeline --bez-ai     # len stiahne a prefiltruje výzvy (test sťahovania)
  python -m scraper.pipeline --limit 3    # max. 3 nové analýzy v tomto behu
"""
from __future__ import annotations

import argparse
import json
import os
import shutil
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from xml.sax.saxutils import escape

from . import mapa, itms, dalsie

KOREN = Path(__file__).resolve().parent.parent
CONFIG = KOREN / "config" / "config.json"
PROFIL = KOREN / "config" / "lipany_profil.md"
STAV = KOREN / "data" / "stav.json"
WEB_DATA = KOREN / "site" / "data"


# ---------- pomocné ----------

def nacitaj_json(p: Path, predvolene):
    return json.loads(p.read_text("utf-8")) if p.exists() else predvolene


def uloz_json(p: Path, data):
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(data, ensure_ascii=False, indent=1), "utf-8")


def je_aktivna(v: dict, dnes: date) -> bool:
    if v.get("stav") and v["stav"].lower().startswith(("ukonč", "zruš", "uzavr")):
        return False
    if v.get("datum_ukoncenia"):
        return date.fromisoformat(v["datum_ukoncenia"]) >= dnes
    return True


def je_pre_psk(v: dict) -> bool:
    # ak sa územie nepodarilo zistiť, radšej nevyhodiť
    return not v.get("uzemia") or "PSK" in v["uzemia"]


def naplanuj_ulohy(analyza: dict, v: dict, dnes: date) -> dict:
    """Doplní ku každej úlohe konkrétny dátum podľa termínu podania."""
    termin = analyza.get("termin_podania") or v.get("datum_ukoncenia")
    zdroj = "termín podania"
    if not termin:
        buduce = sorted(u["datum"] for u in analyza.get("uzavierky", []) or []
                        if u.get("datum") and u["datum"] >= dnes.isoformat())
        if buduce:
            termin, zdroj = buduce[0], "najbližšia uzávierka hodnotiaceho kola"
    if not termin:
        termin = (dnes + timedelta(days=60)).isoformat()
        zdroj = "odporúčaný interný termín (výzva nemá pevný termín – podať čo najskôr)"
    t = date.fromisoformat(termin)
    for u in analyza.get("ulohy", []):
        d = t - timedelta(days=max(0, int(u.get("dni_pred_terminom", 0))))
        u["termin"] = max(d, dnes).isoformat()
        u["po_termine"] = d < dnes
    analyza["ulohy"] = sorted(analyza.get("ulohy", []), key=lambda u: u["termin"])
    analyza["planovaci_termin"] = termin
    analyza["planovaci_termin_zdroj"] = zdroj
    return analyza


def zapis_feed(vyzvy: list[dict], cesta: Path, web_url: str):
    polozky = []
    for v in vyzvy[:50]:
        a = v.get("analyza") or {}
        popis = f"{a.get('kto_ma_podat', v['triedenie'].get('hlavny_ziadatel', ''))}. " \
                f"Termín: {a.get('planovaci_termin') or v.get('datum_ukoncenia') or 'priebežná'}. " \
                f"{v['triedenie'].get('dovod', '')}"
        polozky.append(
            f"<item><title>{escape(v['nazov'])}</title>"
            f"<link>{escape(web_url + '#' + v['slug'])}</link>"
            f"<guid isPermaLink=\"false\">{escape(v['slug'])}</guid>"
            f"<pubDate>{escape(v['prvykrat_videne'])}</pubDate>"
            f"<description>{escape(popis)}</description></item>")
    cesta.write_text(
        '<?xml version="1.0" encoding="UTF-8"?><rss version="2.0"><channel>'
        "<title>Výzvy pre Lipany</title>"
        f"<link>{escape(web_url)}</link><description>Nové relevantné výzvy z Mapy partnerstva</description>"
        + "".join(polozky) + "</channel></rss>", "utf-8")


def analyzuj_vyzvu(cfg: dict, analyzator, d: dict, z: dict) -> dict:
    """Stiahne detail z ITMS21+ alebo dokumenty zo stránky výzvy a spustí podrobnú analýzu."""
    polia = set(mapa.Vyzva.__dataclass_fields__)
    v = mapa.Vyzva(**{k: val for k, val in d.items() if k in polia})
    itms_json, bloky = None, []
    data, itms_url = itms.nacitaj_detail(v.oficialny_odkaz, cfg["itms_api_base"], cfg["itms_detail_cesty"])
    if data:
        itms_json = itms.skrat_json(data, 60000)
        dokumenty = itms.najdi_dokumenty(data, cfg["itms_api_base"])
    else:  # mimo ITMS – dokumenty zo stránky výzvy
        dokumenty = dalsie.dokumenty_vyzvy(v)
    for doc in dokumenty[: cfg["max_dokumentov_na_vyzvu"]]:
        obsah, typ = itms.stiahni_dokument(doc["url"])
        if obsah:
            b = itms.dokument_na_blok(obsah, typ, doc["nazov"], cfg["max_znakov_textu"] // 3)
            if b:
                bloky.append(b)
    print(f"    ITMS: {'áno' if data else 'nie'}, dokumentov: {len(bloky)}")
    vd = {**d, "text_detail": z.get("text_detail", "")}
    a = analyzator.analyzuj(vd, z["triedenie"], itms_json, bloky)
    a["itms_api"] = itms_url
    return a


def oprav_texty(data, opravy: list[dict]):
    """Opraví zastarané údaje (napr. meno bývalého primátora) v hotových analýzach."""
    import re
    if not opravy:
        return data
    txt = json.dumps(data, ensure_ascii=False)
    for o in opravy:
        txt = re.sub(o["hladat"], o["nahradit"], txt)
    return json.loads(txt)


# ---------- hlavný beh ----------

def spusti(bez_ai: bool = False, limit: int | None = None):
    cfg = nacitaj_json(CONFIG, {})
    profil = PROFIL.read_text("utf-8")
    import hashlib
    profil_hash = hashlib.sha256(profil.encode()).hexdigest()[:12]
    stav = nacitaj_json(STAV, {"vyzvy": {}})
    dnes = date.today()
    teraz = datetime.now(timezone.utc).isoformat(timespec="minutes")
    max_analyz = limit if limit is not None else cfg.get("max_novych_analyz_za_beh", 15)

    print("Sťahujem zoznam výziev…")
    zoznam = mapa.parsuj_zoznam(mapa.stiahni(cfg["mapa_url"]), cfg["mapa_url"])
    print(f"  {len(zoznam)} výziev na Mape partnerstva")

    kandidati = [v for v in zoznam if je_aktivna(v.__dict__, dnes) and je_pre_psk(v.__dict__)]
    print(f"  {len(kandidati)} aktívnych s územím PSK")

    analyzator = None
    if not bez_ai:
        from .analyza import Analyzator
        analyzator = Analyzator(cfg, profil)
        print("Sťahujem ďalšie zdroje (Envirofond, FPU, MK SR, ÚSVRK, IPL MIRRI…)…")
        ext = dalsie.odstran_duplicity(zoznam, dalsie.nacitaj_zdroje(cfg, stav, analyzator, dnes))
        ext = [v for v in ext if je_aktivna(v.__dict__, dnes)]
        print(f"  {len(ext)} ďalších výziev mimo Mapy partnerstva")
        kandidati += ext

    s = mapa._session()
    pocet_analyz = 0
    chyby = 0
    for i, v in enumerate(kandidati):
      if i and i % 5 == 0:
          uloz_json(STAV, stav)  # priebežne ukladať, aby sa pri páde nestratila zaplatená práca
      try:
        zaznam = stav["vyzvy"].get(v.slug, {})
        if zaznam.get("odtlacok_zoznam") == v.odtlacok() and zaznam.get("triedenie"):
            continue  # nič sa nezmenilo
        odtlacok_zoznam = v.odtlacok()
        try:
            if v.zdroj == "Mapa partnerstva":
                mapa.parsuj_detail(mapa.stiahni(v.url, s), v)
            else:
                dalsie.dopln_detail(v)
        except Exception as e:
            print(f"  ! {v.slug}: {e}")
            continue
        if not (je_aktivna(v.__dict__, dnes) and je_pre_psk(v.__dict__)):
            stav["vyzvy"][v.slug] = {**zaznam, "data": v.to_dict(), "odtlacok_zoznam": odtlacok_zoznam,
                                     "triedenie": {"relevantne": False, "skore": 0, "kategorie": [],
                                                   "hlavny_ziadatel": "", "dovod": "Nie je aktívna alebo nie je pre PSK."}}
            continue
        zmena_detailu = zaznam.get("odtlacok_detail") != v.odtlacok()
        zaznam.update({"data": v.to_dict(), "odtlacok_zoznam": odtlacok_zoznam,
                       "odtlacok_detail": v.odtlacok(),
                       "prvykrat_videne": zaznam.get("prvykrat_videne", teraz),
                       "naposledy_zmenene": teraz, "text_detail": v.text_detail[:8000]})
        print(f"- {v.nazov[:90]}")
        if analyzator:
            vd = {**v.to_dict(), "text_detail": v.text_detail}
            if zmena_detailu or not zaznam.get("triedenie"):
                zaznam["triedenie"] = analyzator.zatried(vd)
                print(f"    skóre {zaznam['triedenie'].get('skore')}: {str(zaznam['triedenie'].get('dovod', ''))[:100]}")
            t = zaznam["triedenie"]
            if zmena_detailu:
                zaznam["treba_analyzu"] = True  # nová alebo zmenená výzva
        stav["vyzvy"][v.slug] = zaznam
      except Exception as e:
        chyby += 1
        import traceback
        print(f"    ! chyba pri výzve {v.slug}: {type(e).__name__}: {e}")
        traceback.print_exc()
        if "credit balance" in str(e).lower() or "spend limit" in str(e).lower():
            print("    ! Minul sa kredit alebo mesačný limit API – beh pokračuje bez AI.")
            break
    uloz_json(STAV, stav)
    if chyby:
        print(f"Počet výziev s chybou: {chyby} (skúsia sa znova pri ďalšom behu)")

    # podrobné analýzy – najprv najbližší termín, potom najvyššie skóre
    if analyzator:
        prah = cfg.get("prah_relevancie", 55)
        fronta = []
        for v in kandidati:
            z = stav["vyzvy"].get(v.slug) or {}
            t = z.get("triedenie") or {}
            if not (z.get("data") and t.get("relevantne") and t.get("skore", 0) >= prah):
                continue
            stary_profil = (cfg.get("znova_analyzovat_pri_zmene_profilu", True) and z.get("analyza")
                            and z["analyza"].get("profil_hash") != profil_hash)
            if z.get("analyza") and not z.get("treba_analyzu") and not stary_profil:
                continue
            if not je_aktivna(z["data"], dnes):
                continue
            fronta.append(z)
        # najprv výzvy úplne bez analýzy, potom tie so starým profilom; v rámci skupiny podľa termínu
        fronta.sort(key=lambda z: (1 if z.get("analyza") else 0,
                                   z["data"].get("datum_ukoncenia") or "9999-12-31", -z["triedenie"].get("skore", 0)))
        print(f"Na podrobnú analýzu čaká {len(fronta)} výziev, v tomto behu max. {max_analyz}.")
        for z in fronta[:max_analyz]:
            d = z["data"]
            try:
                print(f"- analýza: {d.get('nazov', '')[:80]} (termín {d.get('datum_ukoncenia') or 'priebežná'})")
                z["analyza"] = analyzuj_vyzvu(cfg, analyzator, d, z)
                z["analyza"]["profil_hash"] = profil_hash
                z["analyzovane"] = teraz
                z["treba_analyzu"] = False
                pocet_analyz += 1
            except Exception as e:
                print(f"    ! analýza zlyhala: {type(e).__name__}: {e}")
                if "credit balance" in str(e).lower() or "spend limit" in str(e).lower():
                    print("    ! Minul sa kredit alebo mesačný limit API.")
                    break
            uloz_json(STAV, stav)

    # výstup pre web
    aktivne_slugy = {v.slug for v in kandidati}
    vystup, vyradene = [], []
    for slug, z in stav["vyzvy"].items():
        if slug not in aktivne_slugy or not z.get("data"):
            continue
        d = z["data"]
        if not je_aktivna(d, dnes):
            continue
        t = z.get("triedenie") or {}
        polozka = {**d, "triedenie": t, "prvykrat_videne": z.get("prvykrat_videne", teraz),
                   "analyzovane": z.get("analyzovane")}
        if t.get("relevantne") and t.get("skore", 0) >= cfg.get("prah_relevancie", 55):
            if z.get("analyza"):
                polozka["analyza"] = naplanuj_ulohy(oprav_texty(z["analyza"], cfg.get("opravy_textu")), d, dnes)
            vystup.append(polozka)
        elif t:
            vyradene.append({k: polozka.get(k) for k in ("slug", "nazov", "url", "datum_ukoncenia",
                                                         "vyhlasovatel", "zdroj", "triedenie")})
    vystup.sort(key=lambda x: (-x["triedenie"].get("skore", 0)))
    WEB_DATA.mkdir(parents=True, exist_ok=True)
    uloz_json(WEB_DATA / "vyzvy.json", {
        "aktualizovane": teraz, "demo": False, "mesto": cfg.get("mesto", "Lipany"),
        "kategorie": cfg["kategorie_ziadatelov"], "vyzvy": vystup, "vyradene": vyradene,
        "statistika": {"na_mape": len(zoznam), "zdroje": ["Mapa partnerstva"] + [z["nazov"] for z in cfg.get("dalsie_zdroje", []) if not z.get("vypnute")], "aktivne_psk": len(kandidati),
                       "relevantne": len(vystup), "nove_analyzy": pocet_analyz}})
    shutil.copy(PROFIL, WEB_DATA / "profil.md")
    zapis_feed(sorted(vystup, key=lambda x: x["prvykrat_videne"], reverse=True),
               WEB_DATA / "feed.xml", os.environ.get("WEB_URL", "./"))
    uloz_json(STAV, stav)
    print(f"Hotovo: {len(vystup)} relevantných, {len(vyradene)} vyradených, {pocet_analyz} nových analýz.")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--bez-ai", action="store_true")
    ap.add_argument("--limit", type=int)
    a = ap.parse_args()
    spusti(bez_ai=a.bez_ai, limit=a.limit)
