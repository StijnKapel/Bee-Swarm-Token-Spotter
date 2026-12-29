# Hoe het werkt

## Bestanden

| Bestand | Inhoud |
| --- | --- |
| `token_link.py` | De app: schermopname, modellen, zoeklus, foto en opname |
| `volgen.py` | Vakjes op bewegende tokens houden. Gebruikt niets van Windows, dus los te testen |
| `venster.py` | Uiterlijk van het venster en de vakjes |
| `soorten.py`, `drops.json` | Namen, kleuren en de volgorde van de soorten in het drop-model |
| `systeem.py` | Systeemcheck bij het opstarten |
| `meet.py`, `meet.bat` | Meet de snelheid per onderdeel en schrijft `meting.txt` |

## Herkennen

1. `token_model.onnx` zoekt ruim in het hele beeld, verkleind naar 720 beeldlijnen. Kanaal 0-2 is Token Link, kanaal 3-5 is het lichtblauwe muntje dat Baby Love en alle drops delen.
2. Elke plek wordt op volle scherpte uitgesneden (64x64) en nagekeken. `check_model.onnx` beslist of het een Token Link is, `drop_model.onnx` zegt welk plaatje op het muntje staat.

Bij het opstarten kiest `best_device()` het snelste apparaat. Dat is nodig omdat Windows een programma op de achtergrond soms op de trage ingebouwde grafische chip zet.

## Volgen

- `Field` meet met optical flow hoe het veld verschoof (een homografie). Alle vakjes schuiven mee.
- Zoeken loopt ernaast. De uitslag hoort bij een ouder beeld en wordt eerst meegeschoven (`since_scan`).
- `weigh` telt bewijs per vakje op. Een muntje dat vaak herkend is mag even dwars staan; een toevalstreffer verdwijnt meteen.
- Tekent het spel geen nieuw beeld, dan slaat `Field.repeat` dat over. Anders lijkt de snelheid even nul en daarna dubbel, en gaan vakjes schokken.
- `pace` haalt de snelheid uit de laatste 60 ms, `Glide` laat het getekende vakje naar zijn plek glijden en `LEAD` tekent het iets vooruit tegen de vertraging van het scherm.
- `steady` geeft elk vakje een vaste grootte. Muntjes draaien, dus de breedte van het model verandert steeds.

## Hoe goed het werkt

Gemeten met een proefversie van de modellen, op stukken van een opname waar die niet mee getraind was. De modellen in deze repository zijn daarna met de hele opname getraind:

| | Resultaat |
| --- | --- |
| Echte Token Link herkend, per blik | 98% |
| Haste aangezien voor Token Link, per blik | 4% |
| Drop de juiste naam gegeven, per blik | 91% |

Dit is één opname op 2560x1440. De drops daarin waren vooral gewone soorten, zoals Treat en Strawberry.

## Lessen

- `mss` levert BGRA. Zet dat echt om naar BGR: een view `[:, :, :3]` laat OpenCV bij elke uitsnede het hele scherm kopiëren.
- Zichtbaar zijn voor schermopnames en tegelijk zoeken kan niet, want dan ziet de app zijn eigen vakjes.
- De controle heeft veel gewone tegenvoorbeelden nodig. Met alleen moeilijke fouten werd hij slechter.
- Zet een PyTorch-model na `torch.onnx.export` weer op `eval()` voordat je meet.

## Trainingsgegevens

De trainingsbeelden en trainingsscripts staan niet in deze repository. Het zijn uitsneden van eigen spelbeelden, ruim 125 MB, met plaatjes uit het spel erin.
