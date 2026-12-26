# Sound Workshop (Ses Atölyesi)

[English](README.md) · **Türkçe** · [Deutsch](README.de.md)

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

## Gerekenler

- macOS (`say`, `afplay` ve `sandbox-exec` kullanılır)
- Python 3.11 ya da üstü
- Sözle anlatılan sesler için MCP destekleyen bir yapay zekâ asistanı
- İsteğe bağlı: OGG ve MP3 aktarımı için `ffmpeg`

## Kurulum

```bash
git clone https://github.com/muraterennar/sound-workshop.git
cd sound-workshop
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
.venv/bin/python -m sound_workshop
```

Sonraki açılışlarda `Sound Workshop.command` dosyasına çift tıklaman yeterli.

## Asistanını bağlama

**Bağlantı** sekmesini aç. Bu bilgisayara göre hazırlanmış ayar bölümünü
gösterir; onu herhangi bir MCP istemcisinin ayarlarına kopyalarsın. Claude Code
kuruluysa aynı sekme onu tek tıkla bağlar ve çalışma yöntemini öğreten bir skill
kurar. Diğer asistanlar yöntemi sunucunun kendisinden alır
(`recipe_reference("workflow")`).

Sonra kendi cümlelerinle iste:

- "Bozuk para toplama sesi yap: iki yükselen nota, 8-bit."
- "Küçük bir odada gıcırdayarak açılan ahşap kapı."
- "Adım seslerini daha tok yap ve dört çekim ver."
- "Oyunumu oku ve eksik seslerini yap."

## Pencereden istek gönderme

İsteği pencerenin **Sor** sekmesinden de yazabilirsin. MCP sunucuları asistana
kendiliğinden mesaj gönderemediği için istek iki yoldan biriyle ulaşır:

- **Dinleyen asistan alır.** Asistanına bir kez "Sound Workshop isteklerini
  dinle" de. `wait_for_request` ile bekler, gönderdiğin her isteği işler ve sonucu
  bildirir. Her asistanla çalışır.
- **Asistanı şimdi çalıştır.** Pencere o istek için bir komut satırı asistanı
  başlatır: kuruluysa Claude Code, ya da senin yazdığın komut
  (`my-agent --prompt {prompt}`).

## Diller

Arayüz İngilizce, Türkçe ve Almanca; sol alttan seçilir. İlk açılışta sistem
dilini izler.

## Sınırlar

- Yalnızca macOS.
- Sesler sentezdir, tek kanallıdır (mono), 44,1 kHz.
- Seslendirme Mac'in yerleşik sesleridir: anlaşılır ama oyunculuk yoktur.
- Asistan sonucu dinleyemez; son karar senin kulağındır.

Araç listesi, geliştirme ve çeviri ekleme için [İngilizce README](README.md)'ye bak.

## Lisans

[MIT](LICENSE)
