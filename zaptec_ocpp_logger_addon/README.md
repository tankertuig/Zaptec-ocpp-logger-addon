# Zaptec OCPP Logger (Home Assistant add-on)

Deze add-on leest de OCPP-energiemeterstand, Transaction ID en optioneel actueel vermogen uit Home Assistant. Hij bewaart metingen persistent in SQLite, verdeelt energiedelta's over kwartiergrenzen en maakt CSV-maandrapporten.

## Installatie

1. Kopieer de map `zaptec_ocpp_logger` naar `/addons/local/` op Home Assistant OS.
2. In Home Assistant: **Instellingen → Add-ons → Add-on store → ⋮ → Repositories**. Voeg (indien nodig) de lokale add-on repository toe of herlaad de lokale add-ons.
3. Open de add-on, configureer de opties en start.

## Een Long-Lived Access Token maken

Home Assistant profiel → onderaan **Long-Lived Access Tokens** → Create Token. Kopieer het token direct en plak het in de `ha_token` optie.

## Entity IDs invullen

Bekijk via **Instellingen → Apparaten & diensten → OCPP → apparaat → Entiteiten** welke entities de charger heeft. Veel voorkomende namen:

- energie: `sensor.<chargepoint>_energy_active_import_register`
- transaction: `sensor.<chargepoint>_transaction_id`
- vermogen: `sensor.<chargepoint>_power_active_import`

De exacte entity_id kan afwijken. Gebruik de werkelijk getoonde entity_id's.

## CSV-uitvoer

Bestanden komen in `/share/zaptec_ocpp_reports/`:

- `zaptec_kwartier_YYYY-MM.csv`: datum, kwartier, Session ID, kWh
- `zaptec_sessies_YYYY-MM.csv`: sessie-totalen

De CSV gebruikt puntkomma's en decimale komma's en UTF-8 BOM zodat Excel in Nederland de bestanden doorgaans direct goed opent.

## Berekeningsmethode en beperkingen

- De logger vergelijkt opeenvolgende cumulatieve meterstanden.
- Een positief verschil wordt proportioneel over kwartiergrenzen verdeeld.
- Meterreset/negatief verschil wordt niet als energie geboekt, maar de nieuwe meterstand wordt baseline.
- Meetgaten langer dan 15 minuten worden niet verdeeld om onbetrouwbare interpolatie te voorkomen.
- Als een transaction-ID tussen twee meetmomenten wisselt, wordt het interval aan de actuele/laatst bekende ID toegekend. Bij een sessiewissel precies tussen metingen kan daardoor een kleine hoeveelheid energie aan de verkeerde sessie worden toegewezen. Zet daarom het OCPP meetinterval bij voorkeur op 60 seconden.
- Het kwartier waarop een sessie start/eindigt kan een gedeeltelijk kwartier bevatten.
- De database staat in `/data/zaptec_ocpp.sqlite3` en blijft behouden bij herstart/upgrades zolang de add-on data niet wordt gewist.

## OCPP configuratie Zaptec Go 2

Zaptec Go 2 ondersteunt OCPP 1.6J Native bij firmware 3.2.1.0 of hoger. Configureer de OCPP-server URL van Home Assistant, doorgaans `ws://<HA-IP>:9000` (controleer de Central System poort in de OCPP-integratie). In de Zaptec portal/app is hiervoor OCPP 1.6J-authenticatie nodig.

Zaptec configuration key:
- `MeterValueSampleInterval`: stel op 60 seconden in als de Central System dit toestaat.
- `MeterValuesSampledData`: zorg dat `Energy.Active.Import.Register` opgenomen is.
- `MeterValuesAlignedData`: laat `Energy.Active.Import.Register` aan staan als ondersteund.

**Let op:** OCPP Native kan invloed hebben op Zaptec-cloud/app-functionaliteit, load balancing en de bestaande autorisatie. Controleer vóór omschakelen of je installatie de gewenste functies behoudt.

## Eerste controle

Na starten:
1. Add-on log moet tonen: `Zaptec OCPP Logger actief`.
2. Controleer dat energie-entity een numerieke waarde in kWh heeft.
3. Start een laadsessie en controleer logs en database.
4. Rapportage wordt tijdens de maand bijgewerkt; vorige maand wordt bij de eerste dag opnieuw geëxporteerd.
