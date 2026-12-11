"""Testy ďalších zdrojov (bez siete – sťahovanie aj AI sú falošné)."""
from datetime import date
from types import SimpleNamespace

from scraper import dalsie, mapa

STRANKA = """<html><body><nav><a href="/">Domov</a></nav><main>
<h1>Dotácie 2027</h1>
<p><a href="/program-obnovy-2027/">Program obnovy budov (2027)</a> – uzávierka 31. 3. 2027</p>
<p><a href="/files/vyzva.pdf">Výzva (PDF)</a> <a href="/files/logo.png">logo</a></p>
</main></body></html>"""


def test_text_a_dokumenty():
    t = dalsie.text_stranky(STRANKA, "https://envirofond.sk/dotacie/")
    assert "Program obnovy budov (2027) [https://envirofond.sk/program-obnovy-2027/]" in t
    assert "Domov" not in t  # navigácia vyhodená
    d = dalsie.odkazy_na_dokumenty(STRANKA, "https://envirofond.sk/dotacie/")
    assert [x["url"] for x in d] == ["https://envirofond.sk/files/vyzva.pdf"]


def test_nacitanie_zdrojov_a_cache(monkeypatch):
    volania = []

    def falosny_get(url, timeout=60):
        return SimpleNamespace(text=STRANKA, content=b"%PDF-", headers={"content-type": "text/html"})

    def falosna_extrakcia(analyzator, zdroj, obsah):
        volania.append(zdroj["url"])
        return [
            {"nazov": "Program obnovy budov (2027)", "stav": "otvorená", "datum_ukoncenia": "2027-03-31",
             "url": "https://envirofond.sk/program-obnovy-2027/", "poznamka": "celé Slovensko"},
            {"nazov": "Stará výzva", "stav": "otvorená", "datum_ukoncenia": "2026-01-31"},
            {"nazov": "Len pre BSK", "stav": "otvorená", "poznamka": "územie BSK"},
            {"nazov": "Ukončená", "stav": "ukončená"},
        ]

    monkeypatch.setattr(dalsie, "_get", falosny_get)
    monkeypatch.setattr(dalsie, "extrahuj", falosna_extrakcia)
    cfg = {"dalsie_zdroje": [{"nazov": "Envirofond – dotácie", "typ": "stranka", "url": "https://envirofond.sk/dotacie/"}]}
    stav = {}
    dnes = date(2026, 12, 9)
    v = dalsie.nacitaj_zdroje(cfg, stav, None, dnes)
    assert [x.nazov for x in v] == ["Program obnovy budov (2027)"]
    assert v[0].zdroj == "Envirofond – dotácie" and v[0].slug.startswith("ext-")
    assert v[0].datum_ukoncenia == "2027-03-31"
    # druhý beh s rovnakým obsahom stránky -> AI sa nevolá znova
    v2 = dalsie.nacitaj_zdroje(cfg, stav, None, dnes)
    assert len(volania) == 1 and v2[0].slug == v[0].slug


def test_duplicity_s_mapou():
    m = [mapa.Vyzva(slug="a", nazov="Výstavba, rekonštrukcia a obnova zariadení starostlivosti o deti do 3 rokov",
                    oficialny_odkaz="https://portal.itms21.sk/vyhlasena-vyzva/?id=3838")]
    e = [mapa.Vyzva(slug="ext-1", nazov="Výstavba, rekonštrukcia a obnova zariadení starostlivosti o deti do 3 rokov", zdroj="IPL"),
         mapa.Vyzva(slug="ext-2", nazov="Iná", oficialny_odkaz="https://portal.itms21.sk/vyhlasena-vyzva/?id=3838", zdroj="IPL"),
         mapa.Vyzva(slug="ext-3", nazov="Obnovme si svoj dom 2027", zdroj="MK SR"),
         mapa.Vyzva(slug="ext-4", nazov="Obnovme si svoj dom 2027", zdroj="IPL")]
    assert [x.slug for x in dalsie.odstran_duplicity(m, e)] == ["ext-3"]


def test_cely_beh_offline(monkeypatch, tmp_path):
    """Celý denný beh s falošnou sieťou a falošnou AI – overí, že sa výstup pre web vytvorí."""
    from scraper import pipeline, analyza, itms
    from tests.test_pipeline import ZOZNAM, DETAIL

    monkeypatch.setattr(mapa, "stiahni", lambda url, s=None, pokusy=3: DETAIL if "vyzvy=" in url else ZOZNAM)
    monkeypatch.setattr(dalsie, "_get", lambda url, timeout=60: SimpleNamespace(
        text=STRANKA, content=b"", headers={"content-type": "text/html"}))
    monkeypatch.setattr(dalsie, "extrahuj", lambda a, z, o: [
        {"nazov": "Obnovme si svoj dom 2027", "stav": "otvorená", "datum_ukoncenia": "2099-02-26",
         "url": "https://www.culture.gov.sk/obnovme", "vyhlasovatel": "MK SR"}])
    monkeypatch.setattr(itms, "nacitaj_detail", lambda *a: (None, None))
    monkeypatch.setattr(itms, "stiahni_dokument", lambda url, max_mb=20: (None, "offline"))

    class FalosnyAnalyzator:
        def __init__(self, c, p): self.c = c
        def zatried(self, v):
            return {"relevantne": True, "skore": 80, "kategorie": ["mesto"], "hlavny_ziadatel": "Mesto Lipany", "dovod": "ok"}
        def analyzuj(self, v, t, j, b):
            return {"zhrnutie": "z", "kto_ma_podat": "Mesto", "ziadatelia_v_lipanoch": [], "termin_podania": None,
                    "termin_poznamka": "", "dokumenty": [], "predpripravene": {}, "overit": [], "istota": "nízka",
                    "ulohy": [{"uloha": "Podať", "zodpovedny": "primátor", "dni_pred_terminom": 0}]}

    monkeypatch.setattr(analyza, "Analyzator", FalosnyAnalyzator)
    monkeypatch.setattr(pipeline, "STAV", tmp_path / "stav.json")
    monkeypatch.setattr(pipeline, "WEB_DATA", tmp_path / "web")
    pipeline.spusti()
    import json
    out = json.loads((tmp_path / "web" / "vyzvy.json").read_text("utf-8"))
    assert len(out["vyzvy"]) == 2  # 1 z Mapy + 1 externá (duplicity z 8 zdrojov zlúčené)
    assert "Mapa partnerstva" in {v["zdroj"] for v in out["vyzvy"]}
    assert "Obnovme si svoj dom 2027" in {v["nazov"] for v in out["vyzvy"]}
    assert all(v.get("analyza") for v in out["vyzvy"])


def test_chyba_jednej_vyzvy_nezhodi_beh(monkeypatch, tmp_path, capsys):
    from scraper import pipeline, analyza, itms
    from tests.test_pipeline import ZOZNAM, DETAIL
    monkeypatch.setattr(mapa, "stiahni", lambda url, s=None, pokusy=3: DETAIL if "vyzvy=" in url else ZOZNAM)
    monkeypatch.setattr(dalsie, "nacitaj_zdroje", lambda *a: [])
    monkeypatch.setattr(itms, "nacitaj_detail", lambda *a: (None, None))

    class Padajuci:
        def __init__(self, c, p): pass
        def zatried(self, v): raise RuntimeError("API 429 rate limit")

    monkeypatch.setattr(analyza, "Analyzator", Padajuci)
    monkeypatch.setattr(pipeline, "STAV", tmp_path / "stav.json")
    monkeypatch.setattr(pipeline, "WEB_DATA", tmp_path / "web")
    pipeline.spusti()  # nesmie spadnúť
    assert (tmp_path / "web" / "vyzvy.json").exists() and (tmp_path / "stav.json").exists()
    assert "chyba pri výzve" in capsys.readouterr().out


def test_poradie_analyz_podla_terminu(monkeypatch, tmp_path):
    """Najprv sa analyzuje výzva s najbližším termínom; zvyšok v ďalších behoch, aj keď sa nezmenil."""
    from scraper import pipeline, analyza, itms
    from tests.test_pipeline import ZOZNAM, DETAIL
    monkeypatch.setattr(mapa, "stiahni", lambda url, s=None, pokusy=3: DETAIL if "vyzvy=" in url else ZOZNAM)
    monkeypatch.setattr(dalsie, "_get", lambda url, timeout=60: SimpleNamespace(text=STRANKA, content=b"", headers={"content-type": "text/html"}))
    monkeypatch.setattr(dalsie, "extrahuj", lambda a, z, o: [
        {"nazov": "Neskorá", "stav": "otvorená", "datum_ukoncenia": "2099-02-26", "url": "https://x.sk/a"},
        {"nazov": "Súrna", "stav": "otvorená", "datum_ukoncenia": "2099-01-05", "url": "https://x.sk/b"}])
    monkeypatch.setattr(dalsie, "dokumenty_vyzvy", lambda v: [])
    monkeypatch.setattr(itms, "nacitaj_detail", lambda *a: (None, None))
    poradie = []

    class A:
        def __init__(self, c, p): pass
        def zatried(self, v): return {"relevantne": True, "skore": 70, "kategorie": ["mesto"], "hlavny_ziadatel": "M", "dovod": "d"}
        def analyzuj(self, v, t, j, b):
            poradie.append(v["nazov"])
            return analyza.dopln_analyzu({"kto_ma_podat": "M"})

    monkeypatch.setattr(analyza, "Analyzator", A)
    monkeypatch.setattr(pipeline, "STAV", tmp_path / "stav.json")
    monkeypatch.setattr(pipeline, "WEB_DATA", tmp_path / "web")
    for _ in range(4):
        pipeline.spusti(limit=1)
    assert poradie[:2] == ["Súrna", "Neskorá"]
    assert len(poradie) == 3  # tretia (priebežná z Mapy) v treťom behu, štvrtý beh už nič
