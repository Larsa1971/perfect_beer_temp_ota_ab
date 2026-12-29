<!--
SPDX-FileCopyrightText: Copyright (C) 2026 Lars Lindqvist
SPDX-License-Identifier: AGPL-3.0-or-later
-->

# Arkitektur och avbrottspunkter

MicroPython kör rotens `boot.py` och `main.py`. Supervisorn kontrollerar servicebygel, läser status, markerar provförsök och verifierar vald slot före import. `sys.path` pekas till vald slot. Appen körs med fulla MicroPython-rättigheter; detta är ingen sandbox.

```text
/boot.py, /main.py, /ota/        betrodd, USB-underhållen supervisor
/config.py, /config_hw.py, /secret.py          lokala inställningar
/trust.py                       publik signeringsnyckel
/ota-state/state0.json           alternerande status + SHA-256
/ota-state/state1.json
/slots/A/manifest.json + .sig + appfiler
/slots/B/                        tom vid installation, nästa app vid OTA
/settings.json                   sparade val efter ändring
/data/, /log/                    dygnsstatistik och händelser
/ota-download/                   tillfälliga OTA-filer
```

## Tillstånd

`active` är bekräftad slot. `pending` är färdig kandidat. `attempted` skrivs beständigt före kandidatimport. `previous` är föregående bekräftad slot, om den ännu finns kvar. `floor` är högsta staged versionsnummer; `seq` avgör senaste giltiga statusposten.

1. Hämta begränsat manifest och detached signatur, verifiera RSA före JSON-tolkning.
2. Validera schema, board, runtime, paths, storlekar och monotont versionsnummer.
3. Kontrollera ledigt utrymme konservativt (före radering; kan neka trots att utrymme skulle frigöras).
4. Pensionera eventuell `previous`-referens till mål-slotten. Radera endast inaktiv slot och skriv om från början.
5. Hämta signerade filer från digest-katalog, skriv manifest/signatur, flush + sync.
6. Läs tillbaka exakt filuppsättning, hash, storlek och kompilera varje `.py` på enheten.
7. Spara `pending`, `attempted=False`, `floor=version` i den andra statusposten; läs tillbaka. Reset görs av Context.
8. Nästa boot sparar `attempted=True` före import. Självtest följs av hälsoperiod och explicit `ctx.confirm()`.
9. Commit byter `active` och sätter `previous`. Om reset sker före commit rensas i stället pending och gamla active körs.

## Strömavbrott

| Avbrott | Förväntat resultat om filsystemet är intakt |
|---|---|
| Under manifest/nedladdning/kompilering | Aktiv slot startar; partiell inaktiv slot ignoreras |
| Under pending-skrivning | Senaste giltiga status avgör; gammal aktiv eller komplett kandidat |
| Efter attempted, före commit | Rollback till aktiv slot |
| Under commit | Tidigare giltig post ger rollback, ny giltig post ger ny aktiv |
| Båda posterna skadade | Ingen gissning efter högsta appversion; USB-återställning |

Statusposterna skrivs växelvis utan att båda ersätts samtidigt. Checksumman upptäcker oavsiktliga skador men är inte autentisering. Filsystemets durability vid spänningsfall är inget som Python-kod kan garantera; LittleFS och `os.sync()` reducerar risken, men båda posterna ligger på samma flash.

## Begränsningar och budget

Högst 32 filer, 64 KiB/fil, 256 KiB totalt och 12 KiB manifest. Alla filer måste vara UTF-8 `.py`. En fil läses i RAM för kompilering; kompilerad kod kräver ytterligare RAM. Gränserna är tak, ingen RAM-garanti. För stora importer/kompileringar kan ge MemoryError eller WDT-reset, vilket lämnar active orörd under staging eller ger rollback under trial.

Nedladdning streamas i 1024-byteblock. Socket-timeout är 3 s, body-deadline 30 s per fil. DNS/TLS/headers kan ändå blockera och watchdogens 8 s ger yttersta återstart. WDT får bara mat mellan steg/block; om en firmwarefunktion blockerar för länge kan en fungerande uppdatering därför misslyckas. Avsiktligt ingen bakgrundstimer som matar WDT vid låsning. TLS/framing-/nätverksfel fångas av appen och nästa kontroll sker vid nästa intervall; pågående trial gör ingen OTA.

Enhetsverifiering kan inte bevisa att alla kodvägar fungerar, att imports finns eller att hårdvara fungerar. Självtest och observation kompletterar syntaxkontroll. Behov av native-moduler måste provisioneras via firmware/USB.

## Appkontrakt och självtest före commit

`app_main.selftest(ctx)` ska returnera exakt `True`. Kontrollera här exempelvis givarnas ID, nödvändiga importer, lagring och att utgångar kan hållas säkra. Undvik farliga sidoeffekter. Importer ska vara snabba och utan sidoeffekter.

`app_main.run(ctx)` kör huvudloopen och returnerar aldrig. Den ska:

- Anropa `ctx.feed()` efter meningsfulla hälsokontroller, oftare än watchdogens 8 s.
- Under provstart anropa `ctx.confirm()` först efter verkligt fungerande periferienheter och minst `CONFIRM_AFTER_MS`.
- Anropa `ctx.check_update()` bara när appen är bekräftad och har nätverk/klocka.

Självtestet körs på en ren omstart i kandidatens slot, innan OTA-commit. En misslyckad kandidat importeras aldrig in i den gamla appens process. Kompilering testar syntax, inte korrekt runtime-beteende.

## Diagnostik vid återgång

Startkoden i `device/ota/boot.py` installeras via USB och tillhör inte appens OTA-paket. Under en provstart skriver den försöksnummer, version och senast påbörjade huvudsteg till `/ota-trial.txt`. Vid fångade undantag sparas även appens aktuella delsteg och feltyp. Undantagstexten sparas inte eftersom den kan innehålla privata uppgifter. Vid timeout anges vilken hälsokontroll som väntade eller om stabiliseringsperioden pågick.

Efter en misslyckad provstart tar startkoden bara med uppgifter från samma försöksnummer i `/log/rollback.txt`. Den tidigare appen för över raden till händelseloggen när tiden synkroniserats. En bekräftad provstart tar bort spårfilen. Full flash eller avbruten skrivning kan ge ofullständiga uppgifter. Diagnostikfel ska inte blockera återgången.

En plötslig omstart ger som mest det senast skrivna steget och kortets omstartskod. På Pico kan även en programstyrd omstart ge `WDT_RESET`. Koden i sig bevisar därför inte att watchdogens tidsgräns överskreds.

## Bildbuffert och minnesfragmentering

På Pico 2 W med Pimoronis MicroPython 1.29.0 kräver den testade PicoGraphics-konfigurationen 76 800 sammanhängande byte för displayen. Totalt ledigt RAM räcker inte som mått. Vid verifieringen kompileras alla appfiler och de tillfälliga allokeringarna kan dela upp ledigt RAM i mindre områden.

Startkoden i `device/ota/boot.py` reserverar därför 96 KiB före verifieringen. När hela partitionen har verifierats frigör den reservationen och manifestet, kör GC och importerar `display_hw` om filen finns i det signerade manifestet. Appen använder samma displayobjekt via MicroPythons modulcache. Äldre appar utan modulen behåller sin egen displayinitiering.

Den nya startkoden kräver USB-installation på befintliga kort. Appversion 25 loggar ”Display återanvänd från startkoden” när den har verifierat objektets identitet. Appuppdatering via OTA ensam installerar inte minnesreservationen.
