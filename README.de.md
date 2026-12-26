<img src="docs/logo.svg" alt="" width="72" height="72" align="right">

# Sound Workshop (Klangwerkstatt)

**Sprachen:** [English](README.md) · [Türkçe](README.tr.md) · **Deutsch**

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
- **Physikalische Modelle** — angeschlagenes Holz, Metall, Glas und Stein
  (Modalsynthese), gezupfte Saiten (Karplus-Strong) und Grain-Wolken für Kies,
  Regen, Feuer und Trümmer, damit echte Objekte nicht nach Synthesizer klingen.
- **Musik** — kurze Schleifen und Jingles aus Notenspuren und Drum-Mustern.
- **Sprache** — liest Zeilen mit den eingebauten Mac-Stimmen und unterscheidet
  Figuren durch Tonhöhe und Effekte (Funk, Telefon, Roboter, Monster, Höhle).
- **Sound-Durchgang** — dein Assistent liest dein Spiel, listet die Momente auf,
  die einen Sound brauchen, und erstellt sie alle.
- **Bearbeiten** — Tonhöhe, Länge, Pegel und Hall per Regler; jede Ebene in
  einer Tabelle; das ganze Rezept als JSON. Änderungen werden sofort neu
  gerendert.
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

Alles, was ein Assistent für gutes Sounddesign braucht, kommt vom Server und
nicht aus dem Plugin-System eines einzelnen Anbieters: `recipe_reference`
liefert die Arbeitsweise, die Rezeptformate, die Regeln, die einen Sound echt
wirken lassen, und ein Kochbuch vollständiger Rezepte (Türen, Schritte, Glas,
Metall, Feuer, Regen …) zum Anpassen. Jedes Modell, das MCP-Werkzeuge aufrufen
kann, erhält dasselbe Wissen.

Ein Rezept beschreibt Ebenen — jeweils eine Wellenform oder ein physikalisches
Modell, eine Hüllkurve und einen Filter:

```json
{
  "name": "coin_pickup",
  "kind": "one-shot",
  "layers": [
    {"wave": "square", "freq": 988, "duration": 0.08, "decay": 0.05, "sustain": 0.5},
    {"wave": "square", "freq": 1319, "start": 0.07, "duration": 0.3, "decay": 0.25, "sustain": 0}
  ]
}
```

## Voraussetzungen

- macOS (nutzt `say` für Sprache, `afplay` zum Abspielen und `sandbox-exec`, um
  vom Assistenten geschriebenen Code sicher auszuführen)
- Python 3.11 oder neuer
- Ein MCP-fähiger KI-Assistent für in Worten beschriebene Sounds
- Optional: `ffmpeg` für den OGG- und MP3-Export

## Installation

```bash
git clone https://github.com/muraterennar/sound-workshop.git
cd sound-workshop
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
.venv/bin/python scripts/build_macos_app.py --install
open -a "Sound Workshop"
```

Der Build-Schritt erzeugt `Sound Workshop.app` für diesen Rechner und kopiert
sie nach `~/Applications`; so lässt sie sich über Spotlight und das Launchpad
öffnen und erscheint mit eigenem Namen und Symbol im Dock. (Ein direkter Start
mit `.venv/bin/python -m sound_workshop` funktioniert auch, aber macOS nennt
das Fenster dann „Python“.) Erstelle die App neu, wenn du den Projektordner
verschiebst oder Python aktualisierst.

## Assistenten verbinden

Öffne den Tab **Verbinden**. Er zeigt den Einstellungsblock für diesen Rechner,
den du in die Einstellungen eines beliebigen MCP-Clients kopierst:

```json
{
  "mcpServers": {
    "sound-workshop": {
      "command": "/pfad/zu/sound-workshop/.venv/bin/python",
      "args": ["/pfad/zu/sound-workshop/mcp_server.py"]
    }
  }
}
```

Ist Claude Code installiert, verbindet derselbe Tab es mit einem Klick und
installiert einen Skill, der die Arbeitsweise vermittelt. Andere Assistenten
erhalten die Arbeitsweise vom Server selbst (`recipe_reference("workflow")`).

Dann frag in eigenen Worten:

- „Mach einen Münz-Sound: zwei aufsteigende Töne, 8-Bit.“
- „Eine Holztür, die in einem kleinen Raum knarrend aufgeht.“
- „Mach die Schritte voller und gib mir vier Takes.“
- „Lies mein Spiel und erstelle die fehlenden Sounds.“

## Aus dem Fenster anfragen

Jeder Tab links funktioniert gleich: Beschreib, was du möchtest, grenze es bei
Bedarf mit den Optionen ein und drücke **An Assistenten senden**.

| Tab | Was du beschreibst | Ohne Assistenten |
|---|---|---|
| **Effekt** | einen Soundeffekt; Kategorie, Stil, Art, Länge und Takes sind Hinweise | **Schnelles Preset** erzeugt einen Ausgangspunkt aus den Optionen |
| **Musik** | eine Schleife oder einen Jingle; Stimmung, Stil, Länge und Tempo sind Hinweise | **Schnelles Preset** erzeugt eine kleine prozedurale Melodie |
| **Sprache** | eine Szene zum Schreiben und Besetzen oder die Zeilen selbst | **Meine Zeilen wie geschrieben vorlesen** |
| **Spiel** | zeig auf den Ordner deines Spiels: Der Assistent liest den Code und erstellt die fehlenden Sounds | — |

MCP-Server können einem Assistenten nichts von sich aus schicken; deshalb wählst
du unter den Tabs, wie eine Anfrage deinen Assistenten erreicht:

- **Ein wartender Assistent holt sie ab.** Sag deinem Assistenten einmal: „Warte
  auf Sound-Workshop-Anfragen“. Er wartet mit `wait_for_request`, bearbeitet
  jede Anfrage und meldet das Ergebnis. Funktioniert mit jedem Assistenten.
- **Assistenten jetzt starten.** Das Fenster startet für jede Anfrage einen
  Kommandozeilen-Assistenten: Claude Code, falls installiert, oder einen Befehl,
  den du eingibst (`my-agent --prompt {prompt}`).

Die Liste darunter zeigt, was wartet, läuft und fertig ist. Um einen geöffneten
Sound zu ändern, beschreib die Änderung im Feld darunter.

## Stimmen

Jede Zeile wird von der Stimme gelesen, die sie nennt. Drei Arten funktionieren
nebeneinander:

- **macOS-Stimmen** sind eingebaut. Die Standardstimmen klingen robotisch;
  bessere gibt es kostenlos unter Systemeinstellungen > Bedienungshilfen >
  Gesprochene Inhalte > Systemstimme > Stimmen verwalten, und Sound Workshop
  listet sie zuerst.
- **Stimmmodelle** lesen deutlich natürlicher. Wähle im Tab „Sprache“ **Stimmen
  hinzufügen oder verwalten**: Das installiert die optionale
  [Piper](https://github.com/OHF-Voice/piper1-gpl)-Engine (kostenlos, GPL, etwa
  135 MB, rund eine Sekunde pro Zeile auf einem gewöhnlichen Mac) und lädt
  Stimmen dafür nach `voices/`. Eigene Piper-Stimmen kannst du dort ablegen:
  `name.onnx` mit `name.onnx.json` daneben.
- **Jedes andere Sprachprogramm** kann eine Stimme sein. Lege eine
  `name.voice.json` in `voices/`:
  `{"locale": "tr_TR", "command": "my-tts --text {text} --out {out}"}`.
  Der Befehl muss eine WAV-Datei nach `{out}` schreiben; `{rate}` steht ebenfalls
  zur Verfügung.

### Externe Sprachdienste und -programme

Ein Sprachmodell, das außerhalb von Sound Workshop läuft — ein lokaler Server
wie Chatterbox oder Qwen3-TTS oder dein eigenes Skript —, wird zu einem Anbieter.
Wähle im Stimmen-Dialog **Einstellungen für Sprachdienste** oder lege neben dem
Projekt eine `tts_providers.json` an (kopiere `tts_providers.example.json`;
`SOUND_WORKSHOP_TTS` zeigt auf eine Datei an anderer Stelle). Format und
Beispiele stehen im
[englischen README](README.md#external-speech-services-and-programs).

- Seine Stimmen erscheinen im Tab „Sprache“ und in `list_voices` als `dienst:stimme`.
- Die macOS-Stimmen bleiben der Standard; nichts ändert sich, solange keine Zeile
  eine andere Stimme nennt.
- Mit `"fallback": true` liest die Systemstimme eine Zeile, deren Dienst nicht
  läuft, und ein Hinweis sagt das; mit `false` ist es ein Fehler.
- **HTTP-Vertrag:** Pro Zeile geht ein JSON-`POST` mit `text`, `voice`,
  `language`, `rate`, `emotion`, `intensity` und `reference_audio`; der Dienst
  antwortet mit `200` und entweder der WAV-Datei oder `{"audio_base64": "..."}`.
- **Anderswo erstelltes Audio:** Eine WAV-Datei aus einem anderen Tool kommt über
  **WAV importieren** über der Bibliotheksliste oder das Werkzeug
  `import_voice_take` in die Bibliothek; sie lässt sich abspielen und mit dem Rest
  exportieren, wird aber nicht neu gerendert.
- **Lizenzen und Wasserzeichen:** Die Lizenz eines Modells gilt auch für seine
  Ausgabe. Manche offenen Modelle und Stimmen verbieten kommerzielle Nutzung,
  manche (etwa Chatterbox) betten ein unhörbares Wasserzeichen ein. Prüfe vor der
  Veröffentlichung die Bedingungen von Modell, Stimme und Referenzclip.

### Emotion

Jede Zeile hat eine `emotion` (neutral, calm, happy, excited, sad, angry,
scared, tired, whisper) und eine `intensity` von 0 bis 1. Sie verändert Tempo,
Tonhöhe, Pegel, die Pause nach der Zeile und die Klangfarbe der Stimme: Hauch
beim Flüstern, Zittern bei Angst, eine gepresste Schärfe bei Wut, ein dumpferer
Ton bei Trauer. Dein Assistent setzt sie Zeile für Zeile; wenn du Zeilen selbst
schreibst, setz sie hinter den Sprecher — `Kassierer (wütend): Wir schließen.` —
oder wähle eine für die ganze Szene.

Das ist Vortrag, kein Schauspiel: Eine leichte Engine kann nicht weinen oder
lachen. Dafür bindest du ein Sprachmodell ein, das Emotionen spielt. Ein
`.voice.json`-Befehl darf `{emotion}` und `{intensity}` verwenden sowie
`{reference}`: den Pfad eines kurzen Clips der Stimme in dieser Emotion, falls
du einen unter `voices/<Stimme>/<Emotion>.wav` abgelegt hast (sonst
`neutral.wav`). Eine Engine, die `{emotion}` annimmt, spielt sie selbst; es wird
nichts darübergelegt. Klone nur eine Stimme, die dir gehört oder für die du eine
klare Erlaubnis hast.

Jede Stimme hat ihre eigene Lizenz. Manche ladbaren Stimmen erlauben keine
kommerzielle Nutzung (die türkische `tr_TR-dfki-medium` steht zum Beispiel unter
CC BY-NC-SA); lies die Karte einer Stimme, bevor du sie in einem Spiel
verwendest, das du verkaufst — der Dialog verlinkt sie. Eine geänderte Tonhöhe
behält die natürlichen Resonanzen der Stimme, sodass eine Stimme einen Mann,
eine Frau oder ein Kind spielen kann, ohne nach verlangsamtem Band zu klingen.

## Werkzeuge

| Werkzeug | Was es tut |
|---|---|
| `recipe_reference` | Arbeitsweise, Rezeptformate und ein Kochbuch vollständiger Rezepte |
| `make_sound` | Rendert einen Effekt, eine Ambience-Schleife oder Musik |
| `make_voice` | Liest Zeilen vor |
| `make_sound_from_code` | Rendert einen Sound aus Python, wenn ein Rezept nicht reicht |
| `update_sound` | Rendert einen vorhandenen Sound an Ort und Stelle neu |
| `list_sounds`, `get_sound` | Durchsucht die Bibliothek, holt ein Rezept |
| `list_voices` | Listet die installierten Stimmen auf |
| `play_sound`, `stop_playback` | Spielt über die Lautsprecher ab, stoppt |
| `export_sounds` | Kopiert in einen Spielordner und schreibt das Manifest |
| `delete_sound` | Entfernt einen Sound aus der Bibliothek |
| `wait_for_request`, `list_requests`, `finish_request` | Bearbeiten Anfragen aus dem Fenster |
| `open_app` | Öffnet das Desktop-Fenster |

Jedes Werkzeug, das einen Sound erzeugt, liefert eine numerische Analyse —
Länge, Attack, Helligkeit, Energie pro Frequenzband, wie tonal oder
geräuschhaft er ist, Pegelverlauf und Warnungen wie ein abgeschnittenes Ende —,
denn der Assistent kann nicht hören, was er erzeugt hat, und muss seine Arbeit
anhand von Zahlen prüfen.

## Sprachen

Die Oberfläche gibt es auf Englisch, Türkisch und Deutsch; wähle unten links.
Beim ersten Start folgt sie der Systemsprache. Dieses Dokument gibt es
ebenfalls in drei Sprachen:
[English](README.md) · [Türkçe](README.tr.md) · **Deutsch**.
Wie du eine Sprache hinzufügst, steht unter [Mitwirken](#mitwirken).

## Klangqualität, ehrlich

Sounds entstehen aus Oszillatoren, Rauschen und drei physikalischen Modellen.
Das ist kostenlos, sofort fertig, gehört ganz dir und deckt viel ab:
Oberflächen- und Arcade-Sounds, Schläge auf Holz, Metall und Glas, Schritte,
Regen, Feuer, Drones, einfache Musik. Als Feldaufnahme einer belebten Straße
oder als menschlicher Schrei geht es nicht durch; dafür brauchst du weiterhin
aufgenommenes oder KI-generiertes Audio.

## Grenzen

- Nur macOS.
- Synthetisch, mono, 44,1 kHz.
- Sprache wird vorgetragen, nicht gespielt: Emotionen ändern Tempo, Tonhöhe und
  Klangfarbe, aber eine leichte Engine lacht oder weint nicht.
- Der Assistent kann das Ergebnis nicht hören; das letzte Urteil fällt dein Ohr.

## Mitwirken

```bash
.venv/bin/python -m pytest                 # Tests
.venv/bin/python scripts/mcp_smoke.py      # jedes MCP-Werkzeug über einen echten Client
.venv/bin/python scripts/ui_snapshot.py    # Screenshots jedes Zustands (anhängen: <Ordner> de)
.venv/bin/python scripts/i18n_keys.py      # Übersetzungsabdeckung
```

| Pfad | Inhalt |
|---|---|
| `sound_workshop/engine.py` | Rezept → Audio (Effekte und Musik) |
| `sound_workshop/voice.py` | Sprache |
| `sound_workshop/reference.py` | Rezeptformate und Arbeitsweise für Assistenten |
| `sound_workshop/mcp_server.py` | Der MCP-Server |
| `sound_workshop/inbox.py`, `runner.py` | Anfragen aus dem Fenster |
| `sound_workshop/presets.py` | Generatoren ganz ohne KI |
| `sound_workshop/freecode.py` | Sandbox für vom Assistenten geschriebenen Code |
| `sound_workshop/library.py` | Bibliothek und Export |
| `sound_workshop/app.py`, `theme.py` | Das Fenster und sein Aussehen |
| `sound_workshop/i18n.py`, `locales/` | Übersetzungen |
| `skills/sound-workshop/` | Skill für Claude Code |
| `.claude/skills/` | Skills für die Entwicklung dieses Projekts mit Claude Code |

**Text hinzufügen oder ändern:** Schreib `tr("English text")` im Code, führe
`scripts/i18n_keys.py --update` aus und fülle dann die neuen leeren Werte in
`sound_workshop/locales/tr.json` und `de.json`. **Eine Sprache hinzufügen:**
Kopiere einen Katalog nach `<code>.json`, übersetze ihn und trage den Code in
`LANGUAGES` in `i18n.py` ein. Ein Test schlägt fehl, solange ein Text
unübersetzt ist.

Deine Sounds liegen in `library/`, das nicht zum Repository gehört; setze
`SOUND_WORKSHOP_LIBRARY`, um sie woanders aufzubewahren.

Versionsgeschichte: [CHANGELOG.md](CHANGELOG.md)

## Danksagung

Die physikalischen Modelle sind Standardtechniken: Modalsynthese mit den
Teiltonverhältnissen eines idealen freien Stabs, die gezupfte Saite nach
Karplus-Strong und granulares Rauschen. Die Idee, Sounddesign-Wissen für
Coding-Agenten bereitzustellen, verdankt Community-Skills wie
[sfxwright](https://github.com/m4bwav/sfxwright) einiges; Code oder Text von
dort ist hier nicht enthalten.

## Lizenz

[MIT](LICENSE)
