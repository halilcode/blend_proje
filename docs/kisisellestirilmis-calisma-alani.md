# Outcomia kişiselleştirilmiş çalışma alanı

## Korunan özellikler

Academic Observatory, Academic Globe, Academic DNA, Time Machine, Grade Simulator ve Academic Wrapped mevcut hesaplama ve izin kurallarıyla kullanılabilir. Öğrenci, öğretim elemanı, bölüm başkanı ve sistem yöneticisi panelleri, cam kitap görseli, dört tema, İngilizce arayüz ve mevcut dil seçici korunur.

## Yeni deneyim

- Tarayıcının yerel saatine ve tarihine göre dört karşılama, kullanıcının gerçek adı, akademik dönem ve bölüm bilgisi.
- Orijinal görselin üzerinde sabah, öğle, akşam ve gece ışığı. Seçili tema uygulanmaya devam eder. Hareket azaltma tercihi desteklenir.
- Rol kapsamındaki güncel özet ve kısa yollar. Karşılama alanında en fazla iki öne çıkan mesaj gösterilir.
- Klavyeyle açılıp kapatılabilen, sayfalanan etkinlik çekmecesi. Tek tek veya tüm görünür kapsamdaki kayıtlar okundu olarak işaretlenebilir.

## Veri ve karşılaştırma

Geçiş **0005** iki tablo ekler. Başarılı giriş sırasında **DashboardVisit**, Django'nun güncellemesinden önceki giriş zamanını ve uygun bir önceki akademik görüntüyü saklar. PostgreSQL'de kullanıcı satırı kilitlenir. Django girişten sonra oturuma yeni ziyaret kimliği yazılır. Açık oturumlar kendi geçmiş başlangıçlarını kullanır. **ActivityRead**, kullanıcı ve etkinlik anahtarına göre okundu durumunu ayrı tutar.

Öğrencinin yayımlanmış notları, kayıtları ve ölçülen çıktıları erişim kapsamı içinde karşılaştırılır. Kesin yayımlama zamanı varsa denetim kaydından alınır. Olayın zamanı çıkarılamıyorsa panel tespit edildiği ziyareti belirtir. Öğretim elemanı atanmış dersleri, bölüm başkanı kendi bölümünü, yönetici sistem işlemlerini görür. Kurallar kritik işlemler, yeni notlar, doğrulanan çıktı farkları ve güncel durum özetleri arasında öncelik belirler.

Program çıktısı farkları, eşdeğer **tüm dönemler** kapsamındaki iki görüntüden ve Decimal değerlerden hesaplanır. Müfredat eşlemeleri, ders kayıtları veya hesaplama kapsamı değiştiğinde eski puanla karşılaştırma atlanır. İlk giriş ve özellikten önceki girişler tarihsel bir puan olarak kabul edilmez. Bölüm başkanı filtre uyguladığında tüm dönemler için saklanan bölüm puanları karşılaştırmaya alınmaz.

## Önizleme

Yerel adres **http://127.0.0.1:8769/**. Geliştirme modunda giriş yaptıktan sonra adrese aşağıdaki parametrelerden birini ekleyin.

- Sabah `?workspace_time=morning`
- Öğle `?workspace_time=afternoon`
- Akşam `?workspace_time=evening`
- Gece `?workspace_time=night`

Önizleme yalnızca görsel durumu değiştirir. Üretim modunda parametre uygulanmaz.

## Değişen dosyalar

- Veri ve oturum `academics/models.py`, `academics/migrations/0005_activityread_dashboardvisit.py`, `academics/login.py`
- Kişiselleştirme ve yetki kapsamı `academics/workspace.py`, `academics/templatetags/workspace.py`, `academics/views.py`, `config/urls.py`
- Arayüz `templates/workspace_hero.html`, `templates/base.html`, `templates/student.html`, `templates/staff.html`, `templates/analytics.html`, `templates/admin_workspace.html`, `static/workspace.css`, `static/workspace.js`, `static/app.js`
- Testler `academics/test_workspace.py`, `e2e/workspace.py`, `e2e/browser.py`

## Sınırlar

Ziyaret geçmişi bu özellik etkin olduktan sonra birikmeye başlar. Akademik değişiklikler gerçek kayıtlardan veya denetim geçmişinden doğrulanabilir olduğu ölçüde gösterilir. Çekmece, personel rolleri için son ziyaretten sonraki en güncel 400 denetim kaydını inceler. Karşılaştırma dönemi dışında kalan veya bir puan görüntüsü bulunmayan kayıtların puan farkı hesaplanmaz.


## Doğrulama

- PostgreSQL üzerinde 47 Django testi geçti.
- Edge ve Playwright ile 6 tarayıcı testi geçti. Dört rol, dört tema, 1920×1080, 1440×900, 1366×768, 1024×768, 768×1024, 390×844 ve 375×812 boyutları kontrol edildi. İstanbul ve Los Angeles saat dilimlerinde karşılama, gece yarısı ve etkin sekmeye dönüş denendi.
- Ayrı örnek veritabanında taslak not yayımlandı. Öğrenci çekmecesinde not ve çıktı farkları göründü. Okundu durumu sayfa yenilemesinden sonra korundu.
- Ngrok demosunda dört rol açıldı ve üretim modunda saat önizlemesinin kapalı olduğu doğrulandı.


