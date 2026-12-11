"""Testy parsera, plánovania úloh a práce s AI (bez siete, s falošným klientom)."""
from datetime import date
from types import SimpleNamespace

from scraper import mapa, itms, pipeline, analyza

ZOZNAM = """
<html><body>
<aside><h4>Oprávnené územia</h4><label><input type=checkbox> PSK</label>
<h4>Stav výzvy</h4><label><input type=checkbox> Zobraziť len vyhlásené výzvy</label></aside>
<div class="vyzvy">
 <div class="item"><h3><a href="?vyzvy=vystavba-jasli">Výstavba, rekonštrukcia a obnova zariadení starostlivosti o deti do 3 rokov</a></h3>
  <span>Vyhlásená</span><p>Dátum vyhlásenia: 23/11/2026 Dátum ukončenia:</p>
  <p>BSK, TTSK, ŽSK, TSK, BBSK, NSK, PSK, KSK</p></div>
 <div class="item"><h3><a href="?vyzvy=solar-transform">Podpora FVE v transformujúcich sa regiónoch</a></h3>
  <span>Vyhlásená</span><p>13/11/2026</p><p>TSK, BBSK, KSK</p></div>
 <div class="item"><h3><a href="?vyzvy=stara">Stará výzva</a></h3>
  <span>Ukončená</span><p>01/03/2026 – 30/06/2026</p><p>PSK</p></div>
</div></body></html>
"""

DETAIL = """
<html><body><aside><h4>Tematická kategória</h4><label>Školstvo</label><h4>Vyhlasovateľ výzvy</h4><label>MIRRI</label></aside>
<main><h1>Výstavba, rekonštrukcia a obnova zariadení starostlivosti o deti do 3 rokov</h1>
<div><strong>Oprávnený žiadateľ</strong><p>Územná samospráva (obce, VÚC)</p><p>Neziskové organizácie</p></div>
<div><strong>Oprávnené územia</strong><p>BSK, TTSK, ŽSK, TSK, BBSK, NSK, PSK, KSK</p></div>
<div><strong>Dátum vyhlásenia</strong><p>23/11/2026</p></div>
<div><strong>Dátum ukončenia</strong></div>
<div><strong>Typ výzvy</strong><p>DOV</p></div>
<div><strong>Kód výzvy</strong><p>PSK-MPSVR-075-2026-DV-EFRR</p></div>
<div><strong>Vyhlasovateľ výzvy</strong><p>Ministerstvo školstva, výskumu, vývoja a mládeže SR</p></div>
<div><strong>Program</strong><p>Program Slovensko</p></div>
<div><strong>Tematická kategória</strong><p>Školstvo a vzdelávanie</p></div>
<div><strong>URL výzvy:</strong> <a href="https://portal.itms21.sk/vyhlasena-vyzva/?id=3838">Link tu</a></div>
</main><footer><a href="https://facebook.com/x">FB</a></footer></body></html>
"""


def test_zoznam():
    v = mapa.parsuj_zoznam(ZOZNAM, "https://mapapartnerstva.gov.sk/")
    assert [x.slug for x in v] == ["vystavba-jasli", "solar-transform", "stara"]
    assert v[0].stav == "Vyhlásená" and "PSK" in v[0].uzemia
    assert v[0].datum_vyhlasenia == "2026-11-23" and v[0].datum_ukoncenia is None
    assert "PSK" not in v[1].uzemia
    assert v[2].stav == "Ukončená" and v[2].datum_ukoncenia == "2026-06-30"
    dnes = date(2026, 12, 8)
    aktivne = [x.slug for x in v if pipeline.je_aktivna(x.__dict__, dnes) and pipeline.je_pre_psk(x.__dict__)]
    assert aktivne == ["vystavba-jasli"]


def test_detail():
    v = mapa.parsuj_detail(DETAIL, mapa.Vyzva(slug="vystavba-jasli"))
    assert v.kod == "PSK-MPSVR-075-2026-DV-EFRR"
    assert v.typ == "DOV"
    assert v.vyhlasovatel.startswith("Ministerstvo školstva")
    assert v.program == "Program Slovensko"
    assert v.datum_ukoncenia is None
    assert "Územná samospráva" in v.ziadatelia
    assert v.oficialny_odkaz == "https://portal.itms21.sk/vyhlasena-vyzva/?id=3838"
    assert itms.itms_id(v.oficialny_odkaz) == "3838"
    assert "PSK" in v.uzemia and len(v.uzemia) == 8


def test_dokumenty_v_json():
    data = {"id": 3838, "dokumenty": [
        {"nazov": "Výzva", "href": "/v1/dokument/11"},
        {"nazov": "Logo", "href": "https://x.sk/logo.png"},
        {"nazov": "Príručka pre žiadateľa", "url": "https://minedu.sk/prirucka.pdf"}],
        "kontakt": {"web": "https://minedu.sk"}}
    d = itms.najdi_dokumenty(data, "https://api.itms21.sk/public/v1")
    urls = [x["url"] for x in d]
    assert "https://api.itms21.sk/public/v1/dokument/11" in urls
    assert "https://minedu.sk/prirucka.pdf" in urls
    assert not any("logo.png" in u for u in urls)


def test_planovanie_uloh():
    dnes = date(2026, 12, 8)
    a = {"termin_podania": "2027-02-26", "ulohy": [
        {"uloha": "Podať", "zodpovedny": "x", "dni_pred_terminom": 0},
        {"uloha": "Uznesenie MsZ", "zodpovedny": "x", "dni_pred_terminom": 30},
        {"uloha": "Veľmi skoro", "zodpovedny": "x", "dni_pred_terminom": 200}]}
    r = pipeline.naplanuj_ulohy(a, {}, dnes)
    assert [u["termin"] for u in r["ulohy"]] == ["2026-12-08", "2027-01-27", "2027-02-26"]
    assert r["ulohy"][0]["po_termine"] is True
    # priebežná výzva s hodnotiacimi kolami
    b = pipeline.naplanuj_ulohy({"termin_podania": None, "uzavierky": [
        {"datum": "2026-10-01", "popis": "1. kolo"}, {"datum": "2027-03-31", "popis": "2. kolo"}],
        "ulohy": [{"uloha": "Podať", "zodpovedny": "x", "dni_pred_terminom": 0}]}, {}, dnes)
    assert b["planovaci_termin"] == "2027-03-31"
    # bez termínu -> +60 dní
    c = pipeline.naplanuj_ulohy({"ulohy": []}, {}, dnes)
    assert c["planovaci_termin"] == "2027-02-06"


class FalosnyKlient:
    """Prvá odpoveď: web search pause_turn, druhá: text, tretia: nástroj."""
    def __init__(self):
        self.volania = []
        self.messages = self

    def create(self, **kw):
        self.volania.append(kw)
        n = len(self.volania)
        if n == 1:
            return SimpleNamespace(stop_reason="pause_turn", content=[SimpleNamespace(type="server_tool_use", name="web_search")])
        if n == 2:
            return SimpleNamespace(stop_reason="end_turn", content=[SimpleNamespace(type="text", text="hotovo")])
        return SimpleNamespace(stop_reason="tool_use", content=[
            SimpleNamespace(type="tool_use", name="analyza_vyzvy", input={"zhrnutie": "ok"})])


def test_vynutenie_nastroja():
    k = FalosnyKlient()
    out = analyza._vynut_nastroj(k, "m", "s", [{"role": "user", "content": "x"}],
                                 analyza.ANALYZA_TOOL, extra_tools=[{"type": "web_search_20250305", "name": "web_search"}])
    assert out == {"zhrnutie": "ok"}
    assert k.volania[0]["tool_choice"] == {"type": "auto"}
    assert k.volania[2]["tool_choice"] == {"type": "tool", "name": "analyza_vyzvy"}


def test_nazov_neprepise_generickym_h1():
    html = DETAIL.replace("<main><h1>Výstavba, rekonštrukcia a obnova zariadení starostlivosti o deti do 3 rokov</h1>",
                          "<header><h1>Mapa partnerstva</h1></header><main><h2>Výstavba jaslí</h2>")
    v = mapa.parsuj_detail(html, mapa.Vyzva(slug="x", nazov="Názov zo zoznamu výziev"))
    assert v.nazov == "Názov zo zoznamu výziev"
    v2 = mapa.parsuj_detail(html, mapa.Vyzva(slug="x"))
    assert v2.nazov == "Výstavba jaslí"


def test_doplnenie_chybajucich_poli():
    t = analyza.dopln_triedenie({"relevantne": False, "skore": "7", "kategorie": ["mesto", "xyz"]})
    assert t["dovod"] == "" and t["skore"] == 7 and t["kategorie"] == ["mesto"]
    a = analyza.dopln_analyzu({"ulohy": [{"uloha": "x"}], "dokumenty": [{"nazov": "d"}]})
    assert a["ulohy"][0]["dni_pred_terminom"] == 0 and a["overit"] == [] and a["predpripravene"] == {}


def test_oprava_mena_primatora():
    import json as _j
    c = _j.load(open("config/config.json"))
    a = {"kto_ma_podat": "Mesto Lipany v zastúpení primátorom Ing. Vladimírom Jánošíkom",
         "predpripravene": {"udaje_ziadatela": "štatutár Ing. Vladimír Jánošík, primátor; podpis Jánošíka"}}
    o = pipeline.oprav_texty(a, c["opravy_textu"])
    assert o["kto_ma_podat"].endswith("primátorom Jozefom Kanuščákom")
    assert o["predpripravene"]["udaje_ziadatela"] == "štatutár Jozef Kanuščák, primátor; podpis Kanuščáka"

