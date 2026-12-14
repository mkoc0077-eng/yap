# JARVIS YAP — Türkçe konuşan profesyonel JARVIS sistemi

Bu depo, JARVIS Windows V3'ün kaynak kodunu ve marka/iş büyümesi modüllerini içerir. **Bu, derlenmiş `.exe` değildir.** Kaynak koddan ilk çalıştırmayı kolaylaştıran Windows başlatıcısı pakete dâhildir.

## Başlatma

1. GitHub'dan **Code → Download ZIP** ile depoyu indirip ZIP'in tamamını bir klasöre çıkar. Klasör yapısını bozma.
2. Windows 10/11'de `BASLAT.bat` dosyasına çift tıkla.
3. İlk açılışta betik Python 3.11+ bulmaya çalışır; bulamazsa `winget` ile Python kurmayı dener. Ardından sanal ortam ve gerekli Python paketleri hazırlanır. İnternet bağlantısı gerekir.
4. JARVIS açılınca Gemini API anahtarını kendi API ayar ekranına girip kaydet. Anahtar almak için: <https://aistudio.google.com/apikey>.
5. Sonraki açılışlarda yine `BASLAT.bat` veya oluşturulan masaüstü kısayolunu kullan.

Python veya paket kurulumu başarısız olursa `OKU_BENI.txt` içindeki yönergeleri izle. Bu betik Windows Sandbox'ında uçtan uca çalıştırılmadı; ilk açılış Windows sürümüne ve ağ/winget koşullarına bağlıdır.

## Büyüme özellikleri ve hesap bağlantıları

Yerel marka profili, ürün kâr/marj hesapları, içerik takvimi, yerel müşteri/fırsat kayıtları ve satış özeti için üçüncü taraf API anahtarı gerekmez. Canlı Shopify, Meta Ads, Instagram/TikTok istatistikleri, Pinterest Trends veya Runway işlemleri için ilgili platformda kullanıcının kendi hesabı, uygulama izni ve API anahtarı/token'ı ayrıca gerekir. **Yalnızca Gemini anahtarı bu harici hesapları bağlamaz.**

Entegrasyonların kurulumu, erişim şartları ve gerçek kapsamı: [INTEGRASYON_KURULUMU.md](INTEGRASYON_KURULUMU.md).

Gmail için Jarwis içindeki **SYSTEM SETTINGS → GMAIL HESAPLARINI BAĞLA** ekranından Google Desktop OAuth istemcisi bağlanır. Birden fazla Gmail hesabı ayrı ayrı yetkilendirilebilir. Bu Jarwis OAuth bağlantısı, Manus çalışma alanının Gmail bağlantısından ayrıdır.

- Shopify'a HTTPS medyasıyla ürün ve sayfa taslakları eklenebilir; `theme_draft` mevcut temanın yayımlanmamış kopyasında ana sayfa vitrini hazırlar. Canlı tema otomatik değiştirilmez/yayımlanmaz. Yerel dosya yükleme, mağaza açma, ödeme veya domain ayarı yapılmaz.
- Lovable projeleri tek cümlelik kısa tanıtımla Jarwis'in yerel portföyüne eklenebilir. Varsayılan araştırma Tavily'nin anahtarsız aramasını kullanır; erişim sınırına takılırsa DDGS içindeki DuckDuckGo, Mojeek ve Startpage yedeğini dener. Bu ücretsiz servisler sınırsız değildir ve istekleri sınırlayabilir. `free` araştırma için Google Search grounding veya Gemini özetleme çağrısı yapılmaz; Jarwis'ın sesli sohbeti Gemini Live kullanmaya devam eder. Kullanıcı isterse `google` veya `both` seçebilir; o durumda Google/Gemini kota ve ücret koşulları geçerlidir. Tam arama sorgusu önizlemede gösterilir; serbest araştırma sorgusuna açıklamanın en fazla ilk 280 karakteri eklenir. Başarılı araştırma Markdown raporu olarak kaynak kodu paketinde `sistem/research_reports/`, derlenmiş uygulamada çalıştırılabilir dosyanın yanındaki `research_reports/` klasörüne kaydedilir. Gmail bağlantısı ayrıdır.
- İçerikler taslaktır; Instagram/TikTok'ta otomatik paylaşım yapılmaz.
- Meta kampanya değişikliği ve Runway video üretimi ayrı kullanıcı onayı gerektirir.
- Gmail ile en fazla 5 resmi/kullanıcıca sağlanan iş adresine bir kampanya göndermek için Jarwis alıcıları, kaynakları ve kişiye göre tam mesajları önizler; tek `ONAYLIYORUM` bütün bu kampanyayı onaylar ve başarılı gönderimleri yerel CRM'e kaydeder. Yeni kampanya yeniden onay ister; otomatik takip, pazarlık veya anlaşma/şart kabulü yapılmaz. LinkedIn kişi kazıma/otomatik mesaj yapılmaz.

**Güvenlik:** API anahtarlarını GitHub'a commit etme. Kişisel bağlantılar ve yerel veriler `.gitignore` kurallarıyla dışarıda tutulur; örnek ayar dosyalarında gizli anahtar bulunmaz.

## Gemini API modeli ve kota hatası

JARVIS API anahtarı önekini zorunlu tutmaz; Google tarafından verilen yeni `AQ...` ve eski `AIzaSy...` anahtar biçimlerini kabul eder. Anahtarın gerçek geçerliliğini Google API doğrular. Anahtarı JARVIS API ayar ekranına doğrudan yapıştır; tırnak veya kod işaretiyle kopyaladıysan güncel sürüm bunları temizler. Windows'ta eski EXE yerine `BASLAT.bat` ile kaynak kodun güncel sanal ortamını başlat.

Masaüstü ve telefon Live sesi, güncel Live API modeli `gemini-3.8-live` ile çalışır. `gemini-1.5-flash` eski bir metin modelidir ve artık kapalıdır; gerçek zamanlı ses oturumunun yerine kullanılamaz. Google'ın güncel fiyat sayfasında 3.8 Live için ücretsiz katman gösterilse de ücretsiz API kullanımının da proje/model hız ve kullanım kotaları vardır.

Araştırmada `free` seçeneği Tavily anahtarsız aramasını ve gerektiğinde DDGS yedeğini kullanır. Tavily'nin anahtarsız erişimi hız sınırlıdır; sınırsız veya kesintisiz çalışma garantisi yoktur. Araştırma özeti için ayrı Gemini API çağrısı yapılmaz; yine de Jarwis'ın sesli sohbeti Gemini Live kullanır. Kullanıcı `google` veya `both` seçerse dikkat: Google'ın fiyat sayfası `gemini-3.8-flash` için Search grounding'in ücretsiz API katmanında kullanılamadığını, uygun ücretli katmanda aylık ilk 5.000 arama isteğinin ücretsiz ve sonrasının 1.000 istek başına 14 USD olduğunu listeliyor. Tek Gemini isteği birden çok Google sorgusu üretebilir. Bu ücretler sağlayıcı tarafından değiştirilebilir. Başarılı aramaların yerel Markdown raporu `research_reports/` klasörüne yazılır; rapordaki aday ve kaynakları resmi sayfalardan ayrıca doğrula.

Ekranda `1011 None` ve “You exceeded your current quota” görünüyorsa anahtarı tekrar tekrar değiştirmek çözüm olmaz: JARVIS artık aynı hatada bağlantı açıp mesajı tekrarlamaz; kota düzeldikten sonra API ayarından anahtarı yeniden kaydet veya uygulamayı baştan aç. Google AI Studio'da anahtarın bağlı olduğu projeyi ve [kullanım limitlerini](https://ai.google.dev/gemini-api/docs/rate-limits) kontrol et. Bu hata, koda başka bir model adı yazmakla ya da aynı projeden yeni anahtar üretmekle garanti biçimde aşılmaz.

Kaynaklar: [Tavily anahtarsız arama](https://docs.tavily.com/documentation/keyless), [Tavily arama endpoint'i](https://docs.tavily.com/documentation/api-reference/endpoint/search), [DDGS metaarama](https://github.com/deedy5/ddgs), [Google modelleri](https://ai.google.dev/gemini-api/docs/models), [Google fiyatlandırma](https://ai.google.dev/gemini-api/docs/pricing), [model kapanış takvimi](https://ai.google.dev/gemini-api/docs/deprecations), [API sürümleri](https://ai.google.dev/gemini-api/docs/api-versions).

## Kırmızı bağlantı hatası için hızlı kontrol

Google'a erişim var fakat JARVIS kırmızı hata veriyorsa önce çalışan JARVIS penceresini tamamen kapatıp `BASLAT.bat` ile yeniden aç. Eski bir EXE, yeni hata tanılarını içermeyebilir. `Gemini API anahtarı geçersiz veya yetkisiz` mesajı anahtar/proje yetkisi; `kullanım kotası dolmuş` mesajı ise Google AI Studio kotasıdır. Bunlar internet bağlantısı hatası değildir.

Live modeli varsayılan olarak `gemini-3.8-live`'dır. Projede farklı bir Live modeline erişim gerekiyorsa Windows'ta `JARVIS_GEMINI_LIVE_MODEL` ortam değişkeniyle geçici olarak değiştirilebilir; kaynak kodu yeniden düzenlemek gerekmez.


## Yap deposu

Bu depo temiz bir başlangıç commit'iyle hazırlanmıştır. Sesli Gemini Live, yazılı yerel mod, PC/telefon köprüsü, Unity üretim hattı, creator pipeline, Business Growth, helal ön filtre ve Golden Whisper Finance modülleri tek uygulamada tutulur.
