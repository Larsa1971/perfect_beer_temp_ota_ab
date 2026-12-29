<!--
SPDX-FileCopyrightText: Copyright (C) 2026 Lars Lindqvist
SPDX-License-Identifier: AGPL-3.0-or-later
-->

# Felsökning

**OSError(103) / ECONNABORTED:** TCP/TLS-anslutningen avbröts; felkoden pekar inte ensam ut orsaken. Kontrollera 2,4 GHz-Wi-Fi, DNS, internetåtkomst, att rätt kortfirmware används, RAM, TLS-stöd och loggen före felet. Detta repo använder GitHub via port 443, inte en lokal Mac-server. Denna variant har avsiktligt ingen CA-verifiering; kontrollera signaturerna och filhasharna.

**HTTP 404:** kontrollera OWNER/REPO/ref, publik läsbarhet och att `channel/` samt `releases/` finns på rätt branch. Öppna rätt adress enligt [OTA-guiden](RELEASE.md) på datorn. Referensen måste ha enkelt namn utan slash.

**Invalid manifest signature:** fel publik nyckel, ändrat manifest/radslut, blandat cachepar eller felaktig signatur. Kör hostens verify mot exakt publicerad release; vänta på cache vid nylig publicering. Inga manuella JSON-ändringar efter signering.

**Ingen ny version hittas:** `version` måste överstiga beständig `floor`. En misslyckad provversion förbrukas avsiktligt. Gör nästa release med högre nummer. `floor` kan inspekteras via `Store().load()` i service-REPL.

**Watchdog-reset under uppdatering:** DNS/TLS/kompilering/RSA kan överstiga tidsbudgeten på verklig firmware. Mät i GP22-serviceläge. Behåll integritetskontrollerna. Anpassa filstorlekar, app och firmware efter mätning; anta inte att en ökad WDT-timeout stöds på porten.

**Provstart rollbackar trots fungerande app:** kontrollera att selftest returnerar True, att appen feedar efter hälsokontroller och bekräftar efter observationsperiod men före provtidsgränsen. Strömavbrott under trial räknas som misslyckat försök.

**Reset-loop i bekräftad app:** GP22 till GND, fysisk omstart och öppna USB-REPL. Rätta lokala inställningar eller provisionera en granskad signerad app via USB. Automatisk rollback för obegränsade framtida watchdogfel i bekräftad kod ingår inte.

**Båda statusposter trasiga:** kopiera inte en slumpmässig kandidat till active. Återprovisionera med en känd signerad release via USB. Säkerhetskopiera loggar först. Om firmware/rot är trasig behövs BOOTSEL och eventuell filsystemsåterställning. UF2-installation kan behålla data; anta inte att gamla filer försvinner automatiskt.

## Återställning och begränsningar

- En reset, exception, watchdog eller strömavbrott under provstart ger rollback vid nästa boot. Även ett ofarligt strömavbrott förbrukar provförsöket.
- En vanlig exception i en bekräftad app kan falla tillbaka en gång till sparad tidigare slot. En watchdog-reset **efter bekräftelse** startar däremot den bekräftade appen igen. Detektering av godtyckliga produktfel kräver produktanpassad hälsologik.
- Vid nästa OTA återanvänds den gamla slotten, så den äldre fallbacken pensioneras innan skrivningen börjar.
- GP22 till GND vid hård reset ger USB-serviceläge utan app/watchdog. Om den betrodda roten inte kan köras behövs BOOTSEL och eventuell ominstallation/radering av filsystemet.
- A/B skyddar aldrig firmware, supervisor, rootinställningar, flashhårdvara eller ett helt förstört gemensamt filsystem.

Läs [arkitektur](ARCHITECTURE.md), [säkerhet](SECURITY.md) och [felsökning](TROUBLESHOOTING.md) före användning i en produkt.

## Fel vid nyinstallation

- **Connect GP22 to GND**. Kontrollera serieport och bygel med strömmen bruten. Anslut sedan kortet igen.
- **Expected an empty filesystem**. Granska filerna med `mpremote connect "$PORT" fs ls :`. Avbryt vid befintliga data och säkerhetskopiera dem. Skriptet återupptar inte en delvis genomförd kopiering.
- **MemoryError vid PicoGraphics**. Kontrollera Pimoronis firmware och att både `/ota/boot.py` och datorns `tools/device_probe.py` kommer från aktuell main. Vid komplett filöverföring kan du med GP22 byglad starta om och köra bara `mpremote connect "$PORT" run tools/device_probe.py`. Självtestet använder samma reservation på 96 KiB som uppstarten. Spara felutskriften om felet kvarstår.
