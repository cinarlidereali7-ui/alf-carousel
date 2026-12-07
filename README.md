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
