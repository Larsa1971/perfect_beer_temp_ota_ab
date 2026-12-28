# Perfect Beer Temp · Pico 2 W

Testversion för Pimoronis MicroPython, Pico Display 2, DS18B20 och INA260.
Appen styr två kompressorutgångar, visar temperatur och energistatistik, sparar dygnsloggar i `/data` och erbjuder en lokal webbpanel.

**Före anslutning av kompressorn** ska styrningen provas med utgångarna frånkopplade. Bekräfta pinout, aktiv nivå, tillåten växling LOW till HIGH, temperaturgränser och minsta stopptid mot den verkliga installationen. Kontrollera även att GP22 är ledig. Se [testprotokollet](docs/HARDWARE.md).

## Börja här

1. Kör `sh tools/precommit.sh` från projektroten med Python 3.10+ och OpenSSL.
2. Jämför filerna och firmwareversionen på den befintliga enheten med Mac-kopian. Säkerhetskopiera enheten inklusive loggar. Använd helst ett separat testkort.
3. Följ [installationsguiden](docs/INSTALLATION.md) för lokala inställningar, signering och första USB-installation. Den gamla OTA-funktionen kan inte installera den nya roten.
4. Testa först offline, sedan på ett betrott lokalt nät. Webbpanelen finns på `http://<Pico-IP>/`. Läsning är öppen. Tomt WEB_PASSWORD stänger av administrationen. POST skickas över okrypterad HTTP.
5. Följ [OTA-guiden](docs/INSTALLATION.md#5-publicera-ota-på-github) först när publicering är aktuell. Ingen OTA-kanal behövs för att prova den lokala regleringen.

## Version 9

**Version 16** kräver uppdaterad `/ota/boot.py` via USB före appuppgraderingen. Se avsnittet om version 16 i [Webbinställningar och uppgradering](docs/SETTINGS.md). Äldre kort behöver först `device/config_hw.py` i kortets rot via USB.

## Inställningar från Mac-kopian

| Inställning | Värde |
|---|---|
| LOW stopp / start | 27 / 28 °C |
| HIGH stopp / gräns för övergång | 26,5 / 27,5 °C |
| Temperaturlarm | 29 °C |
| Startspärr efter boot och stopp | 180 s, verifierat av ägaren mot kompressorns datablad |
| LOW / HIGH | GP11 / GP0, aktiv hög |
| DS18B20 / INA260 | GP28 / SDA GP26 och SCL GP27 |
| Knappar / bakljus / RGB | GP12–15 / GP20 / GP6–8 |
| USB-service | GP22 låg vid start, preliminärt val |

GP12 begär HIGH medan LOW kör och temperaturen är minst 27,5 °C. Detta är en direkt lägesväxling med båda utgångarna låga mellan skrivningarna. Ingen tidsfördröjning mellan lägena. GP14 växlar bakljus, GP13 och GP15 visar statistik respektive status. Vid läsfel, 85 °C eller ogiltigt mätvärde stängs båda utgångarna av. Vid utebliven mätning reagerar huvudloopen efter fem sekunder om den kan köras. Hårdvarans watchdog är satt till åtta sekunder.

## Kod och uppdateringar

- `device/` är den USB-installerade roten. `boot.py` sätter utgångarna låga. Behåll samma pinout i `device/config_hw.py`. `device/config.py` anger GitHub och återställning.
- `app/app_main.py` sköter provstart, övervakning och OTA. `app/compressor.py` styr utgångarna. `app/app_config.py` har temperaturer och tidsgränser.
- `app/controller.py` samlar givare, display, statistik och energi. Nätverk, tid, webb och övervakning har egna moduler. GP15 visar lokal version och senaste OTA-status.
- OTA byter hela appen mellan A och B på samma filsystem. En provstart kräver färska temperatur-, display- och energisignaler i minst tio sekunder. Efter en misslyckad provstart väljs tidigare app vid omstart. Första USB-installationen saknar reservversion.
- OTA kontrolleras automatiskt efter uppstart och därefter som standard var tolfte timme eller på begäran från webbpanelen. Kontrollen väntar på WiFi, fungerande mätning och avstängd kompressor. En synkron nedladdning pausar mätningar och kan fördröja kylstart. Kontinuerlig kylning kan skjuta upp OTA på obestämd tid.
- OTA använder signerat manifest och filhashar. Mallens TLS-klient verifierar inte servercertifikatet. Läs [säkerhetsmodellen](docs/SECURITY.md) och [arkitekturen](docs/ARCHITECTURE.md).

Privata nycklar, `device/secret.py`, den lokala verifieringsnyckeln och USB-byggen ligger utanför Git. Lägg aldrig hemligheter i `app/`. [Testresultat](docs/TEST_RESULTS.md) · [Felsökning](docs/TROUBLESHOOTING.md)

## Webbpanel och nätverk

Webbpanelen visar appversion, körande slot, reservversion, startstatus, OTA, WiFi och klocka. Samma information finns under display i /status.json och /display.json. HTTP 404 betyder att en efterfrågad OTA-fil saknas. Kontrollera kanal och releasefiler om uppdateringar ska vara publicerade.

WiFi kontrolleras var tredje sekund när länken är uppe. Vid fel väntar kortet 2, 4, 8, 16 och därefter högst 30 sekunder mellan anslutningsförsöken. Vart tredje misslyckande återställer nätverksgränssnittet. NTP försöker separat med ökande väntetid upp till fem minuter. Före första synkronisering visas ”Väntar på tid”. Total energimätning och reglering fortsätter men dygnsstatistik och daterade kompressortider väntar.

## Drift och minne

Version 16 är testad under ett dygn på testkort utan ansluten kompressor.

Displayens Free visar ledigt RAM vid senaste skärmuppdateringen. GC visar ledigt RAM direkt efter senaste manuella minnesstädningen. Båda använder 1 024 byte per enhet. Webbpanelen visar dessa mått tillsammans i KiB och dessutom hur mycket RAM som används. JSON-fälten heter mem_free_kb, gc_free_kb och mem_used_kb. gc_free_kb är null före första manuella städningen.

Dygnsbytet sparar kompressorns sekunder tillsammans med energivärdena. Gårdagens räknare visas i webbpanelen och återställs vid omstart. Senaste styrfel skiljer på givarfel, minnesfel och programfel. Vid fel i mätloopen stängs båda utgångarna av.

Manuell minnesstädning sker normalt var tredje sekund och inför OTA, dygnsloggning och generering av hela HTML-sidan. Vid mindre än 64 KiB ledigt RAM görs en extra kontroll med minst en sekund mellan lågminnesstädningarna. MicroPythons automatiska städning är kvar. Statistiken gäller manuella körningar. Lägsta fria RAM är lägsta observerade värde sedan appstart. Jämför gc_after i byte med tidigare versioners mätningar efter städning. Webbpanelens aktuella minne kan variera mellan körningarna.

 Se [protokollet](docs/TEST_RESULTS.md) för omfattning och begränsningar.

## Version 17

Under System och uppdatering visas senaste kontrollen, senast verifierad version i GitHub-kanalen, nästa planerade kontroll och tidpunkten då en provstart bekräftades. Uppgifterna finns i RAM och kan saknas efter omstart eller före tidssynkronisering. Vid en nyare version hämtar startmodulen själv det signerade manifestet igen innan installation. Installera startkoden för version 16 via USB först.

## Version 18

Webb- och displaykoden är uppdelad i mindre filer. Från version 18 hämtas manifest och signatur en gång per kontroll. Paketet mellanlagras i den reserverade katalogen `/ota-download` och kontrolleras av den befintliga installationsmodulen. Katalogen rensas vid nästa start. Använd den inte för egna filer. Hämtningen väntar på nya temperaturprov mellan filerna och avbryts om kylning startar. Enstaka HTTPS-anrop och den lokala verifieringen kan fortfarande pausa mätningarna. Uppdateringen *till* version 18 använder den tidigare versionens hämtare.
