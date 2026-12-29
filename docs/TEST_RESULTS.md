<!--
SPDX-FileCopyrightText: Copyright (C) 2026 Lars Lindqvist
SPDX-License-Identifier: AGPL-3.0-or-later
-->

# Lokal verifiering

På Mac med CPython 3.15.2 och OpenSSL 4.1.0 kördes `sh tools/precommit.sh`. 32 tester godkändes inklusive mallens 24 tester. Python-filerna syntaxkontrollerades med compileall.

De nya testerna täcker startspärr, hysteres, lägesbyte, givarfel, hälsovillkor, servicepinne, webbformulär samt ett komplett signerat provbygge med USB-träd och lokal OTA-katalog. En simulerad provstart använder ersättningar för hårdvara och klocka. Testnycklar och paket skapas tillfälligt.

Ingen fysisk Pico, MicroPython-kompilator, riktig GitHub-nedladdning eller ansluten kompressor ingick. Se [hårdvaruproven](HARDWARE.md).

## Testkort 2026-12-22 – version 1 till 5

Pico 2 W med Pimoronis MicroPython 1.29.0, Pico Display 2, DS18B20 på GP28 och INA260 på 0x40. Ingen kompressor ansluten. Mätvärdena gäller detta kort. De signerade paketen överfördes via USB till en tillfällig katalog. En lokal transport matade kortets ordinarie Updater med manifest och filer. Val av slot, verifiering, provstart och bekräftelse utfördes av kortets egen kod.

| Version | Händelse och verifierat resultat |
|---|---|
| 1 | Första USB-installation i A. Fel på givarkontakten gav OFF. Efter återanslutning lästes temperatur igen. LOW/HIGH testades med simulerade värden och virtuella utgångar. Avläsning av negativ INA260-ström korrigerades. |
| 2 | Avsiktligt underkänt självtest i B. A åter aktiv, ingen väntande start, versionsgräns 2. |
| 3 | USB avbröts. En statuskontroll avbröt pågående provstart. Startpost 7 visade påbörjad B, post 8 visade återgång till A. |
| 4 | B bekräftad och kvar efter omstart. A reserv. Tillfälliga WiFi- och NTP-problem efter omstart. |
| 5 | Signerad app i A, 9 moduler, 67 753 byte källkod. Bekräftad efter provstart. Startpost 15 med A aktiv, B föregående, gräns 5 och ingen väntande start. B verifierades separat som version 4. |

### Version 5

- 37 tester godkända på Mac inklusive fem nya för WiFi, NTP, vänteläge, OTA-fel och slotvisning.
- Kortets device_probe verifierade filuppsättning, signatur, hashvärden, kompilering och självtest. 315 120 byte ledigt RAM vid provet.
- Före NTP visades ”Väntar på tid”. Ett anrop till energiackumuleringen lämnade dygnsnyckeln tom.
- Separat USB-prov av installerad WiFi-modul med frånkoppling på kortet. Återanslutning registrerades efter cirka 6 sekunder vid avläsning en gång i sekunden. Ett försök, ingen garanti för andra nät.
- Efter omstart svarade /, /status.json, /display.json och /tasks.json med HTTP 200. Alla fem uppgifter körde. HTML innehöll de sju nya statusfälten och reservversionen. JSON visade 23,1875 °C, synkroniserad tid, anslutet WiFi, 271 KiB ledigt RAM och B (v4) som reserv.
- Automatisk läsning av OTA-kanalen gav HTTP 404. Webbpanelen rapporterade att OTA-fil saknas. Inget publicerades.
- Nästa version på detta kort måste vara minst 6. Använd aldrig testpaket 2 eller 3 för distribution.

Återstår att prova en komplett nedladdning från publicerad kanal, avbrott under riktig nätverksöverföring, fysisk strömförlust, långtidstest och drift med faktisk last. Webbtestet kontrollerade HTTP och HTML, inte visuell återgivning eller knapparna.

## Version 7 · 23 december 2026

44 tester godkända på Mac. Simulerat dygnsbyte med 176 sekunder och stoppad kompressor bevarade gårdagens värde i räknare och loggutskrift. Tre sekunders drift över midnatt fördelades med två sekunder på föregående dag och en på den nya. Simulerade minnesfel och programfel gav olika meddelanden och avstängda utgångar.

Testkortet bekräftade version 7 i A via lokal USB-överföring. B var reserv med version 6. Webbpanelen och de tre JSON-adresserna svarade, fem uppgifter körde och historiken ökade från 17 till 22 prov. En intervallstädning tog 17 878 µs och ökade ledigt RAM från 103 680 till 251 216 byte. Enstaka mätning, inget långtidstest. Verklig midnatt med version 7 återstår att kontrollera. INA260-avläsning och nollpunkt oförändrade.

## Version 8 · 23 december 2026

47 tester godkända på Mac. Testkortet bekräftade version 8 i B, version 7 i A som reserv. Efter omstart svarade webbpanelen och alla tre JSON-adresserna. De fem bakgrundsuppgifterna körde. Temperaturhistoriken ökade från 6 till 15 prov under 18 sekunder och klockan var synkroniserad.

Kort USB-prov på samma Pico 2 W med MicroPython 1.29.0. För båda versionerna kördes ordinarie displaykod med ett fast givarvärde, kompressorutgångar av och ersatt väntan. Efter två uppvärmningsvarv mättes minskningen av ledigt RAM över tio snabba bildrutor. Resultaten per anrop är uppskattningar av tillfällig minnesåtgång, inte summor som ska adderas. Vanlig drift inkluderar flera samtidiga uppgifter och fler förändrade värden.

| Del | v7 byte | v8 byte |
|---|---:|---:|
| Displayvarv | 1 739 | 788 |
| Tidssträng per anrop | 304 | 304 |
| Historik | 64 | 64 |
| Ström, effekt och energiberäkning | 280 | 294 |
| Display-JSON | 1 808 | 1 824 |
| Förbered webbpanelens värden | 5 312 | 5 312 |

Statiska texter och oförändrade temperaturgränser återanvänds. Klocksträngen räknas om när sekunden ändras. Status uppdateras direkt i befintlig ordlista. Under separat webbtest registrerades tre intervallstädningar med 244 KiB ledigt efter varje och 17,72–17,84 ms per körning. Webbförfrågningar påverkar momentan minnesåtgång. Fysisk avläsning av displayens text och långtidstest ingick inte.

## Version 9 på testkortet 2026-12-25

54 lokala tester godkända. Signerat paket med 12 moduler installerat via USB och A/B-uppdateraren. Pico 2 W med MicroPython 1.29.0 bekräftade A med B (v8) som reserv. Fel lösenord, inaktuellt formulär, för kort stopptid och felaktiga temperaturgränser avvisades. Sparande, svenska tecken, ändrad bredd, larm, GC och fem timmars historik kontrollerades. Första omstartens HTTP-svar fick timeout. Kortet startade och läste in sparade värden. Fabriksåterställning och återgång till testpanelens namn och sex timmar verifierades efter ny omstart. Fem uppgifter körde och temperaturhistorik samt GC-räknare ökade. Strömavbrott vid filbyte simulerades lokalt. Ingen riktig kompressor, fysisk rollback, dygnskörning eller GitHub-publicering ingick i v9-provet.

## Version 10 på testkortet

57 lokala tester godkända. Signerad version 10 bekräftad i B med A (v9) som reserv. Kontrollerade rubrikordning, lösenordsfält, formulär och svar från HTTP-anrop. Tomt lösenord avvisades för alla tre åtgärder. En tillfällig provfil raderades och övriga filnamn fanns kvar. Manuell OTA-kontroll köades och rapporterade HTTP 404. Ingen ny version laddades ned. Omstart gav svar och kortet kom tillbaka med fem aktiva uppgifter och växande historik.

## Version 15, 26 december 2026

69 lokala tester. På Pico 2 W med MicroPython 1.29.0 bekräftades signerad v15 i A med B (v14) i reserv. I en separat provkatalog rensades en 30 dagar gammal provfil och en 29 dagar gammal fil behölls. Kontrollerade läsning, nedladdning, fel lösenord, fel formulärnyckel, avvisade sökvägar samt radering av enbart provfil. Tre äldre loggar, fem dygnsfiler och inställningar verifierades mot kopior. Kontroll via OTA gav HTTP 404. Planerad webbomstart registrerades följd av watchdog som rapporterad orsak. Minnesvarning följd av återhämtning under webbtestet. Givarfel, stoppad uppgift, watchdog och rollback har simulerats. Ingen medvetet framkallad fysisk krasch eller återgång på testkortet.

## Version 16

72 lokala tester. 24 timmar på Pico 2 W utan kompressor. 1779 av 1780 statusanrop lyckades. En nätverksmiss och en sekunds datumskillnad vid midnatt. Inga omstarter. LOW i 4500 s fördelat på 3599 och 901 s. Uppdaterad startkod via USB frigör minne före displaystart.

## Version 17–29

Sammanfattning av tidigare prov. Se [versionshistoriken](../CHANGELOG.md) för funktionerna i varje version.

| Version | Omfattning och resultat |
|---|---|
| 17–21 | Övergång till signerad OTA via GitHub. Lokala tester omfattar tidsvisning, valbara kontrollintervall och bevarade inställningar. |
| 22 | Frysen gick tillbaka till föregående app vid OTA. Version 22 installerades därefter via USB. |
| 23–24 | Kylen fick återgång vid provstart. Tidigare initiering i appen räckte inte för tillförlitlig start. |
| 25 | Startkoden uppdaterades via USB med reservation på 96 KiB. OTA till version 25 lyckades på båda korten. |
| 26 | Tester av sparade dygnsräknare omfattar återläsning, datumbyte och fel. Knappkombinationen är Stat1 + Stat2. |
| 27–28 | Filsystemets läsning och sortering testades. Kataloger visas före filer även i underkataloger. |
| 29 | Automatisk OTA från 28 till 29 bekräftades på Kylen och Frysen. Lokala tester omfattar även ofullständiga uppgifter om flashminnet. |

## Installationsverktyg efter version 29

116 godkända värddatortester inklusive sex nya installationstester. Tillfälliga testnycklar och signerade paket används. Testerna kontrollerar filhuvuden, befintlig verifieringsnyckel, startfiler, två oberoende startposter, tom reservplats, ändrat appinnehåll, avbrott vid fel, kopieringsordning och självtest av aktiv plats.

USB-anrop och kortets självtest simulerades. Minnesfragmentering på fysisk hårdvara, firmware och elektriska utgångar behöver fortfarande kontrolleras på ett nytt kort enligt [hårdvaruproven](HARDWARE.md).
