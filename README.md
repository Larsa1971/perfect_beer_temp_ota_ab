<!--
SPDX-FileCopyrightText: Copyright (C) 2026 Lars Lindqvist
SPDX-License-Identifier: AGPL-3.0-or-later
-->

# Perfect Beer Temp · Pico 2 W

Testversion för Pimoronis MicroPython, Pico Display 2, DS18B20 och INA260.
Appen styr två kompressorutgångar, visar temperatur och energistatistik, sparar dygnsloggar i `/data` och erbjuder en lokal webbpanel.

**Före anslutning av kompressorn** ska styrningen provas med utgångarna frånkopplade. Bekräfta pinout, aktiv nivå, tillåten växling LOW till HIGH, temperaturgränser och minsta stopptid mot den verkliga installationen. Kontrollera även att GP22 är ledig. Se [testprotokollet](docs/HARDWARE.md).

## Kom igång

1. Följ [Nyinstallation på en tom Pico 2 W](docs/INSTALLATION.md). Välj befintligt signerat paket eller ett eget bygge. Inga mellanversioner krävs.
2. Kontrollera givare och utgångar med [testprotokollet](docs/HARDWARE.md).
3. Öppna [webbinställningarna](docs/SETTINGS.md) för att anpassa styrning, loggning och OTA.

[Versionshistorik](CHANGELOG.md) · [Publicera en ny OTA-version](docs/RELEASE.md) · [Felsökning](docs/TROUBLESHOOTING.md)

## Standardvärden och anslutningar

| Inställning | Värde |
|---|---|
| LOW stopp / start | 27 / 28 °C |
| HIGH stopp / start | 26,5 / 27,5 °C |
| Temperaturlarm | 29 °C |
| Startspärr efter boot och stopp | 180 s, verifierat av ägaren mot kompressorns datablad |
| LOW / HIGH | GP11 / GP0, aktiv hög |
| DS18B20 / INA260 | GP28 / SDA GP26 och SCL GP27 |
| Knappar / bakljus / RGB | GP12–15 / GP20 / GP6–8 |
| USB-service | GP22 till GND vid start |

GP12 begär HIGH medan LOW kör och temperaturen är minst 27,5 °C. Detta är en direkt lägesväxling med båda utgångarna låga mellan skrivningarna. Ingen tidsfördröjning mellan lägena. GP14 växlar bakljus, GP13 och GP15 visar statistik respektive status. Vid läsfel, 85 °C eller ogiltigt mätvärde stängs båda utgångarna av. Vid utebliven mätning reagerar huvudloopen efter fem sekunder om den kan köras. Hårdvarans watchdog är satt till åtta sekunder.

## Kod och uppdateringar

- `device/` är den USB-installerade roten. `boot.py` sätter utgångarna låga. Behåll samma pinout i `device/config_hw.py`. `device/config.py` anger GitHub och återställning.
- `app/app_main.py` sköter provstart, övervakning och OTA. `app/compressor.py` styr utgångarna. `app/app_config.py` har temperaturer och tidsgränser.
- `app/controller.py` samlar givare, display, statistik och energi. Nätverk, tid, webb och övervakning har egna moduler. GP15 visar lokal version och senaste OTA-status.
- OTA byter hela appen mellan A och B på samma filsystem. En provstart kräver färska temperatur-, display- och energisignaler i minst tio sekunder. Efter en misslyckad provstart väljs tidigare app vid omstart. Första USB-installationen saknar reservversion.
- OTA kontrolleras automatiskt efter uppstart och därefter som standard var tolfte timme eller på begäran från webbpanelen. Kontrollen väntar på WiFi, fungerande mätning och avstängd kompressor. Kontinuerlig kylning kan skjuta upp OTA på obestämd tid.
- OTA använder signerat manifest och filhashar. TLS-klienten verifierar inte servercertifikatet. Läs [säkerhetsmodellen](docs/SECURITY.md) och [arkitekturen](docs/ARCHITECTURE.md).

Privata nycklar, `device/secret.py`, den lokala verifieringsnyckeln och USB-byggen ligger utanför Git. Lägg aldrig hemligheter i `app/`. [Testresultat](docs/TEST_RESULTS.md) · [Felsökning](docs/TROUBLESHOOTING.md)

## Webbpanel och nätverk

Under [Inställningar → Filsystem](docs/SETTINGS.md#filsystem) visas ledigt och använt flashutrymme, aktiv app och reservversion. Välj **Visa kataloger och filer** för en skrivskyddad översikt med storlekar. Kortet läser en katalogpost i taget och skickar resultatet till webbläsaren.

Webbpanelen visar appversion, körande slot, reservversion, startstatus, OTA, WiFi och klocka. Samma information finns under display i /status.json och /display.json. HTTP 404 betyder att en efterfrågad OTA-fil saknas. Kontrollera kanal och releasefiler om uppdateringar ska vara publicerade.

WiFi kontrolleras var tredje sekund när länken är uppe. Vid fel väntar kortet 2, 4, 8, 16 och därefter högst 30 sekunder mellan anslutningsförsöken. Vart tredje misslyckande återställer nätverksgränssnittet. NTP försöker separat med ökande väntetid upp till fem minuter. Före första synkronisering visas ”Väntar på tid”. Total energimätning och reglering fortsätter men dygnsstatistik och daterade kompressortider väntar.

## Planerad avstängning

1. Vänta tills kortet har synkroniserad tid och en bekräftad app. Släpp båda statistikknapparna.
2. Håll **Stat1 (GP13)** och **Stat2 (GP15)** intryckta tillsammans i tre sekunder. Ett kortare tryck avbryter. Knapparna fungerar som vanligt var för sig.
3. Vänta på **Statistik sparad** och **Du kan stänga av nu** innan du bryter strömmen. Vid klockfel eller skrivfel visas ingen sådan bekräftelse. Släpp knapparna och försök igen.
4. Om strömmen är kvar ligger båda kompressorutgångarna låga. Mätning, webb och OTA är pausade. Släpp båda knapparna och håll sedan in dem tillsammans i tre sekunder för omstart. Det vanliga återstartsskyddet gäller.

Kortet sparar dagens och gårdagens dygnsräknare i `/daily-power.json` med kontrollsumma. Filen kontrolleras innan displayen ger klartecken. Vid nästa start fortsätter temperaturstyrningen även om klockan ännu inte är synkroniserad. Återläsningen väntar på svenskt datum. Samma dag fortsätter räknarna utan att tiden avstängd räknas med. En senare dag avslutas sparat dygn i `/data` och dagens räknare börjar på noll. Vid längre avbrott skapas inga filer för dagar utan mätdata och det sparade dygnet visas inte som gårdagen.

Funktionen gäller planerad avstängning. Temperaturhistorik i RAM, totaler sedan start och utgångslägen sparas inte.

## Dygnsstatistik och OTA

Dagens energiförbrukning anges i Wh och dagens strömförbrukning i Ah. Dygnsfilen visar mättid i millisekunder och timmar. Snittström och snitteffekt är Ah respektive Wh delat med faktisk mättid i timmar. Filnamnet visar samma ström med tre decimaler, exempelvis `2026-12-29_0.26Ah_0.052A.txt` efter fem timmar. Utan mättid visas `--`. Intervall över tio sekunder, avbrott vid läsfel och intervall över dygnsgränsen räknas bort. Kompressorns procenttal avser fortfarande ett nominellt dygn på 24 timmar.

Inför en OTA-installation sparas dagens mättid, Ah, Wh, kompressortid och föregående dygns värden i `/daily-ota.json`. Om skrivningen misslyckas avbryts installationen. Den nya versionen läser filen en gång vid provstart. Om datumet ändrats avslutas den sparade dagen efter tidssynkroniseringen. Omstartstiden ingår inte i mättiden.

Båda versionerna behöver stöd för detta. Version 21 kan inte spara värden inför sin uppdatering. Temperaturhistorik, totaler sedan start och styrutgångar återställs inte från filen. Vanlig omstart, strömavbrott och rollback har ingen garanterad återläsning.

## Drift och minne

Displayens Free visar ledigt RAM vid senaste skärmuppdateringen. GC visar ledigt RAM direkt efter senaste manuella minnesstädningen. Båda använder 1 024 byte per enhet. Webbpanelen visar dessa mått tillsammans i KiB och dessutom hur mycket RAM som används. JSON-fälten heter mem_free_kb, gc_free_kb och mem_used_kb. gc_free_kb är null före första manuella städningen.

Dygnsbytet sparar kompressorns sekunder tillsammans med energivärdena. Webbpanelen visar kompressortiden för både igår och idag i timmar med tre decimaler. Exempelvis motsvarar 0.250 timmar 15 minuter. Senaste styrfel skiljer på givarfel, minnesfel och programfel. Vid fel i mätloopen stängs båda utgångarna av.

Manuell minnesstädning sker normalt var tredje sekund och inför OTA, dygnsloggning och generering av hela HTML-sidan. Vid mindre än 64 KiB ledigt RAM görs en extra kontroll med minst en sekund mellan lågminnesstädningarna. MicroPythons automatiska städning är kvar. Statistiken gäller manuella körningar. Lägsta fria RAM är lägsta observerade värde sedan appstart. Jämför gc_after i byte med tidigare versioners mätningar efter städning. Webbpanelens aktuella minne kan variera mellan körningarna.

Se [protokollet](docs/TEST_RESULTS.md) för omfattning och begränsningar.

## OTA-status

Under System och uppdatering visas senaste kontrollen, senast verifierad version i GitHub-kanalen, nästa planerade kontroll och tidpunkten då en provstart bekräftades. Uppgifterna finns i RAM och kan saknas efter omstart eller före tidssynkronisering.

## Hämtning och verifiering

Manifest och signatur hämtas en gång per kontroll. Paketet mellanlagras i den reserverade katalogen `/ota-download` och kontrolleras av den befintliga installationsmodulen. Katalogen rensas vid nästa start. Använd den inte för egna filer. Hämtningen väntar på nya temperaturprov mellan filerna och avbryts om kylning startar. Enstaka HTTPS-anrop och den lokala verifieringen kan fortfarande pausa mätningarna.

## Licens och kontakt

Copyright (C) 2026 Lars Lindqvist · [larsa.dev.python@gmail.com](mailto:larsa.dev.python@gmail.com)

Projektet är fri programvara under [GNU Affero General Public License](LICENSE), version 3 eller senare enligt ditt val (AGPL-3.0-or-later). Programmet tillhandahålls utan garanti.
