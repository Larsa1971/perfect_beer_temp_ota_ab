<!--
SPDX-FileCopyrightText: Copyright (C) 2026 Lars Lindqvist
SPDX-License-Identifier: AGPL-3.0-or-later
-->

# Installera Perfect Beer Temp på en tom Pico 2 W

Du installerar hela systemet via USB direkt från en vald release. Tidigare appversioner behövs inte. Datorn förbereder en mapp med startkod, inställningar, verifieringsnyckel och en signerad app i plats A. Plats B är tom tills första OTA-uppdateringen lyckas.

**Använd bara ett tomt kort.** Koppla bort produktionskortet och kompressorn. Stäng Thonny och tillägg som automatiskt öppnar serieporten. Om kortet redan innehåller filer, stanna och säkerhetskopiera dem innan du fortsätter. Guiden raderar inget filsystem.

## 1. Förbered kortet

1. Anslut Pico Display 2, DS18B20 på GP28 och INA260 på I²C1 med SDA på GP26, SCL på GP27 och adress 0x40. Kontrollera [stiftlistan](../device/config_hw.py). Lämna GP11 och GP0 frånkopplade från kompressorn.
2. Hämta [Pimoronis MicroPython](https://github.com/pimoroni/pimoroni-pico/releases) för **Raspberry Pi Pico 2 W** med PicoGraphics. Testkortet har körts med 1.29.0. Har kortet redan rätt firmware kan du hoppa över själva UF2-installationen.
3. Håll BOOTSEL intryckt när du ansluter USB med en datakabel. Släpp när USB-volymen visas. Kopiera UF2-filen dit och vänta på omstart. En firmwareinstallation kan lämna tidigare filer kvar.
4. Bryt strömmen. Kontrollera att GP22 är ledig och bygla GP22 till GND. Anslut USB igen. Låt bygeln sitta kvar under installation och självtest.

## 2. Förbered Macen

Om du saknar projektet, hämta först källkoden med Git. Har du redan en lokal kopia, gå till projektroten och hoppa över kloningen.

```sh
git clone https://github.com/Larsa1971/perfect_beer_temp_ota_ab.git
cd perfect_beer_temp_ota_ab
```

Kontrollera att arbetskopian är ren. Vid lokala ändringar, spara dem separat eller använd en ny klon. Uppdatera startkoden och verktygen innan du hämtar appen. Att hämta enbart `ota` uppdaterar inte startkoden.

```sh
git status --short
git switch main
git pull --ff-only origin main
git diff --exit-code origin/main -- device tools
```

Stanna vid fel eller avvikelser. Använd Python 3.10 eller senare och OpenSSL 3. Om macOS visar LibreSSL kan du installera OpenSSL med `brew install openssl@3` och köra `export PATH="$(brew --prefix openssl@3)/bin:$PATH"`.

```sh
python3 -m venv .venv
source .venv/bin/activate
python3 -m pip install -r requirements-dev.txt
openssl version
sh tools/precommit.sh
mpremote connect list
```

Ange serieporten för det nya kortet från listan. Ersätt exemplet nedan. Kör alla steg i samma terminal och stanna vid första fel.

```sh
PORT=/dev/cu.usbmodemXXXX
mpremote connect "$PORT" exec "import sys, os, ssl, picographics, onewire, ds18x20; print(sys.implementation, os.uname(), os.listdir('/'))"
```

Kontrollera kortmodell och firmware. Avbryt om det finns en befintlig installation, exempelvis `main.py`, `slots` eller `ota-state`.

## 3. Välj nätverk och app

```sh
umask 077
cp -n device/secret.py.example device/secret.py
mkdir -p build
JOB=$(mktemp -d build/install.XXXXXXXX)
```

Öppna `device/secret.py` i en texteditor. Kontrollera även en befintlig fil. Ange `WIFI_SSID` för ett 2,4 GHz-nät, `WIFI_PASSWORD` och ett separat `WEB_PASSWORD`. Tomt webblösenord stänger av administrationen. Använd ett betrott nät eftersom webbpanelen använder okrypterad HTTP.

**Välj ett av följande två alternativ.** Fortsätt sedan direkt till steg 4.

### A. Normal installation från befintlig OTA-kanal

Använd den befintliga, betrodda `device/trust.py` från signeringsdatorn. Den ingår inte i en ny Git-klon. Kontrollera ägare, repo och gren i `device/config.py` samt att `origin` är rätt repo. Skapa ingen ny nyckel. Den privata nyckeln behövs inte för att installera en redan signerad release.

Kopiera `device/trust.py` från signeringsdatorn eller en betrodd säkerhetskopia till samma sökväg i projektet. Exempelfilen innehåller ingen fungerande nyckel. Kör följande på signeringsdatorn och på installationsdatorn.

```sh
shasum -a 256 device/trust.py
```

Jämför hela filens SHA-256 med värdet från signeringsdatorn via en separat betrodd kanal. Även ändrade kommentarer ger ett annat filavtryck. Vid skillnad, stanna och kontrollera källan. Spara filen tillsammans med den krypterade säkerhetskopian av nyckelparet och förvara kontrollvärdet separat. För en ny installation behöver du endast återställa den publika filen.

Hämta sedan den signerade appen.

```sh
git remote get-url origin
git fetch origin refs/heads/ota
REF=$(git rev-parse FETCH_HEAD)
DIGEST=$(git show "${REF}:channel/manifest.json" | shasum -a 256 | cut -d ' ' -f1)
git archive "$REF" "releases/$DIGEST" | tar -xf - -C "$JOB"
APP="$JOB/releases/$DIGEST"
python3 tools/release.py verify --release "$APP"
```

Kontrollera versionsnumret mot den release du vill installera. Denna väg använder det publicerade paketet, även om lokala appfiler har ändrats.

### B. Egen OTA-kanal

Endast för en separat kanal. Följ [avancerad installation](#egen-kanal) längst ned i guiden i stället för A.

## 4. Installera via USB

Kontrollera serieporten en sista gång. Endast det nya kortet ska vara anslutet. Låt GP22 vara byglad till GND.

```sh
sh tools/install.sh "$PORT" "$APP"
```

Skriptet verifierar paketet, bygger en privat USB-mapp under `build/` och kontrollerar GP22 samt att filsystemet är tomt. En tom `lib/` accepteras. Därefter kopieras katalogerna och rotfilerna med `main.py` sist. Skriptet ställer klockan och kör självtestet. USB-mappen innehåller lösenord. Radera den lokala installationskopian när du är klar med verifieringen.

Vänta på **Signature, hashes, file set and on-target compile OK** och **Selftest OK**. Vid fel, behåll bygeln och följ [felsökningen](TROUBLESHOOTING.md). Kontrollera katalogstrukturen före ett nytt försök. Om målkatalogen redan finns kan en rekursiv kopiering skapa en extra katalognivå.

## 5. Kontrollera första starten

Bryt strömmen, ta bort GP22-bygeln och anslut strömmen igen. BOOTSEL behövs inte. Kontrollera följande med kompressorn fortfarande frånkopplad.

- Displayen visar en rimlig temperatur och INA260 ger mätvärden. Kontrollera att klockan synkroniseras.
- Öppna `http://<kortets-IP>/` på samma nät. Hitta vid behov adressen i routerns DHCP-lista. Kontrollera version, aktiv plats A och körande uppgifter. En nyare signerad version kan hämtas redan efter start om automatiken är på.
- Öppna [Inställningar](SETTINGS.md) via Administration. Kontrollera temperaturgränser, 180 sekunders återstartsskydd, 3 sekunders minnesstädning och 12 timmars OTA-intervall.
- Följ [testprotokollet](HARDWARE.md) innan du ansluter någon last. Ett godkänt självtest ersätter inte prov av utgångarna.

Vid normal drift läser du status via `/status.json` och loggar via `/settings#loggar`. USB behövs för service av rotfiler och firmware. Se [publicering av framtida versioner](RELEASE.md) och [säkerhetsmodellen](SECURITY.md).

<a id="egen-kanal"></a>

## B. Avancerat – fristående installation med egen nyckel

Använd en separat projektkopia utan befintliga `keys/release.pem` eller `device/trust.py`. Ange din egen publika OTA-kanal i `device/config.py`. För lokal drift utan kanal, sätt `AUTO_OTA = False` i `app/app_config.py` före bygget och undvik manuell OTA. Versionsnummer 1 är här det första numret i din egen kanal och innehåller hela den aktuella koden.

```sh
test ! -e device/trust.py && test ! -e keys/release.pem && python3 tools/release.py keygen --private keys/release.pem --trust device/trust.py
APP="$JOB/app"
python3 tools/release.py build --version 1 --output "$APP" --private keys/release.pem
python3 tools/release.py verify --release "$APP"
```

Säkerhetskopiera nyckelparet krypterat. Den privata nyckeln ska aldrig kopieras till kortet eller GitHub. Gå sedan till [steg 4](#4-installera-via-usb).
