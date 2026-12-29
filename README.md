# Token Link Finder

Een Windows-app die vakjes tekent om Token Links, Baby Love en drops in **Bee Swarm Simulator** (Roblox), zodat je ze sneller ziet. De herkenning gebeurt met kleine AI-modellen die op je eigen pc draaien.

![Het venster van de app](docs/venster.png)

De app kijkt alleen naar je scherm. Hij klikt en beweegt niets, en verstuurt geen gegevens.

## Installeren

**Zonder Python.** Download `Token_Link_Finder.zip` bij Releases, pak hem helemaal uit en dubbelklik op `Token Link Finder.bat`. Windows kan melden dat het de app niet kent, omdat hij geen handtekening van een bedrijf heeft.

**Met Python (3.10 of nieuwer).** Download deze code en dubbelklik op `start_token_link.bat`. Die installeert de benodigde pakketten en start de app. Zelf installeren kan ook:

```
py -m pip install -r requirements.txt
py token_link.py
```

Je hebt Windows 10 of 11 (64-bit) nodig. Een aparte videokaart helpt, maar hoeft niet.

## Gebruiken

1. Zet Roblox op volledig scherm op je hoofdscherm.
2. Start de app. Hij meet eerst een paar seconden hoe snel je pc is en stelt zich daarop in.
3. Klik op het grote muntje **Start**.

| Knop | Wat het doet |
| --- | --- |
| Muntjes | Kiezen wat een vakje krijgt |
| Strengheid | Naar links vindt meer, naar rechts geeft minder foute vakjes |
| F7 | Vakjes stilzetten, zodat andere programma's ze ook kunnen vastleggen |
| F8 | Foto van het spel met de vakjes erop, in de map `schermfotos` |
| F9 | Opnemen, hoogstens 3 minuten, in de map `opnames` (ongeveer 350 MB per minuut) |

Met Windows + Shift + S komen de vakjes vanzelf op je schermafdruk.

## Wat hij herkent

- Tokens: Token Link en Baby Love.
- Drops: Star Jelly, Glue, Gumdrops, Diamond Egg, Slot Swapper, Enzymes, Oil, Glitter, Red Extract, Blue Extract en Stinger.
- Ook ongeveer veertig andere drops, zoals Treat, Royal Jelly en Ticket.

Star Treat kent hij nog niet. Die krijgt het label "Onbekende drop".

De app maakt soms fouten. Haste lijkt op Token Link als je hem schuin ziet, en de meeste zeldzame drops zijn vooral geleerd met nagetekende muntjes en nauwelijks in het echt getest.

## Meer weten

[docs/ONTWIKKELING.md](docs/ONTWIKKELING.md) legt uit hoe de herkenning en het volgen werken.

## Rechten

Dit is een project van een speler en hoort niet bij Roblox of de maker van Bee Swarm Simulator. Het lettertype Fredoka valt onder de SIL Open Font License, zie [Fredoka-LICENSE.txt](Fredoka-LICENSE.txt).
