# JARVIS Entegrasyon Denetimi

Tarih: 2026-10-18

Instagram gateway durum güncellemesi: 2026-10-25.

## Test durumu

- Python derleme kontrolü: başarılı
- Otomatik testler: **30/30 başarılı**
- Gemini Live çalışma modeli: `models/gemini-2.5-flash-native-audio-latest`
- Gemini API sürümü: `v1alpha`
- Otonom boş komut testi: başarılı

## Kodda çalışan veya uygulanmış özellikler

- Gemini Live bağlantı ve hata sınıflandırması
- Yerel iş entegrasyonu durum raporu
- Shopify mağaza kontrolü, ürün listeleme, ürün taslağı oluşturma
- `ONAYLIYORUM` ile Shopify ürününü yayına alma
- Ürün kâr/marj ve kampanya ROI hesabı
- Meta Ads raporlama ve onaylı kampanya durdurma/etkinleştirme akışı
- TikTok kullanıcı istatistikleri için resmi API çağrısı
- Gmail arama, taslak oluşturma ve `ONAYLIYORUM` ile gönderim
- Lead/ortak adayı yerel CRM kaydı ve sıralama
- Reklam ve sosyal içerik taslakları
- Video maliyet teklifi ve onaylı üretim akışı
- Düşük maliyetli otonom Shopify plan/run akışı

## Eksik veya bağlantı bekleyen özellikler

- Shopify gerçek mağaza hesabı ve Admin API tokenı yerel JARVIS ayarına girilmemiş.
- Shopify webhook, sipariş, stok ve kargo otomasyonu henüz tamamlanmamış.
- Tedarikçi/AliExpress/DSers gerçek sipariş ve kargo aktarımı yok; yalnızca yapılandırma alanı var.
- Güvenli Instagram Business Login gateway'i `https://igbroker-jmo9cvl2.manus.space` adresinde yayımlandı; `IG_APP_ID`, `IG_APP_SECRET` ve `IG_REDIRECT_URI` korumalı WebDev sunucu ortamına girildi ve Jarwis istemci PR #16 ile ana dala alındı. Instagram hesabı henüz bağlanmadı: Meta uygulamasında `https://igbroker-jmo9cvl2.manus.space/api/instagram/oauth/callback` adresinin birebir kayıtlı olduğu doğrulanmalı, ardından kullanıcı güncel Jarwis istemcisinden kendi Business/Creator hesabını yetkilendirmelidir. Creator Marketplace ayrı bir üründür.
- TikTok Ads bağlantısı Manus tarafında listelenmiş olsa da yerel JARVIS API ayarına aktarılmış değil.
- Meta Ads Manus tarafında etkin görünse de yerel JARVIS `business_integrations.json` hesabı ayrı yapılandırılmalı.
- Gmail Manus tarafında etkin görünse de yerel JARVIS OAuth bilgileri ayrı yapılandırılmalı.
- İçeriklerin Instagram/TikTok'ta otomatik yayınlanması tamamlanmamış.
- Mağaza açma, ödeme planı, banka işlemi ve para transferi otomatik yapılmaz.

## Önemli ayrım

Manus bağlantısının **etkin** görünmesi, kullanıcının gerçek hesabının JARVIS'in Windows yerel ayar dosyasına bağlandığı anlamına gelmez. Yerel JARVIS için her sağlayıcının OAuth/token ve hesap kimliği ayrıca doğrulanmalıdır. Bundan sonraki görevlerde her bağlantı için önce sağlık testi, sonra sahte/veri içermeyen okuma testi, en son onay gerektiren yazma testi uygulanacaktır.
