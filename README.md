# American Logging Forests – otomatik karusel

Günde iki kez, ormancılık ve kereste tarihinden bir konu seçer, Wikipedia makalesinden
6–8 kartlık bir karusel yazar, kamu malı arşiv fotoğraflarıyla kartları çizer ve
Facebook sayfası ile Instagram hesabına paylaşır.

## Nasıl çalışır

1. `topics.txt` içinden henüz kullanılmamış bir konu seçilir. Liste azalınca yenileri eklenir.
2. Wikipedia makalesi çekilir. Claude metni sadece bu makaleye dayanarak yazar.
3. İkinci bir kontrol, her cümlenin kaynakta olup olmadığına bakar. Uyuşmazsa düzeltir,
   iki denemede de düzelmezse gönderi yayınlanmaz.
4. Wikimedia Commons'tan sadece "public domain / CC0 / no restrictions" lisanslı fotoğraflar alınır.
5. Kartlar `posts/` klasörüne çizilir, depoya gönderilir, sonra yayınlanır.
6. `history.json` her yayını kaydeder; aynı konu ve fotoğraf tekrar kullanılmaz.

## Yorum → DM akışı (12 Aralık 2026'da kuruldu)

Amaç: Instagram/Facebook Reels izleyicisini YouTube'daki uzun videoya ve abone olmaya taşımak
(Shorts saatleri 4.000 saate sayılmıyor, uzun video saatleri sayılıyor).

- **Meta Business Suite → Gelen Kutusu → Otomasyonlar → "Yorumdan mesaja"** altında 3 kural var
  (Instagram + Messenger): `FLUME`, `SLACK`, `DONKEY` (her biri büyük/küçük harf varyasyonlarıyla).
  Bu kelime yorumlanınca otomatik DM gider: uzun videonun linki + "1.000 aboneye ulaşmaya çalışıyoruz"
  notuyla `?sub_confirmation=1` abone ol linki. Yoruma da herkese açık kısa bir cevap yazılır.
- `scripts/reels.py` → `DM_KEYWORDS`: Instagram açıklamasında "Full story" satırı yerine
  "Want the full film? Comment KELİME..." yazılır. Facebook'ta uzun video linki + abone ol linki durur.
- Sıradaki 9 Short'un sonuna 3 saniyelik "COMMENT KELİME" kapanış kartı eklendi (shorts/ klasöründeki dosyalar).
  Tatyana'nın YouTube için kullandığı orijinal dosyalara dokunulmadı.
- **Yeni Short'lar eklenirken (Tatyana yeni Short'ları klasöre koyunca):**
  1. Short, zaten kelimesi olan bir uzun videodan geliyorsa (FLUME/SLACK/DONKEY) aynı kelimeyi kullan.
     Yeni bir uzun videodan geliyorsa kısa, yorumda kendiliğinden geçmeyecek bir kelime seç (ör. konunun tek kelimelik adı).
  2. Yeni kelimeyse: Business Suite → Gelen Kutusu → Otomasyonlar → "Yorumdan mesaja" → Şimdi dene.
     Kanal: Messenger + Instagram. Anahtar kelimeler: KELIME, Kelime, kelime (büyük/küçük harf duyarlı, Enter'lar arasında 1 sn bekle).
     Özel mesaj, mevcut 3 kuralla aynı yapıda: "Here's the full film: BAŞLIK" + youtu.be linki + filmi anlatan bir cümle +
     "We're a small channel trying to get to 1,000 subscribers..." + `?sub_confirmation=1` linki. Yorum yanıtı İngilizce.
     Sonra `scripts/reels.py` → `DM_KEYWORDS`'e `"UZUN_VIDEO_ID": "KELIME"` ekle.
  3. Kart: `bash tools/add_endcard.sh short.mp4 KELIME dosya_id` → `shorts/` altına parçaları yazar. shorts.json'a kaydı ekle.
  4. Test: başka bir hesaptan kelimeyi yorumla; sayfa otomatik cevap verip DM göndermeli (sayfanın kendi yorumu tetiklemez).
- Tek sistem kuralı: Instagram ve Facebook'a sadece bu depodaki workflow'lar paylaşım yapar.
  Başka bir sohbetten/araçtan elle paylaşım yapılmaz ki aynı video iki kez çıkmasın.

## Telif ve reklam kuralları (kodda uygulanıyor)

- **Fotoğraflar:** Sadece Wikimedia Commons'ta kamu malı olanlar ve ayrıca Türkiye'de de serbest olanlar
  kullanılır (FSEK m.27): fotoğrafçısı 70+ yıl önce ölmüş (Commons "PD-old" kategorisi), ya da 1885 ve öncesi,
  ya da fotoğrafçısı bilinmeyen ve 1925 ve öncesi. "ABD'de kamu malı" tek başına yetmez. Fotoğrafçı adı biliniyorsa
  her gönderide yazılır (manevi hak). Her fotoğrafın gerekçesi post.json içinde `basis` alanında durur.
- **Metin:** Wikipedia'dan kendi cümlelerimizle yazılır. 10 kelime ve üstü birebir kopya varsa gönderi yeniden yazılır,
  düzelmezse yayınlanmaz. Kaynak "Wikipedia (CC BY-SA)" olarak belirtilir.
- **Reklam (Ticari Reklam Yönetmeliği m.23/A, 1 Ağustos 2026):** Para, ürün, indirim, komisyon ya da davet karşılığı
  yapılan HER paylaşım, workflow'u elle çalıştırırken `sponsor` alanına marka adı yazılarak yapılır. Sistem o zaman
  her kartın üstüne "REKLAM · AD — Marka" şeridi, açıklamanın en başına "Reklam | Ad: Marka ile iş birliği" ve
  yapay zekâ desteği notu ekler. Zamanlanmış otomatik paylaşımlar asla sponsorlu olmaz.
- **Örtülü reklam koruması:** Bir markayla anlaşma yaptığında adını config.json → `brand_partners` listesine ekle.
  O marka sponsorsuz bir gönderide geçerse gönderi atlanır.

## Denetim

- `Saglik kontrolu` workflow'u her sabah 08:17'de (TR) çalışır: Facebook token'ı, Instagram limiti, son paylaşım,
  Claude API ve bakiye tahmini, anahtar bitiş tarihi, sıradaki konu sayısı. Rapor: `reports/latest.md`.
- Sorun olursa GitHub'da Issue açılır ve sana e-posta gelir. Paylaşım çalışması hata verirse de Issue açılır.
- Claude'a bakiye yükleyince `config.json` → `api_budget` içindeki `topped_up_usd` ve `since` değerlerini güncelle.

## Secrets (Settings → Secrets and variables → Actions)

| Ad | Ne |
|---|---|
| `ANTHROPIC_API_KEY` | Claude Console'dan API anahtarı |
| `FB_PAGE_TOKEN` | Facebook sayfasının süresiz Page access token'ı |
| `FB_PAGE_ID` | Facebook sayfa ID'si |
| `IG_USER_ID` | Sayfaya bağlı Instagram profesyonel hesabının ID'si |

## Variables

| Ad | Değer |
|---|---|
| `AUTOPOST` | `true` olunca zamanlanmış paylaşım başlar |
| `PUBLISH_FACEBOOK` | `0` yaparsan Facebook'a paylaşmaz |
| `PUBLISH_INSTAGRAM` | `0` yaparsan Instagram'a paylaşmaz |

## Elle çalıştırma

Actions → "Karusel paylas" → Run workflow:
- `check`: token ve hesap bağlantısını test eder
- `dry_run`: gönderiyi hazırlar, `posts/` klasöründe görürsün, yayınlamaz
- `publish`: bekleyen gönderiyi (yoksa yenisini) yayınlar

Yazı tipleri: Oswald, Libre Baskerville (SIL OFL), Special Elite (Apache 2.0).
