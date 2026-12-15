# JARVIS için otonom ve helal girişim otomasyonu

## Karar

JARVIS’in ilk girişim modu, para harcayan veya dış dünyada kendiliğinden işlem yapan bir bot olmamalıdır. İlk sürüm; pazar ve rakip araştırması, ürün/hizmet fikri değerlendirmesi, maliyet-kâr varsayımları, ilan ve teklif taslakları, lead listesi ve kaynaklı rapor üretmelidir. Hesap açma, giriş yapma, satın alma, reklam, yayınlama, fiyat değiştirme, müşteri mesajı, sözleşme ve ödeme adımları telefon veya PC onayı olmadan çalışmamalıdır.

Bu yaklaşım, kullanıcının “fikri seçip otomasyona dökme” hedefini mevcut kalıcı görev motoruyla birleştirir. JARVIS her girişimi kalıcı bir plan, görev adımları, checkpoint, bütçe, süre, deneme sınırı, kill-switch ve denetim kaydı ile yürütür.

## Helal değerlendirme çerçevesi

İslami finans kaynakları faiz/riba, aşırı belirsizlik, kumar ve topluma zarar veren faaliyetlerden uzak durmayı; gerçek ekonomik amaca, açık sözleşmeye ve tarafların risk ile ödülü paylaşmasına önem verir. IMF murabaha, ijarah, musharakah, mudarabah ve wakalah gibi varlığa veya hizmete dayalı yapıların örneklerini verir. [IMF Islamic Finance](https://www.imf.org/external/themes/islamicfinance/)

AAOIFI, Şeriat standartlarını yayımlar ve standartların güncel resmi sürümlerinin takip edilmesini ister. JARVIS bu standartları otomatik fetva motoru gibi kullanmamalıdır. Ürün, sözleşme, finansman veya yatırım yapısı için yetkin bir danışman incelemesi kayda alınmalıdır. [AAOIFI standards](https://aaoifi.com/shariah-standards-3/?lang=en)

Dünya Bankası, Malezya’daki halal ekonomiyi gıda, ilaç, Müslüman dostu seyahat, medya/eğlence ve İslami finansla birlikte ele alır. Dijital ödeme, halal danışmanlık ve pazar yerleri, fintech ve sosyal finansı geliştirme alanları olarak sıralar. Bu alanlar JARVIS’in fırsat taraması için kategori olabilir; belirli bir işin helal hükmü otomatik olarak verilmez. [World Bank: Islamic finance and Malaysia’s halal economy](https://www.worldbank.org/en/country/malaysia/publication/islamic-finance-and-the-development-of-malaysia-s-halal-economy)

JARVIS’in ön değerlendirmesi şu etiketleri kullanmalıdır:

- **Engellendi:** Kumar/bahis, faiz geliri, dolandırıcılık, sahte yorum/belge, korsan içerik, açıkça zararlı veya yasadışı faaliyet göstergesi.
- **İnceleme gerekli:** Ürün/hizmet, mülkiyet, teslim, iade, lisans, vergi, sözleşme veya finansman belirsiz.
- **Taranmış:** İlk otomatik kontrollerde engel bulunmadı. Bu etiket fetva değildir.

## Dünyadaki iş modellerinden çıkan seçenekler

### Gerçek ürün ve e-ticaret

Dropshipping veya tedarikçiyle satışta satıcı, ürünü kendisi üretmese de müşteriye karşı perakendeci sorumluluklarını taşır. Shopify; ürün güvenliği, gerekli lisans ve sertifikalar, teslimat süresi, iade, tüketici hukuku, vergi, VAT ve gümrük bilgisinin dikkate alınmasını ister. [Shopify dropshipping compliance](https://help.shopify.com/en/manual/compliance/legal/dropshipping)

Bu nedenle JARVIS’in güvenli akışı şöyledir: tedarikçi ve ürün kaydı oluşturulur, ürün iddiaları kaynakla eşleştirilir, teslimat ve iade metni hazırlanır, ülke bazlı vergi/lisans kontrolü yapılır, kullanıcı taslağı inceler, küçük pilot için ayrıca onay verir. JARVIS tedarikçiyi veya ürün güvenliğini doğrulamadan otomatik liste yayınlamaz.

### Dijital ürün

Şablon, tasarım, eğitim materyali, veri raporu veya yazılım gibi dijital ürünler stok ve lojistik maliyetini azaltabilir. Etsy, ürünün nasıl ve kim tarafından üretildiğinin doğru açıklanmasını, üretim ortağının belirtilmesini, AI kullanıldıysa beyan edilmesini ve fikri mülkiyet kurallarına uyulmasını ister. Dropshipping ve genel reselling kısıtları da vardır. [Etsy seller policy](https://www.etsy.com/legal/sellers/)

JARVIS burada araştırma, taslak, lisans kontrolü ve açıklama üretir. Kullanıcı telif haklarını ve son ürünü kontrol etmeden yayın yapılmaz.

### Hizmet ve ürünleştirilmiş hizmet

KOBİ otomasyonu, mağaza analizi, içerik düzenleme, raporlama, müşteri destek kurulumu ve veri temizleme gibi hizmetler gerçek emeğe ve açık teslimata dayanabilir. En güvenli ilk gelir modeli budur: JARVIS araştırma ve taslağı hazırlar; kullanıcı kapsam, fiyat, teslim süresi ve müşteriyle bağlayıcı iletişim için onay verir.

Upwork gibi pazar yerlerinde kullanım şartları, müşteri sözleşmesi, platform dışına çıkarma, gizlilik, fikri mülkiyet ve iletişim kuralları vardır. JARVIS teklif taslağı hazırlayabilir fakat kullanıcı onayı olmadan teklif gönderemez veya müşteriye bağlayıcı söz veremez. [Upwork Terms of Service](https://support.upwork.com/hc/en-us/articles/211062618-Upwork-Terms-of-Service)

### Lead generation ve araştırma raporu

Lead listesi ve rakip/fiyat araştırması, dış dünyada değişiklik yapmadan değer üreten ilk otomasyon alanıdır. JARVIS kaynak URL’si, tarih, güven seviyesi, iletişim izni ve kişisel veri sınıfını kaydetmelidir. Spam, izinsiz toplu mesaj ve kişisel verinin amacı dışında paylaşılması engellenmelidir.

## Otonom ajan mimarisi

JARVIS’in mevcut kalıcı görev motoru bu akışı taşıyabilir:

1. **Fırsat kaydı:** fikir adı, problem, müşteri, ülke, kanal, gelir modeli, ürün/hizmet, maliyet ve varsayımlar.
2. **Ön değerlendirme:** engelli terimler, faiz/kumar/aldatma göstergeleri, gerçek ürün/hizmet, düzenleme ve belirsizlik.
3. **Plan üretimi:** read-only araştırma, uyum kontrolü, taslak, onay, küçük pilot ve sonuç raporu.
4. **Checkpoint:** her turdan sonra görev durumu ve araç sonuçları atomik olarak kaydedilir. Yeniden başlatma sonrası görev kaldığı yerden devam eder.
5. **Hata yönetimi:** tekrar denenebilir hatalarda sınırlı retry; dış etkisi belirsiz araç çağrılarında otomatik tekrar yok, sonuç doğrulama ve kullanıcı bildirimi.
6. **Onay kapısı:** tek kullanımlık, süreli remote approval. Onay yoksa görev beklemede kalır.
7. **Denetim:** hangi plan, hangi varsayım, hangi kaynak, hangi onay ve hangi dış etki kaydedilir.
8. **Kill-switch:** kullanıcı iptali, bütçe, süre, deneme, güvenlik veya şikâyet eşiği aşılırsa dış etkili adımlar durur.

NIST AI Risk Management Framework güvenilirlik, güvenlik, dayanıklılık, şeffaflık, hesap verebilirlik, mahremiyet ve insan gözetimini risk yönetiminin parçası yapar. JARVIS’in onay, audit log, belirsiz işlem tekrarını engelleme ve kill-switch tasarımı bu ilkelerle uyumludur. [NIST AI RMF](https://www.nist.gov/itl/ai-risk-management-framework)

PwC’nin 2025 AI Agent Survey’inde şirketlerin ajanları müşteri hizmetleri, satış-pazarlama, IT, finans ve tedarik zincirine bağladığı; finansal işlemlerde güvenin daha düşük olduğu ve insan gözetiminin gerektiği raporlanır. JARVIS’in ilk uygulama alanının araştırma ve taslak üretimi olması bu risk ayrımıyla uyumludur. [PwC AI Agent Survey](https://www.pwc.com/us/en/tech-effect/ai-analytics/ai-agent-survey.html)

## Uygulanan ilk çekirdek

Projeye `core/venture_engine.py` eklendi. Bu çekirdek:

- fırsatı `blocked`, `review_required` veya `screened` olarak sınıflandırır;
- faiz, kumar, aldatma, korsan içerik ve benzeri risk göstergelerini engeller;
- gerçek ürün/hizmet, düzenleme ve gelir modeli belirsizliğini işaretler;
- read-only araştırmadan başlayan altı adımlı plan üretir;
- yayın, satın alma, para harcama, hesap açma, mesaj gönderme ve sözleşme gibi eylemleri onay kapısına bağlar;
- bütçe, süre, deneme sayısı ve kill-switch bilgilerini planın içinde taşır;
- dini hüküm iddiasında bulunmaz.

Bu plan JSON olarak mevcut `TaskEngine.start(..., extra=...)` alanına aktarılabilir. Böylece girişim planı görev metadata’sında kalır; görev motorunun mevcut checkpoint ve restart recovery altyapısı yeniden kullanılır.

## İlk güvenli MVP akışı

İlk pilot için en düşük dış riskli seçenek “e-ticaret mağaza analizi ve ürün/ilan taslağı”dır:

- Kullanıcı mağaza veya kategori hedefini seçer.
- JARVIS read-only olarak rakip, fiyat, yorum temaları ve ürün iddialarını toplar.
- Ürün/hizmetin teslim, iade, lisans, telif ve platform risklerini listeler.
- Ürün başlığı, açıklama, görsel brief’i, FAQ ve fiyat varsayımı taslağı üretir.
- Maliyet, tahmini brüt marj ve belirsizlikleri hesaplar.
- Kullanıcı taslağı telefondan onaylarsa sonraki dış etkili adım için yeni ve açık bir onay ister.
- Pilot sonuçları, harcama ve geri dönüş kaydedilir.
- Bütçe veya şikâyet eşiği aşılırsa sistem durur.

Bu akış doğrudan reklam satın almaz, mağaza açmaz, ürün yayınlamaz ve müşteri mesajı göndermez. Bu eylemler daha sonra sağlayıcı entegrasyonları ve açık onay akışıyla eklenebilir.

## Yol haritası

### Aşama 1 — tamamlanan temel

- Kalıcı görev, checkpoint ve restart recovery altyapısı.
- PC ve telefon PWA erişimi.
- HTTPS şartlı, tek kullanımlık uzaktan onay.
- Venture değerlendirme ve plan oluşturma çekirdeği.
- Kritik eylemler için onay listesi.

### Aşama 2 — panel ve görev entegrasyonu

- Venture kaydı için JSON/SQLite veri tablosu.
- Dashboard’da fırsat kartları: durum, skor, bütçe, sonraki adım ve bekleyen onay.
- `venture create`, `venture evaluate`, `venture plan`, `venture approve`, `venture stop`, `venture report` komutları.
- Plan adımlarını TaskEngine görevlerine bağlama.
- Kaynak, varsayım ve onayların audit log’a yazılması.

### Aşama 3 — read-only araçlar

- Mağaza/kategori analiz araçları.
- Kaynaklı rakip ve fiyat araştırması.
- Ürün iddiası ve platform kuralı kontrolü.
- Lead listesi; kişisel veri ve iletişim izni sınıflandırması.
- Tekrarlanabilir veri toplama ve idempotency anahtarları.

### Aşama 4 — kontrollü dış etki

- Kullanıcı onayından sonra taslak kaydetme veya yayınlama.
- Harcama limiti ve sağlayıcı bazlı allowlist.
- Her dış eylem için önce/sonra ekran görüntüsü veya API yanıtı.
- Başarısız veya belirsiz işlemde otomatik tekrar yerine doğrulama.
- Gerçek telefon araması/SMS için ayrı sağlayıcı kurulumu; sağlayıcı yoksa arama yapılmış gibi bildirim yok.

## Başarı ölçütleri

- Görev kapanıp yeniden açıldığında girişim planı ve checkpoint kaybolmamalı.
- Kullanıcı onayı olmadan para harcama, yayınlama, mesaj, sözleşme veya hesap işlemi yapılmamalı.
- Her kaynaklı iddianın URL’si ve zamanı bulunmalı.
- Riskli veya belirsiz girişim otomatik olarak durmalı.
- Pilotun maliyeti, geliri, sonucu ve durdurma nedeni raporlanmalı.
- JARVIS “helal” hükmü yerine ön değerlendirme ve danışman inceleme gereksinimi göstermeli.

## Kaynakça

- [IMF — Islamic Finance](https://www.imf.org/external/themes/islamicfinance/)
- [AAOIFI — Shariah Standards](https://aaoifi.com/shariah-standards-3/?lang=en)
- [World Bank — Islamic finance and Malaysia’s halal economy](https://www.worldbank.org/en/country/malaysia/publication/islamic-finance-and-the-development-of-malaysia-s-halal-economy)
- [Shopify — Legal compliance for dropshipping](https://help.shopify.com/en/manual/compliance/legal/dropshipping)
- [Etsy — Seller policy](https://www.etsy.com/legal/sellers/)
- [Upwork — Terms of Service](https://support.upwork.com/hc/en-us/articles/211062618-Upwork-Terms-of-Service)
- [NIST — AI Risk Management Framework](https://www.nist.gov/itl/ai-risk-management-framework)
- [PwC — 2025 AI Agent Survey](https://www.pwc.com/us/en/tech-effect/ai-analytics/ai-agent-survey.html)
