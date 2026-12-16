# YouTube Creator — yerel içerik çalışma alanı

JARVIS’in `youtube_creator` eklentisi YouTube kanal üretim sürecini tek bir yerel içerik panosunda düzenler. Gemini API anahtarı veya YouTube API bağlantısı gerekmez. Eklenti içerik taslaklarını ve kullanıcının girdiği metrikleri bu cihazdaki `memory/youtube_creator.json` dosyasında saklar.

## Neler yapar?

- Video paketi: başlık, konu, format, açılış kancası, senaryo/taslak, açıklama, etiketler, küçük resim konsepti, çağrı/CTA ve saat dilimi içeren hedef yayın tarihi.
- İçerik takvimi: fikir/taslak/hazır/zamanlandı/yayımlandı gibi **yerel** durumları ve hedef tarihleri listeler.
- Performans notları: görüntülenme, izlenme saati, kazanılan aboneler, kullanıcı girdili affiliate ve sponsor gelirini kaydeder.
- Gelir senaryosu: kullanıcının verdiği görüntülenme ve düşük/yüksek RPM varsayımlarından yaklaşık aralık hesaplar.
- Yayın öncesi kontrol listesi: özgünlük, telif, küçük resim ve başlık doğruluğu, sponsor/affiliate beyanı, çocuklara yönelik içerik ayarı, altyazı ve YouTube Studio son kontrolünü hatırlatır.

## Kullanım

Önce **SETUP → PLUGINS** bölümünde `youtube_creator` eklentisinin etkin olduğunu doğrula. Aktif bir model kullanıyorsan JARVIS’e doğal dille şunları söyleyebilirsin:

- “Teknoloji kanalım için ‘API’siz yerel yapay zekâ’ konusunda bir YouTube içerik paketi hazırla; 8 dakikalık video, başlık seçenekleri, kanca, senaryo taslağı, açıklama, etiketler, thumbnail fikri ve CTA ekle.”
- “YouTube içerik takvimimi göster.”
- “Bu videoya 100.000 görüntülenme ve 20–50 TRY RPM varsayımıyla gelir aralığı hesapla.”
- “Video kaydı 1 için 1.250 görüntülenme, 86,5 saat izlenme ve 12 abone artışını kaydet.”
- “Yayın öncesi YouTube kontrol listesini göster.”

API’siz yerel temel modda model destekli metin üretimi yoktur; şu deterministik komutlar çalışır:

- `youtube plan <konu>` — uygulanabilir yayın/üretim planı verir.
- `youtube fikir ekle <fikir>` ve `youtube fikir listesi` — fikirleri yerel JSONL hafızasına kaydeder ve listeler.
- `youtube gelir hesapla <görüntülenme> <düşük RPM> <yüksek RPM> <para birimi>` — örneğin `youtube gelir hesapla 100000 20 50 TRY`.

## Dürüst sınırlar

Bu sürüm YouTube hesabına bağlanmaz; video yüklemez, YouTube Studio’da yayın saati ayarlamaz ve YouTube Analytics verisi çekmez. Takvim ve “yayımlandı” durumu yerel kullanıcı kayıtlarıdır; eklenti bunları platformda doğruladığını iddia etmez. Doğrudan kanal yükleme/zamanlama veya resmi Analytics bağlantısı eklemek için ayrıca Google OAuth istemci kurulumu, dar kapsamlı YouTube izinleri, kullanıcı onaylı yayın adımı ve YouTube API politikalarının uygulanması gerekir.

Gelir tahmini yalnızca kullanıcının RPM varsayımına dayalı senaryodur; garanti, ödeme tahmini veya YouTube Analytics raporu değildir. Gerçek RPM, izleyici konumu, konu, reklam uygunluğu, izlenme kaynağı ve platform koşullarıyla değişebilir. Sahte etkileşim, izlenme/abone satın alma, yanıltıcı thumbnail ve izinsiz yeniden kullanım özellik kapsamına girmez. İçeriğin haklarını, beyanlarını ve son yayını YouTube Studio’da kendin kontrol et.
