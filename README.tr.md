<img src="docs/logo.svg" alt="" width="72" height="72" align="right">

# Sound Workshop (Ses Atölyesi)

**Diller:** [English](README.md) · **Türkçe** · [Deutsch](README.de.md)

Oyun sesleri için, seçtiğin yapay zekâ asistanıyla çalışan bir macOS atölyesi.
Sesi sen anlatırsın; asistanın onu küçük bir JSON tarifi olarak tasarlar; yerel
bir sentez motoru bir saniyeden kısa sürede WAV'a çevirir; sen dinler, ayarlar
ve oyununa aktarırsın.

Hiçbir yerde yapay zekâ ses modeli çalışmaz: indirilecek model, ekran kartı ya
da bilgisayarı donduran bir şey yoktur. Karşılığında sesler sentezdir; retro,
arcade ve stilize oyunlara yakışır, gerçek kaydın yerini tutmaz.

![Sound Workshop penceresi: solda istekler, ortada kütüphane, sağda dalga formu ve katmanlar](docs/screenshot.png)

## Neler yapar

- **Efekt** — arayüz sesleri, toplama, zıplama, vuruş, patlama, adım, kapı,
  makine uğultusu, ambiyans döngüsü.
- **Fiziksel modeller** — çarpılan ahşap, metal, cam ve taş (modal sentez),
  çekilen tel (Karplus-Strong) ve çakıl, yağmur, ateş, döküntü için tanecik
  bulutları; gerçek nesneler sentezleyici gibi duyulmaz.
- **Müzik** — notalı kanallar ve davul desenleriyle kısa döngüler ve jingle'lar.
- **Seslendirme** — replikleri Mac'in yerleşik sesleriyle okur; karakterleri
  perde ve efektle (telsiz, telefon, robot, canavar, mağara) ayırır.
- **Ses geçişi** — asistanın oyununu okur, ses gereken anları listeler ve
  hepsini üretir.
- **Düzenleme** — perde, uzunluk, seviye ve yankı kaydırıcılarda; her katman
  tabloda; tarifin tamamı JSON olarak. Değişiklikler anında yeniden üretilir.
- **Aktarım** — WAV, OGG ya da MP3 olarak oyun klasörüne, `manifest.json` ile.
- **Hazır tarifler** — yapay zekâ gerektirmeyen hızlı başlangıçlar.

## Nasıl çalışır

```
sen ──► asistanın ──MCP──► tarif (JSON) ──► motor (numpy) ──► WAV ──► kütüphane
```

Sound Workshop, aynı kütüphaneyi paylaşan iki parçadır:

- MCP destekleyen her asistana ses tasarlama, üretme, düzeltme ve aktarma
  araçlarını veren bir **MCP sunucusu**;
- üretileni gördüğün, dinlediğin, ayarladığın ve aktardığın bir **masaüstü
  penceresi**.

Asistan Claude Code, Claude Desktop, Cursor, Windsurf, Gemini CLI ya da Model
Context Protocol konuşan başka bir şey olabilir. Proje belirli bir üreticiye
bağlı değildir.

Bir asistanın iyi tasarım yapması için gereken her şey sunucudan gelir, tek bir
üreticinin eklenti düzeninden değil: `recipe_reference` çalışma yöntemini,
tarif biçimlerini, bir sesi gerçek gibi duyuran kuralları ve uyarlanacak hazır
tarifleri (kapı, adım, cam, metal, ateş, yağmur…) verir. MCP aracı çağırabilen
her model aynı bilgiye ulaşır.

Tarif katmanları anlatır; her katman bir dalga ya da fiziksel model, bir zarf
ve bir filtredir:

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

## Gerekenler

- macOS (seslendirme için `say`, çalma için `afplay`, asistanın yazdığı kodu
  güvenle çalıştırmak için `sandbox-exec` kullanılır)
- Python 3.11 ya da üstü
- Sözle anlatılan sesler için MCP destekleyen bir yapay zekâ asistanı
- İsteğe bağlı: OGG ve MP3 aktarımı için `ffmpeg`

## Kurulum

```bash
git clone https://github.com/muraterennar/sound-workshop.git
cd sound-workshop
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
.venv/bin/python scripts/build_macos_app.py --install
open -a "Sound Workshop"
```

Derleme adımı bu bilgisayar için `Sound Workshop.app` oluşturur ve
`~/Applications` içine kopyalar; böylece Spotlight ve Launchpad'den açılır,
Dock'ta kendi adı ve simgesiyle görünür. (`.venv/bin/python -m sound_workshop`
ile doğrudan çalıştırmak da olur, ama macOS o zaman pencereyi "Python" diye
adlandırır.) Proje klasörünü taşırsan ya da Python'u yükseltirsen uygulamayı
yeniden derle.

## Asistanını bağlama

**Bağlantı** sekmesini aç. Bu bilgisayara göre hazırlanmış ayar bölümünü
gösterir; onu herhangi bir MCP istemcisinin ayarlarına kopyalarsın:

```json
{
  "mcpServers": {
    "sound-workshop": {
      "command": "/yol/sound-workshop/.venv/bin/python",
      "args": ["/yol/sound-workshop/mcp_server.py"]
    }
  }
}
```

Claude Code kuruluysa aynı sekme onu tek tıkla bağlar ve çalışma yöntemini
öğreten bir skill kurar. Diğer asistanlar yöntemi sunucunun kendisinden alır
(`recipe_reference("workflow")`).

Sonra kendi cümlelerinle iste:

- "Bozuk para toplama sesi yap: iki yükselen nota, 8-bit."
- "Küçük bir odada gıcırdayarak açılan ahşap kapı."
- "Adım seslerini daha tok yap ve dört çekim ver."
- "Oyunumu oku ve eksik seslerini yap."

## Pencereden istek gönderme

Soldaki her sekme aynı şekilde çalışır: ne istediğini anlat, istersen
seçeneklerle daralt ve **Asistana gönder**'e bas.

| Sekme | Ne anlatırsın | Asistan olmadan |
|---|---|---|
| **Efekt** | bir ses efekti; kategori, stil, tür, uzunluk ve çekim sayısı ipucudur | **Hazır tarif** seçeneklerden bir başlangıç üretir |
| **Müzik** | bir döngü ya da jingle; ruh hali, stil, uzunluk ve tempo ipucudur | **Hazır tarif** küçük bir otomatik ezgi üretir |
| **Seslendirme** | yazılıp seslendirilecek bir sahne ya da repliklerin kendisi | **Repliklerimi aynen oku** |
| **Oyun** | oyununun klasörünü göster: asistan kodu okur ve eksik sesleri üretir | — |

MCP sunucuları asistana kendiliğinden mesaj gönderemediği için, sekmelerin
altından isteğin asistanına nasıl ulaşacağını seçersin:

- **Dinleyen asistan alır.** Asistanına bir kez "Sound Workshop isteklerini
  dinle" de. `wait_for_request` ile bekler, gönderdiğin her isteği işler ve
  sonucu bildirir. Her asistanla çalışır.
- **Asistanı şimdi çalıştır.** Pencere her istek için bir komut satırı asistanı
  başlatır: kuruluysa Claude Code, ya da senin yazdığın komut
  (`my-agent --prompt {prompt}`).

Alttaki liste bekleyen, süren ve biten istekleri gösterir. Açık olan bir sesi
değiştirmek için değişikliği sesin altındaki kutuya yaz.

## Sesler

Her repliği, o replikte adı geçen ses okur. Üç tür ses yan yana çalışır:

- **macOS sesleri** yerleşiktir. Standart olanlar robotik duyulur; daha iyileri
  Sistem Ayarları > Erişilebilirlik > Sesli İçerik > Sistem Sesi > Sesleri Yönet
  altından ücretsiz indirilir ve Sound Workshop onları listenin başına alır.
- **Ses modelleri** çok daha doğal okur. Seslendirme sekmesinde **Ses ekle ya da
  yönet**'i seç: isteğe bağlı [Piper](https://github.com/OHF-Voice/piper1-gpl)
  motorunu kurar (ücretsiz, GPL, yaklaşık 135 MB, sıradan bir Mac'te replik
  başına bir saniye kadar) ve onun seslerini `voices/` klasörüne indirir. Kendi
  Piper sesini de oraya koyabilirsin: `ad.onnx` ve yanında `ad.onnx.json`.
- **Başka herhangi bir konuşma programı** da ses olabilir. `voices/` içine bir
  `ad.voice.json` koy: `{"locale": "tr_TR", "command": "my-tts --text {text} --out {out}"}`.
  Komut `{out}` yoluna bir WAV dosyası yazmalıdır; `{rate}` de kullanılabilir.

### Dış konuşma servisleri ve programları

Sound Workshop dışında çalışan bir konuşma modeli — Chatterbox ya da Qwen3-TTS
gibi yerel bir sunucu ya da kendi betiğin — bir sağlayıcı olur. Sesler
penceresinde **Konuşma servisi ayarları**'nı seç ya da projenin yanında
`tts_providers.json` oluştur (`tts_providers.example.json` dosyasını kopyala;
`SOUND_WORKSHOP_TTS` başka bir yerdeki dosyayı gösterir). Biçim ve örnekler
[İngilizce README](README.md#external-speech-services-and-programs)'dedir.

- Sesleri Seslendirme sekmesinde ve `list_voices` içinde `servis:ses` adıyla görünür.
- macOS sesleri varsayılan olarak kalır; bir replik başka bir ses adı vermedikçe
  hiçbir şey değişmez.
- `"fallback": true` ise servisi çalışmayan replik sistem sesiyle okunur ve bir
  not bunu söyler; `false` ise hata verir.
- **HTTP sözleşmesi:** her replik için `text`, `voice`, `language`, `rate`,
  `emotion`, `intensity`, `reference_audio` alanlarını içeren bir JSON `POST`
  gönderilir; servis `200` ile ya WAV dosyasını ya da `{"audio_base64": "..."}`
  döndürür.
- **Dışarıda üretilmiş ses:** başka bir araçtan çıkan WAV, kütüphane listesinin
  üstündeki **WAV içe aktar** ya da `import_voice_take` aracıyla kütüphaneye
  girer; çalınır ve diğerleriyle birlikte aktarılır, yeniden üretilmez.
- **Lisans ve filigran:** bir modelin lisansı ürettiği sesi de bağlar. Bazı açık
  modeller ve sesler ticari kullanımı yasaklar, bazıları (örneğin Chatterbox)
  ürettiği her sese duyulmayan bir filigran gömer. Yayınlamadan önce modelin,
  sesin ve referans klibin şartlarını kontrol et.

### Duygu

Her repliğin bir `emotion` alanı (neutral, calm, happy, excited, sad, angry,
scared, tired, whisper) ve 0 ile 1 arasında bir `intensity` değeri vardır. Hızı,
perdeyi, seviyeyi, replikten sonraki duraklamayı ve sesin rengini değiştirir:
fısıltıda nefes, korkuda titreme, öfkede bastırılmış bir sertlik, hüzünde daha
mat bir ton. Asistanın bunu replik replik ayarlar; replikleri kendin yazarken
konuşandan sonra yaz — `Kasiyer (kızgın): Kapatıyoruz.` — ya da sahne için
bir tane seç.

Bu söyleyiştir, oyunculuk değildir: hafif bir motor ağlayamaz ya da gülemez.
Bunun için duyguyu canlandıran bir konuşma modeli tak. Bir `.voice.json` komutu
`{emotion}` ve `{intensity}` alanlarını, ayrıca `{reference}` alanını
kullanabilir; bu, `voices/<ses>/<duygu>.wav` yoluna koyduysan sesin o duygudaki
kısa bir klibinin yoludur (yoksa `neutral.wav`). `{emotion}` alan bir motor
duyguyu kendisi canlandırır; üstüne bir şey eklenmez. Yalnızca kendi sesini ya
da kullanmak için açık izin aldığın bir sesi klonla.

Her sesin kendi lisansı vardır. İndirilebilir seslerin bazıları ticari kullanıma
izin vermez (örneğin Türkçe `tr_TR-dfki-medium` CC BY-NC-SA lisanslıdır); satacağın
bir oyunda kullanmadan önce sesin kartını oku, pencere bağlantısını gösterir.
Bir sesin perdesini değiştirmek doğal rezonanslarını korur; böylece tek bir ses,
yavaşlatılmış bant gibi duyulmadan erkek, kadın ya da çocuk olabilir.

## Araçlar

| Araç | Ne yapar |
|---|---|
| `recipe_reference` | Çalışma yöntemi, tarif biçimleri ve hazır tarif kitaplığı |
| `make_sound` | Efekt, ambiyans döngüsü ya da müzik üretir |
| `make_voice` | Replikleri okur |
| `make_sound_from_code` | Tarifin yetmediği sesi Python koduyla üretir |
| `update_sound` | Var olan sesi yerinde yeniden üretir |
| `list_sounds`, `get_sound` | Kütüphanede arar, tarifi getirir |
| `list_voices` | Kurulu konuşma seslerini listeler |
| `play_sound`, `stop_playback` | Hoparlörden çalar, durdurur |
| `export_sounds` | Oyun klasörüne kopyalar, manifest yazar |
| `delete_sound` | Kütüphaneden siler |
| `wait_for_request`, `list_requests`, `finish_request` | Pencereden gönderilen istekleri işler |
| `open_app` | Masaüstü penceresini açar |

Ses üreten her araç sayısal bir özet döndürür — uzunluk, atak, parlaklık,
frekans bandı başına enerji, sesin ne kadar tonlu ya da gürültülü olduğu,
zaman içindeki seviye ve kesik bitiş gibi uyarılar — çünkü asistan ürettiğini
duyamaz ve işini sayılarla kontrol etmek zorundadır.

## Diller

Arayüz İngilizce, Türkçe ve Almanca; sol alttan seçilir. İlk açılışta sistem
dilini izler. Bu belge de üç dilde var:
[English](README.md) · **Türkçe** · [Deutsch](README.de.md).
Yeni bir dil eklemek için [Katkı](#katkı) bölümüne bak.

## Ses kalitesi, açıkça

Sesler osilatörlerden, gürültüden ve üç fiziksel modelden kurulur. Bu
ücretsizdir, anında olur, tamamen senindir ve çok şeyi karşılar: arayüz ve
arcade sesleri, ahşaba, metale ve cama vuruşlar, adımlar, yağmur, ateş,
uğultular, basit müzik. Kalabalık bir sokağın saha kaydının ya da bir insan
çığlığının yerini tutmaz; onlar için hâlâ kayıt ya da yapay zekâyla üretilmiş
ses gerekir.

## Sınırlar

- Yalnızca macOS.
- Sesler sentezdir, tek kanallıdır (mono), 44,1 kHz.
- Seslendirme söyleyiştir, oyunculuk değildir: duygular hızı, perdeyi ve rengi
  değiştirir ama hafif bir motor gülmez ya da ağlamaz.
- Asistan sonucu dinleyemez; son karar senin kulağındır.

## Katkı

```bash
.venv/bin/python -m pytest                 # testler
.venv/bin/python scripts/mcp_smoke.py      # her MCP aracını gerçek istemciyle dener
.venv/bin/python scripts/ui_snapshot.py    # her durumun ekran görüntüsü (ekle: <klasör> tr)
.venv/bin/python scripts/i18n_keys.py      # çeviri kapsamı
```

| Yol | İçerik |
|---|---|
| `sound_workshop/engine.py` | Tarif → ses (efekt ve müzik) |
| `sound_workshop/voice.py` | Seslendirme |
| `sound_workshop/reference.py` | Asistanlara sunulan tarif biçimleri ve çalışma yöntemi |
| `sound_workshop/mcp_server.py` | MCP sunucusu |
| `sound_workshop/inbox.py`, `runner.py` | Pencereden gönderilen istekler |
| `sound_workshop/presets.py` | Yapay zekâ gerektirmeyen üreticiler |
| `sound_workshop/freecode.py` | Asistanın yazdığı kod için kum havuzu |
| `sound_workshop/library.py` | Kütüphane ve aktarım |
| `sound_workshop/app.py`, `theme.py` | Pencere ve görünümü |
| `sound_workshop/i18n.py`, `locales/` | Çeviriler |
| `skills/sound-workshop/` | Claude Code için skill |
| `.claude/skills/` | Bu projeyi Claude Code ile geliştirirken kullanılan skill'ler |

**Metin eklemek ya da değiştirmek:** kodda `tr("English text")` yaz,
`scripts/i18n_keys.py --update` çalıştır, sonra
`sound_workshop/locales/tr.json` ve `de.json` içindeki yeni boş değerleri
doldur. **Dil eklemek:** bir kataloğu `<kod>.json` olarak kopyala, çevir ve
kodu `i18n.py` içindeki `LANGUAGES`'a ekle. Çevrilmemiş bir metin kaldıkça bir
test başarısız olur.

Seslerin `library/` klasöründedir ve depoya girmez; başka bir yerde tutmak için
`SOUND_WORKSHOP_LIBRARY` ortam değişkenini ayarla.

Sürüm geçmişi: [CHANGELOG.md](CHANGELOG.md)

## Teşekkür

Fiziksel modeller standart tekniklerdir: ideal serbest çubuğun kısmi ses
oranlarıyla modal sentez, Karplus-Strong tel modeli ve tanecikli gürültü. Ses
tasarımı bilgisini kod asistanlarına sunma fikri,
[sfxwright](https://github.com/m4bwav/sfxwright) gibi topluluk skill'lerine bir
şey borçludur; onlardan kod ya da metin alınmamıştır.

## Lisans

[MIT](LICENSE)
