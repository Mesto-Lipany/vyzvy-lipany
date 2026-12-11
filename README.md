# Výzvy pre Lipany

Aplikácia každý deň prečíta výzvy z [Mapy partnerstva](https://mapapartnerstva.gov.sk/) a z ďalších zdrojov (pozri nižšie) a vyberie tie, ktoré sú vhodné pre Lipany (okres Sabinov). Pri každej uvedie, **kto v Lipanoch má žiadosť podať**, a pripraví **task list s termínmi** a **zoznam dokumentov na dodanie**. Doplní aj návrhy textov do žiadosti. Výsledok je webová stránka, ktorú môžete zdieľať odkazom.

## Zdroje výziev

- **Mapa partnerstva** (MIRRI SR) – eurofondy: Program Slovensko, Plán obnovy, Interreg, časť Envirofondu a Modernizačného fondu
- **Informačná poradenská linka MIRRI SR** – PDF prehľad vyhlásených výziev zo všetkých zdrojov (ministerstvá, fondy, VÚC, nadácie), vychádza zhruba 1 – 2× mesačne
- **Envirofond** – dotácie, aktuálne výzvy a špecifikácie, Modernizačný fond
- **Fond na podporu umenia** (vrátane obnovy kultúrnej infraštruktúry)
- **Ministerstvo kultúry SR** – dotácie (napr. Obnovme si svoj dom)
- **Úrad splnomocnenca vlády pre rómske komunity**
- **Fond na podporu športu** – športová infraštruktúra

Ďalší zdroj pridáte do `config/config.json` → `dalsie_zdroje` (stačí názov a adresa stránky so zoznamom výziev). AI zo stránky sama vyberie výzvy, nepotrebuje sa programovať parser. Ak sa výzva objaví vo viacerých zdrojoch, zobrazí sa len raz.

## Ako to funguje

1. **Stiahnutie:** prečíta zoznam výziev na Mape partnerstva a v ďalších zdrojoch a ponechá len aktívne výzvy s územím PSK alebo celým Slovenskom.
2. **Triedenie (AI, lacný model):** ku každej novej alebo zmenenej výzve určí relevanciu 0 – 100 a kategóriu žiadateľa (mesto, školy, cirkev, OZ, PSK) a stručne zdôvodní rozhodnutie. Vylúčené výzvy sú na stránke viditeľné na kontrolu.
3. **Analýza (AI, silnejší model):** pri relevantných výzvach stiahne detail z ITMS21+ a dokumenty výzvy. Ak chýbajú, vyhľadá ich na webe. Výstupom je:
   - kto podáva a v akej role,
   - termíny a uzávierky, alokácia a spolufinancovanie,
   - povinné prílohy: kto ich pripraví a ako dlho to trvá,
   - úlohy s dátumami, ktoré sa počítajú spätne od termínu podania,
   - návrhy textov do žiadosti a nápady na projekty,
   - zoznam vecí na overenie.
4. **Web:** v priečinku `site/` je statická stránka s filtrom podľa žiadateľa. Úlohy sa dajú odškrtávať a exportovať do kalendára (.ics) alebo skopírovať do e-mailu. K dispozícii je aj RSS odber.

Každá výzva sa analyzuje iba raz. Znova sa analyzuje len vtedy, keď sa zmení na Mape partnerstva.

## Nasadenie (cca 15 minút, zadarmo okrem AI)

1. Vytvorte nový **verejný** repozitár na GitHube a nahrajte doň obsah tohto priečinka (aj skrytý priečinok `.github`). Pri bezplatnom konte funguje GitHub Pages len pre verejné repozitáre.
2. Na **console.anthropic.com** si vytvorte API kľúč a nastavte mesačný limit (odporúčam 10 – 20 €).
3. V repozitári otvorte **Settings → Secrets and variables → Actions → New repository secret**. Ako názov zadajte `ANTHROPIC_API_KEY` a ako hodnotu váš kľúč.
4. V **Settings → Pages → Source** zvoľte **GitHub Actions**.
5. V **Actions → Denný beh → Run workflow** spustite prvý beh. Pri prvom behu odporúčam limit 5.
6. Stránka bude na adrese `https://<vaše-konto>.github.io/<repozitár>/`. Tento odkaz môžete posielať ďalej.

Potom beží automaticky každé ráno.

> Stránka je verejná – vidí ju každý, kto má odkaz. Zverejní sa aj profil mesta, preto doň nepíšte interné informácie. Ak má byť stránka neverejná, nasaďte priečinok `site/` napríklad na Cloudflare Pages s prístupom cez e-mail.

## Najdôležitejšie: profil mesta

Súbor `config/lipany_profil.md` hovorí AI, čo v Lipanoch je. Zostavila som ho z verejných zdrojov. Položky označené **[overiť]** a **[doplniť]** by mal skontrolovať mestský úrad. Najväčší rozdiel v kvalite odporúčaní urobí sekcia **„Pripravené projektové zámery“**: ktoré projekty mesto má, v akom sú stave a či k nim existuje projektová dokumentácia alebo stavebné povolenie.

## Nastavenia (`config/config.json`)

| kľúč | význam |
|---|---|
| `prah_relevancie` | od akého skóre sa výzva zobrazí (predvolene 55) |
| `max_novych_analyz_za_beh` | strop na počet drahších analýz za deň |
| `model_triedenie`, `model_analyza` | modely Claude |
| `pouzit_web_search` | či môže AI dohľadať dokumenty výzvy na webe |
| `itms_detail_cesty` | cesty k API ITMS21+; skúšajú sa postupne |

## Náklady

Triedenie stojí zlomky centa na výzvu. Podrobná analýza s dokumentmi stojí rádovo 0,10 – 0,50 € na výzvu. Pri bežnom tempe nových výziev to vychádza na niekoľko eur mesačne.

## Lokálne spustenie a testy

```bash
pip install -r requirements.txt
export ANTHROPIC_API_KEY=...
python -m scraper.pipeline --limit 3   # ostrý beh
python -m scraper.pipeline --bez-ai    # iba test sťahovania
python -m scraper.demo                 # ukážkové dáta pre web
python -m pytest tests
python -m http.server -d site          # web na http://localhost:8000
```

## Obmedzenia, o ktorých treba vedieť

- Analýza je **pomôcka, nie právne záväzné posúdenie**. Pred podaním vždy overte podmienky v oficiálnych dokumentoch výzvy.
- Parser Mapy partnerstva nečíta stránku podľa jej technickej štruktúry, ale podľa textových nadpisov polí. Ak sa web výrazne zmení, beh vypíše chybu v záložke Actions.
- Adresy ďalších zdrojov som nastavila podľa ich webov v decembri 2026. Ak niektorá stránka zmení adresu, v logu sa objaví „! zdroj …“ – stačí opraviť URL v `config.json`.
- Presná štruktúra API ITMS21+ sa nedala overiť vopred. Kód preto skúša viacero ciest. Ak žiadna nefunguje, AI dokumenty dohľadá na webe podľa kódu výzvy. Po prvom behu skontrolujte v logu riadok „analýza (ITMS: áno/nie …)“.
- Odškrtnuté úlohy sa ukladajú v prehliadači každého používateľa. Nezdieľajú sa medzi kolegami.
