# JARVIS Otonom ve Helal Girişim Araştırması — Kaynak Notları

Araştırma tarihi: 2026-12-15

Bu dosya, JARVIS için otonom girişim ve helal kazanç modülünün tasarımında kullanılacak doğrulanmış dış kaynak bulgularını içerir. Helal uygunluk, mezhep ve sözleşme ayrıntılarına göre değişebileceği için nihai dini hüküm değildir; yerel bir âlim/şer’i danışman ve hukuk/mali müşavir incelemesi gerekir.

## İslami finans ve helal ekonomi

- IMF, İslami finansı Şeriat ilkelerine uygun finansal hizmetler olarak tanımlar. Riba/faiz, aşırı belirsizlik (gharar), kumar (maysir), açığa satış ve topluma zararlı gördüğü faaliyetlere izin verilmediğini; işlemlerin gerçek ekonomik amaca sahip olması, tarafların risk/ödülü paylaşması ve sömürü içermemesi gerektiğini belirtir. Kaynak: https://www.imf.org/external/themes/islamicfinance/
- IMF aynı sayfada murabaha (kâr marjlı satış), ijarah (kira), musharakah/mudarabah (kâr paylaşımı) ve wakalah (ücretli vekâlet) gibi sözleşme biçimlerini açıklar; satış/kira temelli işlemlerin dayanak varlığa sahip olması gerektiğini belirtir. Bu, yazılımın “hızlı para” değil gerçek mal/hizmet, açık fiyat, teslim ve risk kaydı istemesi gerektiğini destekler.
- AAOIFI, Şeriat standartlarının güncellendiğini ve resmi sitedeki sürümlere başvurulması gerektiğini söyler. Standartların tamamı herkese açık özet değil; uygulamada danışman incelemesi gerekir. Kaynak: https://aaoifi.com/shariah-standards-3/?lang=en
- Dünya Bankası, Malezya örneğinde halal ekonominin gıda, ilaç, Müslüman-dostu seyahat, medya/eğlence ve İslami finans alanlarını kapsadığını; dijital ödemeler, halal danışmanlık/pazar yerleri, fintech, alternatif finans ve sosyal finansın geliştirme alanları olduğunu bildirir. Kaynak: https://www.worldbank.org/en/country/malaysia/publication/islamic-finance-and-the-development-of-malaysia-s-halal-economy

## Platform ve ticaret uyumu

- Shopify, dropshipping yapan satıcının perakendeci gibi ürün güvenliği, lisans/sertifika, uyarılar, teslimat süreleri, iade politikası, vergi/gümrük ve müşteri bilgilendirmesinden sorumlu olduğunu; bunun hukuki danışmanlık olmadığını belirtir. Kaynak: https://help.shopify.com/en/manual/compliance/legal/dropshipping
- Shopify rehberi özellikle ürünün üçüncü taraf tedarikçiden gelmesini, gönderim kaynağının ve ücretlerin önceden açıklanmasını, doğru iade politikasını ve hedef ülke kurallarını vurgular. JARVIS otomatik ürün yayınlamadan önce bu alanları kontrol listesiyle doğrulamalıdır.
- Etsy satıcı politikası; ürünün yapılmış, tasarlanmış, seçilmiş veya tedarik edilmiş olmasını, üretim ortağının açıklanmasını, doğru temsil ve özgün görselleri, AI ile oluşturulan ürünlerde açıklamayı, fikri mülkiyet haklarına saygıyı ve dropshipping/reselling kısıtlarını belirtir. Kaynak: https://www.etsy.com/legal/sellers/
- Upwork’ün resmi yardım sayfası, TOS’un platform kullanımı için bağlayıcı olduğunu ve hizmet, güvenlik, NDA, iletişim ve sözleşme kuralları bulunduğunu gösterir; JARVIS müşteri adına kimlik gizleme, platform dışına çıkarma veya iş sahibini yanıltma yapmamalıdır. Kaynak: https://support.upwork.com/hc/en-us/articles/211062618-Upwork-Terms-of-Service

## Otonom ajan ve risk yönetimi

- PwC’nin Mayıs 2025’te 300 üst düzey yöneticiyle yaptığı ankette katılımcıların %79’u şirketlerinde AI ajanlarının kullanıldığını, kullananların %66’sı ölçülebilir verimlilik değeri gördüğünü bildirmiştir. Güven veri analizi ve günlük işbirliğinde daha yüksek; finansal işlemler ve otonom çalışan etkileşimlerinde daha düşüktür. Kaynak: https://www.pwc.com/us/en/tech-effect/ai-analytics/ai-agent-survey.html
- PwC aynı araştırmada en yaygın kullanım/plân alanlarının müşteri hizmetleri, satış-pazarlama, IT/siber güvenlik olduğunu; kurumların ajanları iş akışlarına bağlamada zorlandığını ve güven tasarımının gerekli olduğunu belirtir.
- NIST AI Risk Management Framework, güvenilirlik, güvenlik, dayanıklılık, şeffaflık, hesap verebilirlik, mahremiyet ve insan gözetimi için risk yönetimi yaklaşımı sunar. Kaynak: https://www.nist.gov/itl/ai-risk-management-framework

## JARVIS’e çıkan tasarım sonuçları

1. Varsayılan gelir modeli: gerçek mal/hizmet veya açıkça tanımlanmış dijital ürün; kumar, faiz geliri, aldatıcı satış, sahte yorum, spam ve korsan içerik engellenir.
2. Her fırsat için ürün/hizmetin mülkiyeti, teslimi, fiyatı, iadesi, vergisi, tedarikçisi ve riskleri kaydedilir.
3. Araştırma ve taslak hazırlama otomatik olabilir; hesap açma, para harcama, satın alma, yayınlama, müşteri adına bağlayıcı söz verme ve ödeme alma için telefon onayı gerekir.
4. Sistem önce “fırsat bul → doğrula → kâr/risk hesapla → taslak üret → kullanıcı onayı → küçük test → ölç → durdur/büyüt” döngüsünü uygular.
5. Otonom görevler checkpoint, bütçe, süre, deneme sayısı, zarar limiti ve kill-switch ile çalışır.
6. Helal etiketi otomatik hüküm olarak verilmez; sistem “ön değerlendirme / danışman incelemesi gerekli” etiketi kullanır.
