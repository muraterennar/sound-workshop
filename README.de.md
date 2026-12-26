# Sound Workshop (Klangwerkstatt)

[English](README.md) · [Türkçe](README.tr.md) · **Deutsch**

Eine macOS-Werkstatt für Spiel-Audio, gesteuert vom KI-Assistenten deiner Wahl.
Du beschreibst einen Sound; dein Assistent entwirft ihn als kleines JSON-Rezept;
eine lokale Synth-Engine rendert ihn in unter einer Sekunde als WAV; du hörst
ihn an, passt ihn an und exportierst ihn.

Nirgends läuft ein KI-Audiomodell: nichts herunterzuladen, keine GPU, nichts,
was den Rechner einfriert. Dafür sind die Sounds synthetisch — passend für
Retro-, Arcade- und stilisierte Spiele, kein Ersatz für echte Aufnahmen.

![Das Sound-Workshop-Fenster: links Anfragen, in der Mitte die Bibliothek, rechts Wellenform und Ebenen](docs/screenshot.png)

## Was es kann

- **Effekte** — Oberflächen-Sounds, Aufsammeln, Sprünge, Treffer, Explosionen,
  Schritte, Türen, Maschinenbrummen, Ambience-Schleifen.
- **Musik** — kurze Schleifen und Jingles aus Notenspuren und Drum-Mustern.
- **Sprache** — liest Zeilen mit den eingebauten Mac-Stimmen und unterscheidet
  Figuren durch Tonhöhe und Effekte (Funk, Telefon, Roboter, Monster, Höhle).
- **Sound-Durchgang** — dein Assistent liest dein Spiel, listet die Momente auf,
  die einen Sound brauchen, und erstellt sie alle.
- **Bearbeiten** — Tonhöhe, Länge, Pegel und Hall per Regler; jede Ebene in
  einer Tabelle; das ganze Rezept als JSON. Änderungen werden sofort neu gerendert.
- **Export** — WAV, OGG oder MP3 in deinen Spielordner, mit `manifest.json`.
- **Presets** — schnelle Ausgangspunkte ganz ohne KI.

## So funktioniert es

```
du ──► dein KI-Assistent ──MCP──► Rezept (JSON) ──► Engine (numpy) ──► WAV ──► Bibliothek
```

Sound Workshop besteht aus zwei Teilen mit einer gemeinsamen Bibliothek:

- einem **MCP-Server**, der jedem MCP-fähigen Assistenten die Werkzeuge zum
  Entwerfen, Rendern, Überarbeiten und Exportieren von Sounds gibt;
- einem **Desktop-Fenster**, in dem du siehst, was entstanden ist, es anhörst,
  anpasst und exportierst.

Der Assistent kann Claude Code, Claude Desktop, Cursor, Windsurf, Gemini CLI
oder etwas anderes sein, das das Model Context Protocol spricht. Das Projekt
hängt von keinem bestimmten Anbieter ab.

## Voraussetzungen

- macOS (nutzt `say`, `afplay` und `sandbox-exec`)
- Python 3.11 oder neuer
- Ein MCP-fähiger KI-Assistent für in Worten beschriebene Sounds
- Optional: `ffmpeg` für den OGG- und MP3-Export

## Installation

```bash
git clone https://github.com/muraterennar/sound-workshop.git
cd sound-workshop
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
.venv/bin/python -m sound_workshop
```

Danach genügt ein Doppelklick auf `Sound Workshop.command`.

## Assistenten verbinden

Öffne den Tab **Verbinden**. Er zeigt den Einstellungsblock für diesen Rechner,
den du in die Einstellungen eines beliebigen MCP-Clients kopierst. Ist Claude
Code installiert, verbindet derselbe Tab es mit einem Klick und installiert
einen Skill, der die Arbeitsweise vermittelt. Andere Assistenten erhalten die
Arbeitsweise vom Server selbst (`recipe_reference("workflow")`).

Dann frag in eigenen Worten:

- „Mach einen Münz-Sound: zwei aufsteigende Töne, 8-Bit.“
- „Eine Holztür, die in einem kleinen Raum knarrend aufgeht.“
- „Mach die Schritte voller und gib mir vier Takes.“
- „Lies mein Spiel und erstelle die fehlenden Sounds.“

## Aus dem Fenster anfragen

Du kannst eine Anfrage auch im Tab **Fragen** eintippen. MCP-Server können einem
Assistenten nichts von sich aus schicken, deshalb wird eine Anfrage auf einem
von zwei Wegen zugestellt:

- **Ein wartender Assistent holt sie ab.** Sag deinem Assistenten einmal: „Warte
  auf Sound-Workshop-Anfragen“. Er wartet mit `wait_for_request`, bearbeitet jede
  Anfrage und meldet das Ergebnis. Funktioniert mit jedem Assistenten.
- **Assistenten jetzt starten.** Das Fenster startet für diese eine Anfrage einen
  Kommandozeilen-Assistenten: Claude Code, falls installiert, oder einen Befehl,
  den du eingibst (`my-agent --prompt {prompt}`).

## Sprachen

Die Oberfläche gibt es auf Englisch, Türkisch und Deutsch; wähle unten links.
Beim ersten Start folgt sie der Systemsprache.

## Grenzen

- Nur macOS.
- Synthetisch, mono, 44,1 kHz.
- Sprache nutzt die eingebauten Mac-Stimmen: verständlich, nicht gespielt.
- Der Assistent kann das Ergebnis nicht hören; das letzte Urteil fällt dein Ohr.

Werkzeugliste, Entwicklung und das Hinzufügen von Übersetzungen stehen im
[englischen README](README.md).

## Lizenz

[MIT](LICENSE)
