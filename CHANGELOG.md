<!--
SPDX-FileCopyrightText: Copyright (C) 2026 Lars Lindqvist
SPDX-License-Identifier: AGPL-3.0-or-later
-->

# Versionshistorik

## Underhåll efter version 29

Nyinstallation med `tools/install.sh`, gemensam minneshantering vid självtest och start, skydd mot överskrivning av verifieringsnyckeln samt automatiska kontroller av filhuvuden och installation. Ändringarna gäller datorverktyg och dokumentation. Befintliga kort behöver varken USB eller OTA.

## Publicerade appversioner

| Version | Viktigaste ändring |
|---|---|
| 29 | Filsystem visar hur flashminnet är fördelat. |
| 28 | Mappar visas före filer på varje nivå. |
| 27 | Skrivskyddad filsystemsvy i Inställningar. |
| 26 | Stat1 och Stat2 sparar dygnsräknare inför planerad avstängning. |
| 25 | Startkoden reserverar minne och laddar verifierad displaykod tidigt. |
| 24 | Displayens bildbuffert skapas tidigare i appen. |
| 23 | Diagnostik vid provstart och redovisning av mättid. |
| 22 | Dygnsmedelvärden använder faktisk mättid. Räknare sparas inför OTA. |
| 21 | Kompressortid för idag och igår visas i timmar. |
| 20 | Installationsguide för tomt kort och SPDX-märkning. |
| 19 | Standardintervall för OTA är 12 timmar och för minnesstädning 3 sekunder. |
| 18 | Uppdelad webbserver och valbara intervall för OTA-kontroll. |
| 17 | Webbpanelen visar senaste och nästa OTA-kontroll. |
| 16 | Första publicerade basversionen i projektets Git-historik. |

Äldre utvecklingsprov finns i [testprotokollet](docs/TEST_RESULTS.md).
