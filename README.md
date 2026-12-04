# JVF Export 1.5.0.2 – QGIS plugin

Plugin pro QGIS, který vyexportuje prvky vektorové vrstvy do formátu **JVF DTM 1.5.0.2** (Digitální technická mapa ČR) pro vložení do DMVS.

Zapisuje **změnové věty** se záznamy `ZaznamObjektuIns` (vkládání nových objektů). Obsahuje **134 typů objektů TI a DI** (fyzické objekty a ochranná pásma), vygenerovaných z oficiálních XSD ČÚZK. Záměry, plánované stavební práce a ZPS nejsou zahrnuty.

## Funkce

- Výběr typu objektu ze seznamu s filtrem (TI/DI, kategorie) a vyhledáváním.
- **Formulář atributů v jednom okně**, vygenerovaný z modelu JVF: povinné a nepovinné atributy, číselníky jako rozbalovací seznamy, kontrola formátu, `xsi:nil` u atributů, které ho dovolují. Vyplněné hodnoty si plugin pamatuje pro příští export.
- Atributy lze převzít **z polí vrstvy se stejným názvem** (pro každý prvek zvlášť).
- Export jen **vybraných prvků**, nebo celé vrstvy.
- Kontroly před exportem: geometrie vrstvy vs. typ objektu, souřadnicový systém (S-JTSK, EPSG:5514), chybějící výšky Z u 3D objektů.
- Souřadnice na 2 desetinná místa, `gml:id` ve tvaru `ID0000000001_01/02/03`, výšky bodů ze Z souřadnice.
- Vícedílné prvky se rozdělí na samostatné záznamy, plochy včetně otvorů.
- Lomové body, které po zaokrouhlení splynou, se zapíší jen jednou – DMVS by jinak hlásil *„nulová úsečka linie“*.

Výstup je ověřený proti XSD JVF 1.5.0.2 pro všech 134 typů objektů.

## Instalace

1. Stáhněte ZIP pluginu ze sekce **Releases**, případně si složku `JVF_Export_1502` zabalte do ZIP sami.
2. V QGIS: *Zásuvné moduly → Spravovat a instalovat zásuvné moduly → Instalovat ze ZIP*.
3. Plugin se objeví v nabídce a na nástrojové liště **JVF DTM → Export do JVF 1.5.0.2**.

Požadavky: QGIS 3.x (testováno pro QGIS 3.2 / Python 3.6 a novější).

## Použití

1. V panelu vrstev vyberte vrstvu (případně v ní vyberte prvky k exportu).
2. Spusťte **Export do JVF 1.5.0.2** a zvolte typ objektu.
3. Vyplňte atributy (povinné jsou označené) a uložte soubor `*.jvf.xml`.

Doprovodné informace (`DoprovodneInformaceDTI`) plugin nezapisuje – doplňují se samostatně.

## Struktura

| Soubor | Účel |
|---|---|
| `jvf_export_1502.py` | plugin, kontroly vrstvy, převod geometrie |
| `jvf_dialog_1502.py` | výběr typu objektu a formulář atributů |
| `jvf_writer_1502.py` | zápis JVF a kontrola hodnot (bez závislosti na QGIS) |
| `dtm_model_1502.py` | model 134 typů objektů a atributů (z XSD JVF 1.5.0.2) |

## Licence

GNU GPL v3 – viz [LICENSE](LICENSE).
