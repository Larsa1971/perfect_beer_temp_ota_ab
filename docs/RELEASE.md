<!--
SPDX-FileCopyrightText: Copyright (C) 2026 Lars Lindqvist
SPDX-License-Identifier: AGPL-3.0-or-later
-->

# Publicera en signerad OTA-version

Ändringar enbart i guider, tester och datorverktyg kräver ingen OTA. Kör `sh tools/precommit.sh` före publicering på main. Samma skript körs av GitHub Actions och kontrollerar SPDX, copyright och skripttolk i Git-spårade filer. Lägg till nya filer i Git före kontrollen. Licenstexten och JSON- och signaturfiler är undantagna.

Det här är ett underhållssteg efter [nyinstallationen](INSTALLATION.md). Använd samma privata nyckel som hör till kortets verifieringsnyckel. Välj ett högre nummer än alla tidigare publicerade och provade versioner. Kör från projektroten. Ange en ren, uppdaterad arbetskopia av grenen `ota` i en separat mapp.

```sh
OTA_DIR=../perfect_beer_temp_channel
VERSION=${VERSION:?Ange ett nytt ledigt versionsnummer först}
sh tools/precommit.sh
python3 tools/release.py build --version "$VERSION" --output "build/v$VERSION" --private keys/release.pem
python3 tools/release.py verify --release "build/v$VERSION"
python3 tools/release.py publish-tree --release "build/v$VERSION" --destination "$OTA_DIR"
```

Stanna vid fel. Kontrollera ändringarna innan du publicerar `channel/` och `releases/` i samma commit. Kör `git add channel releases`, `git commit` och `git push` i den separata OTA-checkouten. Kopiera aldrig hela arbetsrepot eller `USB-mappen` dit. Behåll tidigare releasekataloger; byt inte innehåll under en befintlig digest.

Enheten läser:

```text
https://raw.githubusercontent.com/OWNER/REPO/ota/channel/manifest.json
https://raw.githubusercontent.com/OWNER/REPO/ota/channel/manifest.sig
https://raw.githubusercontent.com/OWNER/REPO/ota/releases/<manifest-sha256>/app_main.py
```

GitHub kan cachelagra filerna olika länge. Ett blandat manifest/signatur-par avvisas säkert och nästa försök sker senare. SHA-sökvägen binder nyttolasten till det signerade manifestet. Appen kontrollerar efter hälsoperioden och sedan som standard var tolfte timme. Välj **Inställningar → Avancerat → Starta OTA-uppdatering** för ett tidigare försök. Tillfälliga nätverksfel lämnar aktiv app intakt och försöks igen vid nästa intervall.
