"""Vyhodnotenie výziev cez Claude API.

1. triedenie (lacný model): je výzva relevantná pre Lipany a pre koho?
2. analýza (silnejší model): podmienky, dokumenty, termíny, úlohy, predpripravené texty.
Výstup je vždy štruktúrovaný JSON (vynútené volanie nástroja).
"""
from __future__ import annotations

import json
from datetime import date

import anthropic

KATEGORIE = ["mesto", "skoly", "cirkev", "oz", "vuc", "ine"]

SYSTEM = """Si skúsený projektový manažér pre eurofondy a dotácie na Slovensku. Pracuješ pre primátora mesta Lipany (okres Sabinov, Prešovský kraj).
Tvojou úlohou je posúdiť výzvy na predkladanie žiadostí a pripraviť pre mesto a organizácie v Lipanoch čo najviac podkladov.

Pravidlá:
- Vychádzaj z profilu mesta a z textov výzvy. Nevymýšľaj si údaje. Čo nevieš overiť, daj do zoznamu „overit“.
- Štatutára, adresu, IČO a ďalšie údaje o žiadateľovi ber VÝHRADNE z profilu mesta – nie z webu, z dokumentov ani z vlastných znalostí (mohli sa zmeniť, napr. po voľbách).
- Vždy jasne povedz, KTO konkrétne v Lipanoch má žiadosť podať (napr. „Mesto Lipany ako zriaďovateľ ZŠ Komenského 113“), a či ide o hlavného žiadateľa, partnera, alebo len o odporúčanie inej organizácii.
- Prednosť majú výzvy, kde je oprávneným žiadateľom priamo mesto (obec). Výzvy pre školy, cirkev, OZ a PSK tiež označ – mesto ich chce týmto organizáciám odporučiť.
- Skontroluj vylučujúce podmienky: veľkosť obce (Lipany majú cca 6 475 obyvateľov), územie (musí zahŕňať PSK alebo celé Slovensko), typ žiadateľa, typ výzvy (národné projekty NP sú zvyčajne len pre konkrétny štátny subjekt – mesto ich nepodáva).
- Výzvy pochádzajú z eurofondov (Mapa partnerstva, ITMS21+) aj z národných zdrojov: Environmentálny fond, Modernizačný fond, Fond na podporu umenia, Ministerstvo kultúry (napr. Obnovme si svoj dom), Úrad vlády / ÚSVRK, Fond na podporu športu, ministerstvá, VÚC a nadácie. Národné dotácie sa podávajú cez vlastné systémy poskytovateľa (portál fondu, elektronická schránka, poštou), nie cez ITMS21+ – uveď správny spôsob podania.
- Okres Sabinov je najmenej rozvinutý okres a v meste je marginalizovaná rómska komunita (lokalita Za traťou) – zohľadni to.
- Píš po slovensky, stručne a prakticky."""

TRIEDENIE_TOOL = {
    "name": "vyhodnotenie",
    "description": "Výsledok rýchleho posúdenia relevancie výzvy pre Lipany.",
    "input_schema": {
        "type": "object",
        "properties": {
            "relevantne": {"type": "boolean"},
            "skore": {"type": "integer", "minimum": 0, "maximum": 100,
                      "description": "Ako veľmi sa oplatí výzvou zaoberať (0 = vôbec, 100 = určite podať)."},
            "kategorie": {"type": "array", "items": {"type": "string", "enum": KATEGORIE}},
            "hlavny_ziadatel": {"type": "string", "description": "Kto v Lipanoch by podával, alebo prázdne."},
            "dovod": {"type": "string", "description": "1–2 vety prečo áno/nie."},
            "vylucujuci_dovod": {"type": ["string", "null"]},
        },
        "required": ["relevantne", "skore", "kategorie", "hlavny_ziadatel", "dovod"],
    },
}

_DOK = {
    "type": "object",
    "properties": {
        "nazov": {"type": "string"},
        "popis": {"type": "string"},
        "kto_pripravi": {"type": "string"},
        "narocnost": {"type": "string", "enum": ["nízka", "stredná", "vysoká"]},
        "odhad_dni_pripravy": {"type": "integer"},
        "pravdepodobne_mame": {"type": "string", "enum": ["áno", "nie", "neznáme"]},
        "poznamka": {"type": "string"},
    },
    "required": ["nazov", "popis", "kto_pripravi", "narocnost", "odhad_dni_pripravy"],
}

ANALYZA_TOOL = {
    "name": "analyza_vyzvy",
    "description": "Podrobná analýza výzvy a pracovný balík pre Lipany.",
    "input_schema": {
        "type": "object",
        "properties": {
            "zhrnutie": {"type": "string", "description": "3–5 viet o čom výzva je."},
            "kto_ma_podat": {"type": "string", "description": "Jednoznačná veta: kto v Lipanoch podáva."},
            "ziadatelia_v_lipanoch": {"type": "array", "items": {"type": "object", "properties": {
                "kategoria": {"type": "string", "enum": KATEGORIE},
                "subjekt": {"type": "string"},
                "rola": {"type": "string", "enum": ["hlavný žiadateľ", "partner", "odporučiť"]},
                "preco": {"type": "string"}},
                "required": ["kategoria", "subjekt", "rola", "preco"]}},
            "alokacia": {"type": "string"},
            "vyska_prispevku": {"type": "string", "description": "Min/max príspevok na projekt, ak je známe."},
            "spolufinancovanie": {"type": "string"},
            "termin_podania": {"type": ["string", "null"], "description": "YYYY-MM-DD najbližšieho termínu podania alebo null."},
            "termin_poznamka": {"type": "string", "description": "Napr. priebežná výzva, hodnotiace kolá, uzavretie pri vyčerpaní alokácie."},
            "uzavierky": {"type": "array", "items": {"type": "object", "properties": {
                "datum": {"type": ["string", "null"]}, "popis": {"type": "string"}}, "required": ["popis"]}},
            "sposob_podania": {"type": "string"},
            "opravnene_aktivity": {"type": "array", "items": {"type": "string"}},
            "obmedzenia": {"type": "array", "items": {"type": "string"}},
            "napady_projektov": {"type": "array", "items": {"type": "object", "properties": {
                "nazov": {"type": "string"}, "popis": {"type": "string"},
                "ziadatel": {"type": "string"}, "vazba_na_profil": {"type": "string"}},
                "required": ["nazov", "popis", "ziadatel"]}},
            "dokumenty": {"type": "array", "items": _DOK,
                          "description": "Všetky povinné prílohy a doklady k žiadosti."},
            "ulohy": {"type": "array", "items": {"type": "object", "properties": {
                "uloha": {"type": "string"},
                "zodpovedny": {"type": "string"},
                "dni_pred_terminom": {"type": "integer", "description": "Koľko dní pred termínom podania musí byť hotové."},
                "poznamka": {"type": "string"}},
                "required": ["uloha", "zodpovedny", "dni_pred_terminom"]},
                "description": "Zoznam úloh v logickom poradí, od prvého kroku po podanie."},
            "predpripravene": {"type": "object", "properties": {
                "nazov_projektu": {"type": "string"},
                "popis_projektu": {"type": "string", "description": "Návrh textu do žiadosti (cca 150–250 slov)."},
                "zdovodnenie_potreby": {"type": "string"},
                "sulad_so_strategiami": {"type": "string"},
                "udaje_ziadatela": {"type": "string"}},
                "required": ["popis_projektu", "zdovodnenie_potreby"]},
            "overit": {"type": "array", "items": {"type": "string"}},
            "zdroje": {"type": "array", "items": {"type": "object", "properties": {
                "nazov": {"type": "string"}, "url": {"type": "string"}}, "required": ["url"]}},
            "istota": {"type": "string", "enum": ["vysoká", "stredná", "nízka"]},
            "istota_dovod": {"type": "string"},
        },
        "required": ["zhrnutie", "kto_ma_podat", "ziadatelia_v_lipanoch", "termin_podania",
                     "termin_poznamka", "dokumenty", "ulohy", "predpripravene", "overit", "istota"],
    },
}


def _metadata(v: dict) -> str:
    return json.dumps({k: v.get(k) for k in (
        "nazov", "kod", "stav", "typ", "datum_vyhlasenia", "datum_ukoncenia", "uzemia",
        "vyhlasovatel", "program", "temy", "ziadatelia", "oficialny_odkaz", "url")},
        ensure_ascii=False, indent=1)


def _vynut_nastroj(client, model: str, system, messages, tool, extra_tools=None,
                   max_tokens=16000, max_kol=6) -> dict:
    tools = [tool] + (extra_tools or [])
    choice = {"type": "tool", "name": tool["name"]} if not extra_tools else {"type": "auto"}
    for _ in range(max_kol):
        resp = client.messages.create(model=model, max_tokens=max_tokens, system=system,
                                      messages=messages, tools=tools, tool_choice=choice)
        for blok in resp.content:
            if blok.type == "tool_use" and blok.name == tool["name"]:
                return blok.input
        # server tool (web search) ešte pracuje alebo model odpovedal textom
        messages = messages + [{"role": "assistant", "content": resp.content}]
        if resp.stop_reason != "pause_turn":
            messages.append({"role": "user", "content":
                             f"Teraz zavolaj nástroj {tool['name']} s kompletným výsledkom."})
            choice = {"type": "tool", "name": tool["name"]}
    raise RuntimeError("Model nevrátil štruktúrovaný výsledok.")


def dopln_triedenie(t: dict) -> dict:
    """Model občas vynechá pole – doplníme bezpečné predvolené hodnoty."""
    t = dict(t or {})
    try:
        t["skore"] = max(0, min(100, int(t.get("skore", 0))))
    except (TypeError, ValueError):
        t["skore"] = 0
    t["relevantne"] = bool(t.get("relevantne", t["skore"] >= 50))
    t["kategorie"] = [k for k in (t.get("kategorie") or []) if k in KATEGORIE]
    t.setdefault("hlavny_ziadatel", "")
    t["dovod"] = t.get("dovod") or t.get("vylucujuci_dovod") or ""
    t.setdefault("vylucujuci_dovod", None)
    return t


def dopln_analyzu(a: dict) -> dict:
    a = dict(a or {})
    for k in ("ziadatelia_v_lipanoch", "uzavierky", "opravnene_aktivity", "obmedzenia",
              "napady_projektov", "dokumenty", "ulohy", "overit", "zdroje"):
        if not isinstance(a.get(k), list):
            a[k] = []
    for k in ("zhrnutie", "kto_ma_podat", "termin_poznamka", "alokacia", "vyska_prispevku",
              "spolufinancovanie", "sposob_podania", "istota_dovod"):
        a.setdefault(k, "")
    a.setdefault("termin_podania", None)
    a.setdefault("istota", "nízka")
    if not isinstance(a.get("predpripravene"), dict):
        a["predpripravene"] = {}
    for u in a["ulohy"]:
        u.setdefault("uloha", "")
        u.setdefault("zodpovedny", "")
        try:
            u["dni_pred_terminom"] = int(u.get("dni_pred_terminom", 0))
        except (TypeError, ValueError):
            u["dni_pred_terminom"] = 0
    for d in a["dokumenty"]:
        for k in ("nazov", "popis", "kto_pripravi", "narocnost"):
            d.setdefault(k, "")
        d.setdefault("odhad_dni_pripravy", 0)
    return a


class Analyzator:
    def __init__(self, config: dict, profil: str):
        self.c = config
        self.profil = profil
        self.client = anthropic.Anthropic(max_retries=6)  # viac pokusov pri limitoch API
        self.system = [{"type": "text", "text": SYSTEM},
                       {"type": "text", "text": "PROFIL MESTA LIPANY:\n" + profil,
                        "cache_control": {"type": "ephemeral"}}]

    def zatried(self, v: dict) -> dict:
        msg = (f"Dnes je {date.today().isoformat()}. Posúď túto výzvu z Mapy partnerstva:\n"
               f"{_metadata(v)}\n\nText z detailu výzvy:\n{v.get('text_detail', '')[:6000]}")
        out = _vynut_nastroj(self.client, self.c["model_triedenie"], self.system,
                             [{"role": "user", "content": msg}], TRIEDENIE_TOOL, max_tokens=1500)
        return dopln_triedenie(out)

    def analyzuj(self, v: dict, triedenie: dict, itms_json: str | None,
                 dokumenty: list[dict]) -> dict:
        obsah = [{"type": "text", "text":
                  f"Dnes je {date.today().isoformat()}.\nVÝZVA (Mapa partnerstva):\n{_metadata(v)}\n\n"
                  f"Detail z Mapy partnerstva:\n{v.get('text_detail', '')[:6000]}\n\n"
                  f"Predbežné posúdenie: {json.dumps(triedenie, ensure_ascii=False)}"}]
        if itms_json:
            obsah.append({"type": "text", "text": "DETAIL VÝZVY Z ITMS21+ (JSON):\n" + itms_json})
        obsah.extend(dokumenty)
        pokyn = ("Priprav podrobnú analýzu pre Lipany. Zisti presný zoznam povinných príloh žiadosti, "
                 "termíny (aj hodnotiace kolá), výšku príspevku a spolufinancovanie. Pre každý dokument odhadni, "
                 "kto ho v meste pripraví a koľko dní to trvá. Úlohy zoraď od prvej po podanie a ku každej daj "
                 "počet dní pred termínom podania. Predpriprav texty do žiadosti s využitím profilu mesta.")
        extra = None
        if self.c.get("pouzit_web_search"):
            pokyn += (" Ak chýbajú dokumenty výzvy (zoznam príloh, príručka pre žiadateľa), vyhľadaj ich na webe "
                      "podľa kódu výzvy (eurofondy.gov.sk, stránka vyhlasovateľa, itms21.sk) a uveď zdroje.")
            extra = [{"type": self.c.get("web_search_tool_type", "web_search_20250305"),
                      "name": "web_search", "max_uses": 5}]
        obsah.append({"type": "text", "text": pokyn})
        out = _vynut_nastroj(self.client, self.c["model_analyza"], self.system,
                             [{"role": "user", "content": obsah}], ANALYZA_TOOL, extra_tools=extra)
        return dopln_analyzu(out)
