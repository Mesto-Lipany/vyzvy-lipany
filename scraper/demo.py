"""Vytvorí ukážkové dáta pre web (pred prvým ostrým behom).

Výzvy sú skutočné názvy z Mapy partnerstva (december 2026), ale ANALÝZY SÚ LEN ILUSTRAČNÉ –
nevznikli z dokumentov výzvy. Web ich označí bannerom „ukážkové dáta“.
python -m scraper.demo
"""
import json
import shutil
from datetime import date

from .pipeline import naplanuj_ulohy, WEB_DATA, PROFIL, CONFIG, zapis_feed

MAPA = "https://mapapartnerstva.gov.sk/?vyzvy="


def vytvor(dnes: date | None = None) -> dict:
    dnes = dnes or date.today()
    cfg = json.loads(CONFIG.read_text("utf-8"))
    jasle_analyza = {
        "zhrnutie": "Výzva podporuje výstavbu, rekonštrukciu a obnovu zariadení starostlivosti o deti do 3 rokov (jasle, detské skupiny). Cieľom je zvýšiť dostupnosť starostlivosti o najmenšie deti a uľahčiť rodičom návrat do práce. Ide o dopytovo-orientovanú výzvu Programu Slovensko bez pevného dátumu ukončenia.",
        "kto_ma_podat": "Mesto Lipany ako hlavný žiadateľ (vlastník budovy alebo pozemku pre jasle).",
        "ziadatelia_v_lipanoch": [
            {"kategoria": "mesto", "subjekt": "Mesto Lipany", "rola": "hlavný žiadateľ", "preco": "Samospráva je oprávnený žiadateľ; v meste podľa profilu nie sú jasle [overiť]."},
            {"kategoria": "cirkev", "subjekt": "Rímskokatolícka farnosť sv. Martina", "rola": "odporučiť", "preco": "Cirkvi sú oprávnené ako neziskové organizácie, ak by chceli prevádzkovať detskú skupinu."},
            {"kategoria": "oz", "subjekt": "OZ pôsobiace v oblasti rodiny", "rola": "odporučiť", "preco": "Neziskové organizácie sú oprávnené."}],
        "alokacia": "[ukážka] doplní sa z dokumentov výzvy",
        "vyska_prispevku": "[ukážka] doplní sa z dokumentov výzvy",
        "spolufinancovanie": "[ukážka] obvykle 5 % pre samosprávy – overiť vo výzve",
        "termin_podania": None,
        "termin_poznamka": "Priebežná výzva – uzatvára sa pri vyčerpaní alokácie; žiadosti sa hodnotia v kolách.",
        "uzavierky": [],
        "sposob_podania": "Elektronicky cez ITMS21+ s kvalifikovaným elektronickým podpisom štatutára.",
        "opravnene_aktivity": ["Výstavba nového zariadenia starostlivosti o deti do 3 rokov", "Rekonštrukcia a prestavba existujúcej budovy na jasle", "Vybavenie zariadenia"],
        "obmedzenia": ["Zariadenie musí byť po skončení projektu prevádzkované na stanovený účel [overiť dĺžku udržateľnosti]"],
        "napady_projektov": [
            {"nazov": "Jasle v rámci novej MŠ s kuchyňou", "popis": "Doplniť do pripravovanej novej materskej školy samostatnú časť pre deti do 3 rokov.", "ziadatel": "Mesto Lipany", "vazba_na_profil": "Mesto pripravuje novú MŠ s kuchyňou (stav povolenia overiť)."},
            {"nazov": "Detská skupina v komunitnom centre Za traťou", "popis": "Priestory pre starostlivosť o najmenšie deti v lokalite s MRK.", "ziadatel": "Mesto Lipany", "vazba_na_profil": "MRK Za traťou, komunitné centrum."}],
        "dokumenty": [
            {"nazov": "Žiadosť o NFP (formulár v ITMS21+)", "popis": "Vypĺňa sa online.", "kto_pripravi": "projektový manažér mesta", "narocnost": "stredná", "odhad_dni_pripravy": 10, "pravdepodobne_mame": "nie"},
            {"nazov": "Uznesenie mestského zastupiteľstva", "popis": "Schválenie predloženia žiadosti a spolufinancovania.", "kto_pripravi": "MsÚ – prednosta, MsZ", "narocnost": "nízka", "odhad_dni_pripravy": 30, "pravdepodobne_mame": "nie", "poznamka": "Naplánovať na najbližšie zasadnutie MsZ."},
            {"nazov": "Projektová dokumentácia a rozpočet stavby", "popis": "Na úrovni požadovanej výzvou.", "kto_pripravi": "externý projektant", "narocnost": "vysoká", "odhad_dni_pripravy": 60, "pravdepodobne_mame": "neznáme"},
            {"nazov": "Stavebné povolenie / doklad stavebného úradu", "popis": "Podľa rozsahu stavebných prác.", "kto_pripravi": "spoločný stavebný úrad", "narocnost": "vysoká", "odhad_dni_pripravy": 45, "pravdepodobne_mame": "neznáme"},
            {"nazov": "List vlastníctva k pozemku a budove", "popis": "Preukázanie vlastníckeho práva.", "kto_pripravi": "MsÚ – správa majetku", "narocnost": "nízka", "odhad_dni_pripravy": 2, "pravdepodobne_mame": "áno"},
            {"nazov": "Dokumentácia z verejného obstarávania", "popis": "Na stavebné práce.", "kto_pripravi": "zodpovedná osoba pre VO", "narocnost": "vysoká", "odhad_dni_pripravy": 45, "pravdepodobne_mame": "nie"}],
        "ulohy": [
            {"uloha": "Stiahnuť výzvu a prílohy z ITMS21+, overiť oprávnenosť a výšku príspevku", "zodpovedny": "projektový manažér", "dni_pred_terminom": 55},
            {"uloha": "Rozhodnúť o lokalite (nová MŠ / iná budova) a o prevádzkovateľovi jaslí", "zodpovedny": "primátor, prednosta", "dni_pred_terminom": 50},
            {"uloha": "Objednať projektovú dokumentáciu a rozpočet", "zodpovedny": "MsÚ – výstavba", "dni_pred_terminom": 45},
            {"uloha": "Pripraviť materiál na MsZ (uznesenie o spolufinancovaní)", "zodpovedny": "prednosta", "dni_pred_terminom": 30},
            {"uloha": "Vyplniť žiadosť v ITMS21+ a nahrať prílohy", "zodpovedny": "projektový manažér", "dni_pred_terminom": 7},
            {"uloha": "Podpísať a podať žiadosť (KEP štatutára)", "zodpovedny": "primátor", "dni_pred_terminom": 0}],
        "predpripravene": {
            "nazov_projektu": "Zariadenie starostlivosti o deti do 3 rokov v meste Lipany",
            "popis_projektu": "[ukážka] Mesto Lipany (6 475 obyvateľov, okres Sabinov – najmenej rozvinutý okres) plánuje vytvoriť zariadenie starostlivosti o deti do 3 rokov…",
            "zdovodnenie_potreby": "[ukážka] V meste nie je zariadenie pre deti do 3 rokov [overiť]. Okres Sabinov patrí medzi najmenej rozvinuté okresy…",
            "sulad_so_strategiami": "[ukážka] Plán rozvoja NRO Sabinov; PHRSR mesta [overiť platnosť].",
            "udaje_ziadatela": "Mesto Lipany, Krivianska 1, 082 71 Lipany, IČO 00327379, štatutár Ing. Vladimír Jánošík, primátor"},
        "overit": ["Či v Lipanoch existuje zariadenie pre deti do 3 rokov a aký je dopyt", "Výšku spolufinancovania a maximálny príspevok", "Dĺžku udržateľnosti projektu", "Platnosť PHRSR mesta"],
        "zdroje": [{"nazov": "Výzva v ITMS21+", "url": "https://portal.itms21.sk/vyhlasena-vyzva/?id=3838"}],
        "istota": "nízka", "istota_dovod": "UKÁŽKA – nevznikla z dokumentov výzvy.",
    }
    vyzvy = [
        {"slug": "vystavba-rekonstrukcia-a-obnova-zariadeni-starostlivosti-o-deti-do-3-rokov",
         "nazov": "Výstavba, rekonštrukcia a obnova zariadení starostlivosti o deti do 3 rokov",
         "stav": "Vyhlásená", "datum_vyhlasenia": "2026-11-23", "datum_ukoncenia": None,
         "uzemia": ["BSK", "TTSK", "ŽSK", "TSK", "BBSK", "NSK", "PSK", "KSK"],
         "vyhlasovatel": "Ministerstvo školstva, výskumu, vývoja a mládeže SR", "program": "Program Slovensko",
         "temy": ["Školstvo a vzdelávanie"], "typ": "DOV", "kod": "PSK-MPSVR-075-2026-DV-EFRR",
         "oficialny_odkaz": "https://portal.itms21.sk/vyhlasena-vyzva/?id=3838",
         "triedenie": {"relevantne": True, "skore": 82, "kategorie": ["mesto", "cirkev", "oz"],
                       "hlavny_ziadatel": "Mesto Lipany", "dovod": "Samospráva je oprávnený žiadateľ a výzva je otvorená pre PSK; súvisí s plánovanou novou MŠ."},
         "prvykrat_videne": "2026-11-24T05:17+00:00", "analyzovane": "2026-11-24T05:20+00:00",
         "analyza": jasle_analyza},
        {"slug": "podpora-manazmentu-zosuvnych-rizik-suvisiacich-s-nadmernou-zrazkovou-cinnostou",
         "nazov": "Podpora manažmentu zosuvných rizík súvisiacich s nadmernou zrážkovou činnosťou",
         "stav": "Vyhlásená", "datum_vyhlasenia": "2026-11-19", "datum_ukoncenia": None,
         "uzemia": ["BSK", "TTSK", "ŽSK", "TSK", "BBSK", "NSK", "PSK", "KSK"],
         "vyhlasovatel": "Ministerstvo životného prostredia SR", "program": "Program Slovensko",
         "temy": ["Životné prostredie a energetika"], "typ": "DOV", "kod": "",
         "oficialny_odkaz": "",
         "triedenie": {"relevantne": True, "skore": 61, "kategorie": ["mesto"], "hlavny_ziadatel": "Mesto Lipany",
                       "dovod": "Relevantné, ak má mesto evidované zosuvné územia alebo svahy ohrozené prívalovými dažďami – treba overiť."},
         "prvykrat_videne": "2026-11-20T05:17+00:00", "analyzovane": None},
        {"slug": "podpora-inkluzivneho-vzdelavania-a-adaptacie-deti-a-ziakov-cudzincov",
         "nazov": "Podpora inkluzívneho vzdelávania a adaptácie detí a žiakov cudzincov",
         "stav": "Vyhlásená", "datum_vyhlasenia": "2026-11-16", "datum_ukoncenia": "2027-01-15",
         "uzemia": ["BSK", "TTSK", "ŽSK", "TSK", "BBSK", "NSK", "PSK", "KSK"],
         "vyhlasovatel": "Ministerstvo školstva, výskumu, vývoja a mládeže SR", "program": "Program Slovensko",
         "temy": ["Školstvo a vzdelávanie"], "typ": "DOV", "kod": "", "oficialny_odkaz": "",
         "triedenie": {"relevantne": True, "skore": 56, "kategorie": ["skoly"], "hlavny_ziadatel": "ZŠ Hviezdoslavova 1 / ZŠ Komenského 113 (odporučiť)",
                       "dovod": "Oprávnené sú školy; zmysel má len ak majú žiakov cudzincov – odporučiť riaditeľom na posúdenie."},
         "prvykrat_videne": "2026-11-17T05:17+00:00", "analyzovane": None},
        {"slug": "ext-mof-7-2026", "zdroj": "Modernizačný fond",
         "url": "https://envirofond.sk/modernizacny-fond-vyzva-mof-7-2026/",
         "oficialny_odkaz": "https://envirofond.sk/modernizacny-fond-vyzva-mof-7-2026/",
         "nazov": "Výzva MoF – 7/2026 „Športové haly s ľadovou plochou“",
         "stav": "otvorená", "datum_vyhlasenia": None, "datum_ukoncenia": None, "uzemia": [],
         "vyhlasovatel": "Environmentálny fond", "program": "Modernizačný fond", "temy": [], "typ": "", "kod": "MoF 7/2026",
         "triedenie": {"relevantne": True, "skore": 78, "kategorie": ["mesto"], "hlavny_ziadatel": "Mesto Lipany (hokejová hala)",
                       "dovod": "Mesto vlastní hokejovú halu – energetická modernizácia ľadovej plochy môže byť oprávnená. Podmienky overiť."},
         "prvykrat_videne": "2026-12-09T05:17+00:00", "analyzovane": None},
        {"slug": "ext-mof-6-2026", "zdroj": "Modernizačný fond",
         "url": "https://envirofond.sk/modernizacny-fond-vyzva-mof-6-2026/",
         "oficialny_odkaz": "https://envirofond.sk/modernizacny-fond-vyzva-mof-6-2026/",
         "nazov": "Výzva MoF – 6/2026 „Zvyšovanie energetickej hospodárnosti existujúcich verejných budov“",
         "stav": "otvorená", "datum_vyhlasenia": None, "datum_ukoncenia": None, "uzemia": [],
         "vyhlasovatel": "Environmentálny fond", "program": "Modernizačný fond", "temy": [], "typ": "", "kod": "MoF 6/2026",
         "triedenie": {"relevantne": True, "skore": 74, "kategorie": ["mesto", "skoly"], "hlavny_ziadatel": "Mesto Lipany (MsÚ, budovy škôl a škôlok)",
                       "dovod": "Obnova verejných budov a úspora energií sú priority mesta. Stav výzvy a termín overiť."},
         "prvykrat_videne": "2026-12-09T05:17+00:00", "analyzovane": None},
    ]
    for v in vyzvy:
        v.setdefault("url", MAPA + v["slug"])
        v.setdefault("zdroj", "Mapa partnerstva")
        if v.get("analyza"):
            v["analyza"] = naplanuj_ulohy(v["analyza"], v, dnes)
    vyradene = [
        {"slug": "vystavba-a-modernizacia-miestnych-komunikacii-v-obciach-do-1-000-obyvatelov-vratane",
         "nazov": "Výstavba a modernizácia miestnych komunikácií v obciach do 1 000 obyvateľov (vrátane)",
         "triedenie": {"relevantne": False, "skore": 3, "dovod": "", "vylucujuci_dovod": "Len pre obce do 1 000 obyvateľov – Lipany majú cca 6 475."}},
        {"slug": "nppai-narodna-platforma-pre-priemyselne-ai-technologie",
         "nazov": "NPPAI – Národná platforma pre priemyselné AI technológie",
         "triedenie": {"relevantne": False, "skore": 2, "dovod": "", "vylucujuci_dovod": "Výzva pre výskumné inštitúcie a národnú platformu, nie pre samosprávu."}},
        {"slug": "podpora-implementacie-alternativnych-foriem-starostlivosti-o-maloletych-bez-sprievodu-a-mladych-dospelych",
         "nazov": "Podpora implementácie alternatívnych foriem starostlivosti o maloletých bez sprievodu a mladých dospelých",
         "triedenie": {"relevantne": False, "skore": 8, "dovod": "", "vylucujuci_dovod": "Migračná politika – v meste nepôsobí relevantné zariadenie."}},
    ]
    for r in vyradene:
        r["url"] = MAPA + r["slug"]
    return {"aktualizovane": f"{dnes.isoformat()}T05:17+00:00", "demo": True, "mesto": "Lipany",
            "kategorie": cfg["kategorie_ziadatelov"], "vyzvy": vyzvy, "vyradene": vyradene,
            "statistika": {"zdroje": ["Mapa partnerstva"] + [z["nazov"] for z in cfg.get("dalsie_zdroje", [])], "na_mape": 0, "aktivne_psk": None, "relevantne": len(vyzvy), "nove_analyzy": 0}}


if __name__ == "__main__":
    data = vytvor()
    WEB_DATA.mkdir(parents=True, exist_ok=True)
    (WEB_DATA / "vyzvy.json").write_text(json.dumps(data, ensure_ascii=False, indent=1), "utf-8")
    shutil.copy(PROFIL, WEB_DATA / "profil.md")
    zapis_feed(data["vyzvy"], WEB_DATA / "feed.xml", "./")
    print("Ukážkové dáta zapísané do site/data/")
