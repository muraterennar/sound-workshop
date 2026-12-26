# Ses Atölyesi

Oyun sesi aracı: Claude bir ses **tarifi** (JSON) yazar, `ses_atolyesi/engine.py`
onu WAV'a çevirir. İki giriş kapısı var: masaüstü uygulaması (`app.py`, tarifi
`claude -p` yazar) ve MCP sunucusu (`mcp_server.py`, tarifi bağlanan oturumdaki
Claude yazar). İkisi aynı motoru ve aynı kütüphaneyi (`library/`, git dışı) kullanır.

## Komutlar

    .venv/bin/python -m pytest                 # testler
    .venv/bin/python -m ses_atolyesi           # uygulama
    .venv/bin/python scripts/mcp_smoke.py      # MCP araçlarını gerçek istemciyle dene
    .venv/bin/python scripts/ui_snapshot.py    # arayüzün ekran görüntülerini al

## Kurallar

- Yalnızca macOS: `say`, `afplay` ve `sandbox-exec` kullanılır.
- Yapay zekâ ses modeli eklenmez; aracın var olma nedeni hafif ve anında olması.
- Tarif biçimi üç yerde birlikte değişir: motor, `prompts.py` içindeki başvuru
  metni, JSON şeması. Ayrıntı: `extend-sound-engine` skill'i.
- Arayüz metinleri Türkçe; Claude'a giden talimatlar ve araç açıklamaları İngilizce.
- Arayüz değişikliği ekran görüntüsüne bakılmadan bitmiş sayılmaz (`check-ui`).
- `library/` kullanıcının kendi sesleridir: depoya girmez, testler ve denemeler
  geçici bir kütüphane kullanır (`SES_ATOLYESI_LIBRARY`).

## Skill'ler

Geliştirme için `.claude/skills/`: `extend-sound-engine`, `add-mcp-tool`,
`check-ui`, `release`. Kullanıcıya dönük skill `skills/ses-atolyesi/` altındadır
ve uygulamanın MCP sekmesinden `~/.claude/skills/` içine kurulur.
