<!--
SPDX-FileCopyrightText: Copyright (C) 2026 Lars Lindqvist
SPDX-License-Identifier: AGPL-3.0-or-later
-->

# Inställningar

Gå till **Administration → Inställningar** eller öppna `/settings`. Använd ett betrott lokalt nät. Status och inställningar kan läsas utan inloggning. Ändringar kräver WEB_PASSWORD och en aktuell formulärversion. HTTP är okrypterat. Ladda om sidan om någon annan har sparat eller kortet har startat om.

| Inställning | Standard | Tillåtet |
|---|---|---|
| LOW stopp / start | 27 / 28 °C | −55 till 84 °C i steg om 0,1 |
| HIGH stopp / start | 26,5 / 27,5 °C | Samma intervall |
| Temperaturlarm | 29 °C | Valfritt numeriskt värde |
| Återstartsskydd | 180 s | 180–3600 s |
| Historik | 6 timmar | 1–6 hela timmar, cirka 1800 prov/timme |
| Blinkning vid full historik | Av | Av eller på |
| Webbsida | Perfect Beer Temp | 1–40 tecken |
| Bredd | 700 px | 320–1600 px |
| WiFi-kontroll | 3 s | 1–60 s |
| Tidssynkronisering | 24 h | 1–168 h |
| OTA-kontroll | 12 timmar | 1, 6, 12 eller 24 timmar |
| Manuell GC | 3 s | 2–10 s |

Här jämförs stopp och start separat. HIGH stopp ≤ LOW stopp och HIGH start ≤ LOW start. Larmet är oberoende. Välj stopp under start för respektive läge så att regleringen har hysteres. HIGH väljs fortfarande med den fysiska knappen. Temperaturgränserna gäller vid nästa mätning. Kontrollera alltid verklig kompressors minsta vilotid och tillåtna temperaturer innan den ansluts. Ägaren har verifierat 180 s mot databladet för den aktuella kompressorn.

Som standard gäller 12 timmar och 3 sekunder vid nyinstallation eller återställning till standard. Sparade intervall behålls vid OTA.

Byt historiklängd genom att spara och sedan välja **Inställningar → Avancerat → Starta om → Bekräfta omstart** när det är lämpligt. Omstart tömmer historiken i RAM. Övriga val kräver ingen omstart. Uppdatera en redan öppen statussida för att se nytt namn eller ny bredd.

## Webbpanelen

Under **Daglig statistik** anger du lösenordet för radering, väljer filens raderingslänk och bekräftar. Läsning och nedladdning kräver inget lösenord.

Under **Inställningar → Avancerat** finns ett separat lösenordsfält för OTA och omstart. Åtgärderna sparar inga ändringar i inställningsformuläret. **Starta OTA-uppdatering** köar en kontroll när WiFi, mätdata och kylstopp tillåter det. Följ resultatet under **System och uppdatering** på statussidan. HTTP 404 betyder att den efterfrågade filen saknas.

## Filer på kortet

- `device/config_hw.py` placeras som `/config_hw.py` på kortet. GP11 och GP0 måste matcha säkerhetsutgångarna i boot.py.
- `device/config.py` styr uppstart och OTA. `device/secret.py` innehåller lokala inloggningsuppgifter. `device/trust.py` innehåller verifieringsnyckeln.
- `app/app_config.py` innehåller grundvärden. `app/settings.py` hanterar validering och lagring. `app/preferences.py` visar webbformuläret.
- `/settings.json` ligger utanför appens två platser. Formatet har schema 1 och ett objekt values. Oförändrade val kräver normalt ingen skrivning. Appen läser tillbaka den temporära filen före namnbyte. Vid läsfel används i första hand `/settings.json.bak`, därefter standardvärden med äldre webbnamn och bredd om de finns. Okända schemaversioner skrivskyddas.
- Säkerhetskopiera inställningsfilerna separat före ominstallation.
- **Återställ** sparar fabriksinställningarna inklusive standardnamnet Perfect Beer Temp. Lösenord och hårdvarukonfiguration påverkas inte.

## Händelseloggar

Öppna **Inställningar → Händelseloggar** eller gå till `/settings#loggar`. Klicka på ett filnamn för att läsa det i en ny flik. Välj **Ladda ner** för att spara filen. Öppna **Radera** vid rätt fil, ange webblösenordet och bekräfta. Radering går inte att ångra. Om dagens fil tas bort kan nästa händelse skapa den igen. Läsning och nedladdning är öppna på det lokala nätet. Använd ett betrott nät eftersom HTTP är okrypterat.

Filer i `/log` är skilda från statistiken i `/data`. Systemet behåller dagens fil och de föregående 29 kalenderdagarna i svensk tid. Bara namn av typen `2026-12-26_log.txt` rensas automatiskt. Gammalt format ligger kvar. Varje ny dygnslogg har en gräns på 16 KiB. Vid mindre än 128 KiB ledig flash pausas skrivning. Upp till 24 händelser köas i RAM i väntan på tidsynkronisering eller skrivning. Händelser i kön kan förloras vid strömavbrott eller omstart.

Loggen innehåller uppstart, återställningsorsak enligt kortet, webbegärd omstart, OTA, WiFi, temperatur- och INA260-fel, övervakade uppgifter och låg minnesnivå. Lågt RAM rapporteras när en explicit GC startar under 64 KiB eller vid minnesfel. Kontrollera efterföljande rader för återhämtning.

På testkortet rapporterar även planerad omstart via webben återställningsorsaken watchdog. Läs raden före start för att skilja en webbegäran från en oväntad omstart. En watchdog-rad ensam bevisar ingen krasch.

Startkoden skriver `/log/rollback.txt` vid återgång. Tidpunkten i dygnsloggen anger när markeringen lästes.

## Avancerat

Under Avancerat kan du ändra följande värden.

| Val | Standard | Intervall |
|---|---|---|
| Temperaturmätning efter omstart | 2 s | 2–4 s |
| WiFi, maximal väntan mellan försök | 30 s | 2–120 s |
| NTP, första väntan mellan försök | 5 s | 2–300 s |
| Automatisk OTA | På | Av eller på |
| Händelseloggning | På | Av eller på |
| Lagring av dygnsloggar | 30 dagar | 1–90 dagar inklusive idag |

WiFi och NTP fördubblar väntan efter fel. NTP väntar högst 300 s. Manuell OTA är tillgänglig även med automatiken av. Avstängd loggning pausar automatisk rensning och tömmer loggkön. Startkodens rollback-markering är oberoende. Kortare lagring kan radera äldre loggar vid nästa rensning. Dygnsstatistik påverkas inte.

I `/settings.json` lagras grundval i `values` och avancerade val i `advanced`. Webbsidans namn och bredd sparas här. WiFi-uppgifter och webblösenord finns i `/secret.py`.

## OTA-intervall

Välj 1, 6, 12 eller 24 timmar. Filen lagrar intervallet i minuter. Äldre mellanvärden avrundas uppåt till närmaste val. Den automatiska kontrollen sker efter start och därefter med valt intervall när automatiken är på.

## Filsystem

På inställningssidan finns en genväg till **Filsystem**. Där ser du använd och ledig flash i KiB, total kapacitet samt aktiv app och reservversion. Spara eventuella ändringar innan du väljer **Visa kataloger och filer**, eftersom sidan laddas om. Öppna en katalog med pilen vid namnet. **Uppdatera fillistan** läser av kortet igen.

Pico 2 W har 4 096 KiB flash. **Firmwareområde** är skillnaden mellan kortmodellens kapacitet och det rapporterade filsystemets storlek. Det visar utrymmet utanför filsystemet, inklusive eventuell outnyttjad plats. Stapeln och procenttalet gäller bara filsystemet.

**Visa kataloger och filer** visar även hur filsystemets kapacitet fördelas.

- **Synliga filer** summerar alla filstorlekar en gång, inklusive båda applikationsplatserna.
- **Filsystem och block** är använt utrymme minus filstorlekarna. Här ingår bland annat metadata och ledig plats i redan tilldelade block.
- **Ledigt** är tillgängligt utrymme i filsystemet.

Om inventeringen är ofullständig eller mängden ledigt utrymme ändras under läsningen visas en uppmaning att uppdatera listan i stället för en osäker fördelning.

Listan börjar i roten `/`. I varje katalog visas underkatalogerna först och filerna sist. Rotens filer, som `boot.py` och `config.py`, ligger därför under hela katalogträdet. Filstorlekar visas i byte. Varje katalog visar summan av filerna i katalogen och dess underkataloger. Summan kan vara lägre än använt flashutrymme eftersom filsystemet också tar plats. Ett ≥ framför en summa betyder att den är ofullständig, exempelvis om en fil försvann under läsningen. Listan omfattar högst 16 katalognivåer inklusive roten. Endast en inventering körs åt gången.

Om `/pre-v1/` finns markeras den som en möjlig äldre installation. Det är ingen bedömning av om innehållet kan tas bort. Sektionen har inga åtgärder för att läsa, ladda ned, ändra eller radera filer. Namn och storlek för bland annat `secret.py` är synliga för den som kan öppna sidan. Använd ett betrott lokalt nätverk. Dygnsfiler och händelseloggar hanteras som tidigare i sina egna sektioner.
