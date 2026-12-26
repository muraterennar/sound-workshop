# Ses Atölyesi

Oyunlar için ses efekti, müzik ve seslendirme üreten bir macOS masaüstü aracı.
Ne istediğini yazarsın; Claude sesi tasarlar, küçük bir sentez motoru onu senin
bilgisayarında saniyeler içinde üretir ve uygulamanın içinde dinlersin.

Yapay zekâ ses modeli çalıştırmaz: ekran kartı gerekmez, model indirilmez,
bilgisayar donmaz. Karşılığında sesler sentezdir; retro, arcade ve stilize
oyunlara yakışır, gerçek kayıt gibi doğal ses beklenmemelidir.

![Ses Atölyesi penceresi: solda istek, ortada kütüphane, sağda dalga formu ve katmanlar](docs/ekran.png)

*English:* a macOS desktop tool and MCP server for game audio. You describe a
sound, Claude writes a JSON synth recipe, and a local numpy engine renders it to
WAV in under a second — no AI audio model involved. The interface is in Turkish;
the MCP tools and the bundled skill are in English.

## Neler yapar

- **Efekt:** arayüz sesleri, toplama, zıplama, vuruş, patlama, adım, kapı,
  makine uğultusu, ambiyans döngüsü.
- **Müzik:** notalı kanallar ve davul desenleriyle kısa döngüler ve jingle'lar.
- **Seslendirme:** replikleri macOS'un yerleşik sesleriyle okur; karakterleri
  perde ve efektle (telsiz, telefon, robot, canavar, mağara) ayırır.
- **Proje ses geçişi:** oyun projeni okur, ses gereken anları listeler ve hepsini
  üretir.
- **Düzenleme:** perde, uzunluk, seviye ve yankıyı kaydırıcıyla; katmanları
  tabloyla Claude'a sormadan değiştirirsin. Olmadıysa düzeltmeyi yazıp geri
  yollarsın.
- **Aktarım:** seçtiklerini WAV, OGG ya da MP3 olarak oyun klasörüne kopyalar ve
  yanına `manifest.json` yazar.
- **MCP:** aynı motoru başka Claude oturumlarına açar; herhangi bir projede
  "zıplama sesi yap" demen yeterli olur.

## Gerekenler

- macOS (seslendirme için `say`, çalma için `afplay`, serbest mod için
  `sandbox-exec` kullanılır)
- Python 3.11 ya da üstü
- [Claude Code](https://claude.com/claude-code), giriş yapılmış (`claude` komutu)
- İsteğe bağlı: OGG ve MP3 aktarımı için `ffmpeg`

## Kurulum

```bash
git clone https://github.com/muraterennar/ses-atolyesi.git
cd ses-atolyesi
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
.venv/bin/python -m ses_atolyesi
```

Sonraki açılışlarda `Ses Atölyesi.command` dosyasına çift tıklaman yeterli.

## Kullanım

1. Soldaki sekmeden türü seç, seçenekleri işaretle, sesi anlat ve
   **Claude'a gönder**'e bas (⌘↩).
2. Ses kütüphaneye düşer ve çalar. Ekrana tıklamak ya da Boşluk tuşu çalar ve
   durdurur.
3. Sağda kaydırıcılarla ve katman tablosuyla değiştir; her değişiklik anında
   yeniden üretilir.
4. Olmadıysa alttaki kutuya düzeltmeyi yaz ("daha tok olsun") ve
   **Claude düzeltsin**'e bas. Eski sürüm de kütüphanede kalır.
5. Beğendiklerini seçip **Seçilenleri oyuna aktar**'a bas.

Sesi anlatırken malzeme, eylem ve mekânı söylemek en iyi sonucu verir:
"metal kasa çekmecesi açılıyor, küçük dükkân, kısa çınlama".

## Başka Claude oturumlarından kullanma (MCP)

Uygulamada **MCP** sekmesini aç ve **Claude Code'a bağla**'ya bas. Bu, sunucuyu
bütün projelerin için kaydeder ve `ses-atolyesi` skill'ini `~/.claude/skills/`
içine kurar. Aynı sekmede elle bağlama komutu ve Claude Desktop, Cursor gibi
istemciler için ayar bölümü de vardır.

Sonra yeni bir Claude Code oturumunda ne istediğini yaz. O oturumdaki Claude
tarifi kendisi yazar ve şu araçları kullanır:

| Araç | Ne yapar |
|---|---|
| `recipe_reference` | Tarif biçimini okur |
| `make_sound` | Efekt, ambiyans döngüsü ya da müzik üretir |
| `make_voice` | Replikleri okur |
| `make_sound_from_code` | Tarifin yetmediği sesi Python koduyla üretir |
| `update_sound` | Var olan sesi yerinde yeniden üretir |
| `list_sounds`, `get_sound` | Kütüphanede arar, tarifi getirir |
| `list_voices` | Kurulu konuşma seslerini listeler |
| `play_sound`, `stop_playback` | Hoparlörden çalar, durdurur |
| `export_sounds` | Oyun klasörüne kopyalar, manifest yazar |
| `delete_sound` | Kütüphaneden siler |
| `open_app` | Masaüstü penceresini açar |

Kütüphane ortaktır: başka oturumda üretilen ses, açık olan uygulamada birkaç
saniye içinde listeye düşer.

## Nasıl çalışır

```
istek ──► Claude ──► tarif (JSON) ──► motor (numpy) ──► WAV ──► kütüphane
```

Tarif, sesin katmanlarını anlatır: her katman bir dalga (sinüs, kare, testere,
üçgen, gürültü), bir zarf ve bir filtredir. Örnek:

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

Tarifin tamamı uygulamada görünür ve düzenlenebilir; ses hep aynı tariften aynı
şekilde üretilir. Biçimin tam tanımı `ses_atolyesi/prompts.py` içindedir.

Tarifin yetmediği sesler için **Serbest mod** vardır: Claude o ses için Python
kodu yazar, kod ağ erişimi olmayan ve dışarıya dosya yazamayan bir kum havuzunda
çalışır.

## Sınırlar

- Yalnızca macOS'ta çalışır.
- Sesler sentezdir ve tek kanallıdır (mono, 44,1 kHz).
- Seslendirme macOS'un yerleşik sesleridir; anlaşılır ama oyunculuk yoktur.
  Türkçe için genellikle tek ses (Yelda) kuruludur.
- Arayüz Türkçedir.
- Claude sesleri dinleyemez; sayısal özetle kontrol eder, son karar senin kulağındır.

## Soundbox / Mirli skill'leri (isteğe bağlı)

`~/.claude/skills/` içinde `soundbox-sfx`, `soundbox-sound-pass` ve
`soundbox-voice-story` skill'leri kuruluysa, uygulama onların ses tarifi yazma,
süre seçme ve replik düzeni kurallarını her istekte Claude'a iletir. Kurulu
değillerse uygulama kendi kurallarıyla çalışır. Mirli sunucusu hiçbir durumda
kullanılmaz.

## Geliştirme

```bash
.venv/bin/python -m pytest                 # testler
.venv/bin/python scripts/mcp_smoke.py      # MCP araçlarını gerçek istemciyle dene
.venv/bin/python scripts/ui_snapshot.py    # arayüzün ekran görüntülerini al
```

| Dosya | İçerik |
|---|---|
| `ses_atolyesi/engine.py` | Tarif → ses (efekt ve müzik) |
| `ses_atolyesi/voice.py` | Seslendirme |
| `ses_atolyesi/prompts.py` | Claude talimatları, tarif biçimi, şemalar |
| `ses_atolyesi/claude_bridge.py` | `claude -p` çağrısı |
| `ses_atolyesi/freecode.py` | Serbest mod kum havuzu |
| `ses_atolyesi/library.py` | Kütüphane ve oyuna aktarım |
| `ses_atolyesi/mcp_server.py` | MCP sunucusu |
| `ses_atolyesi/app.py`, `theme.py` | Arayüz ve görünüm |
| `skills/ses-atolyesi/` | Başka oturumlar için skill |
| `.claude/skills/` | Bu projeyi Claude Code ile geliştirirken kullanılan skill'ler |

Kütüphane `library/` klasöründedir ve depoya girmez; `SES_ATOLYESI_LIBRARY`
ortam değişkeniyle başka bir yere alınabilir.

Sürüm geçmişi: [CHANGELOG.md](CHANGELOG.md)

## Lisans

[MIT](LICENSE)
