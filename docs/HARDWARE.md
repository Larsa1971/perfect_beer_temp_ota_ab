<!--
SPDX-FileCopyrightText: Copyright (C) 2026 Lars Lindqvist
SPDX-License-Identifier: AGPL-3.0-or-later
-->

# Testprotokoll och ärlig verifieringsnivå

Hosttester kör den verkliga signatur-, manifest-, lagrings- och uppdateringskoden under CPython, med filsystem/transport på datorn. De ersätter inte MicroPython på RP2350. De medföljande leveransresultaten finns i TEST_RESULTS.md.

## Innan en produktionsrelease

Notera kortrevision, firmware-UF2-version/hash, `sys.implementation`, `os.uname()`, ledig flash/RAM, WDT- och tidsinställningar. Kör följande på ett separat testkort med USB-loggning.

| Prov | Godkänt resultat |
|---|---|
| `device_probe.py` i GP22-serviceläge | Bigint/signatur, samtliga slot-A-hashar och MicroPython-kompilering fungerar, självtest True |
| Kallstart av provisionerad A | Temperaturstyrningen kör och nätverksfel hindrar inte lokalfunktionen |
| Ny giltig kandidat | B staged, trial, självtest och explicit commit; A blir previous |
| Nästa kandidat ger undantag i selftest | Automatisk reset och B återgår som aktiv; kandidaten provas inte igen |
| Ny kandidat med oändlig loop i selftest, utan feed | Hårdvaru-WDT reset; gammal active startar |
| Kandidat som feedar utan confirm | Context återställer efter TRIAL_TIMEOUT_MS; rollback |
| Modifierad fil/signatur | Avvisas före aktivering |
| Giltigt signerat fel board/runtime/path | Avvisas före slotbyte |
| Avbrutet Wi-Fi/TLS/ström under payload | Aktiv slot kör efter återstart |
| Strömavbrott under pending/attempted/confirm | Resultat enligt ARCHITECTURE.md; upprepa många gånger |
| Otillräcklig flash / MemoryError | Ingen ofullständig kandidat aktiveras |
| Fel TLS-handshake, chunked/redirect | Nätuppdatering avvisas, ingen osäker fallback |
| Båda statusposter trasiga | USB-serviceläge/recovery; ingen osignerad auto-vald app |
| GP22 till GND vid hård reset | App och WDT startar inte; USB går att använda |
| Långtidstest minst 24 h | Ingen oönskad reset; mät högsta tider för DNS, TLS, RSA, compile och självtest |

För rollback-prov: bygg en avsiktligt trasig men **signerad** testapp med ett nytt versionsnummer. Återställ inte `floor` för att återprova, skapa en ny högre testversion. Ha inga farliga laster anslutna under dessa tester.

## Kompilering och självtest

Hostens `compile()` fångar CPython-syntaxfel. Valfri `--mpy-cross` ger ytterligare MicroPython-syntaxkontroll, men hosten kör inte appar mot RP2350-drivrutiner. Enheten kompilerar varje fil igen före staging och före import. Den verkliga appens självtest körs bara på enheten, före commit.

Under GP22-serviceläge: `mpremote connect auto run tools/device_probe.py`. Detta importerar och kör aktiva appens selftest, med samma privilegier som appen. Kör enbart på avsedd signerad kod och säker testhårdvara. Sätt inga GP22-laster som gör servicebygeln farlig.

## Perfect Beer Temp

Med kompressorn frånkopplad, logga GP11 och GP0 från spänningspåslag genom följande prov.

1. Kontrollera låg nivå under start, reset, service, sensorfel och OTA. Kontrollera startspärren även efter nytt strömpåslag.
2. Simulera 28, 27,5 och 27 °C, testa GP12 och HIGH-stopp vid 26,5 °C. Kontrollera att utgångarna aldrig är höga samtidigt.
3. Bryt givarkontakten under LOW och HIGH. Kontrollera fellarm, avstängning och återhämtning. Prova INA260-fel under provstart.
4. Testa skärmens samtliga knappar, dygnsbyte, loggfiler, webb och tidssynk. Kör minst sex timmar och mät RAM med full temperaturhistorik.
5. Begär OTA under kylning. Kontrollera att arbetet väntar till OFF. Mät värsta paustid vid långsam eller bruten anslutning och kontrollera att regleringen återupptas.
