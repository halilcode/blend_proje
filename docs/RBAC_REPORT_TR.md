# Outcomia RBAC uygulama raporu

## Başlangıç ve değişiklikler

Django girişi, dört rol, öğretim atamaları, program çıktıları, not defteri,
içe aktarımlar, akademik hesap motoru ve Observatory zaten vardı. Bölüm
başkanıyla öğretim elemanı aynı ders yetki kontrolünü kullandığı için bölüm
başkanı not yazma ve yayımlama uçlarına ulaşabiliyordu. Bu akışlar ayrıldı.

Öğrenciye özel ders ve not sayfaları, LO hesap dökümü, ders PO katkıları ve
profil ayarları eklendi. Öğretim elemanına ders genelinde çok sütunlu not
defteri ve öğretim göstergeleri eklendi. Bölüm başkanına filtreli salt okunur
not görüntüleyici ile önizleme, Excel ve değişiklik geçmişi olan katkı matrisi
eklendi. Sistem yöneticisine kullanıcı, ders ataması, toplu kayıt, arşiv,
katalog, aktarım ve denetim ekranları eklendi.

## Yetki matrisi

| İşlem | Öğrenci | Öğretim elemanı | Bölüm başkanı | Sistem yöneticisi |
|---|---|---|---|---|
| Ders ve not görüntüleme | Kendi yayımlanmış kayıtları | Atanmış dersler | Kendi bölümünde salt okunur | Sistem genelinde |
| Resmî not yazma, yayımlama ve aktarma | Hayır | Atanmış dersler | Hayır | Evet |
| Sınav, LO, sınav-LO ve LO-PO düzenleme | Hayır | Atanmış dersler | Hayır | Evet |
| Program çıktısı ve ders kataloğu düzenleme | Hayır | Hayır | Kendi bölümü | Evet |
| 1–5 ders katkısı düzenleme | Hayır | Hayır | Kendi bölümü | Evet |
| Öğretim elemanı atama ve kullanıcı yönetimi | Hayır | Hayır | Hayır | Evet |
| Toplu öğrenci kaydı ve arşivleme | Hayır | Hayır | Hayır | Evet |
| Bölüm içi tekil öğrenci kaydı | Hayır | Hayır | Bölüm kapsamıyla sınırlı | Evet |
| Sistem denetim kayıtları | Hayır | Hayır | Hayır | Evet |

## Veri ve geçmiş

İleri yönlü iki migrasyon değerlendirme türü, tarih ve not ağırlığı;
ders kredisi ve ECTS; arşiv alanları; öğretim elemanı tanımlayıcısı; demo
hesap işareti ve dersle ilişkisi olmayan denetim kayıtlarını ekliyor.
Arşivlenen kayıtlar ve notlar korunuyor. Arşivli öğrenci kaydına yeni not
yazılamıyor. Katkı matrisi mevcut hesap motorunun okuduğu ders sunumu
bazlı kayıtları kullanıyor. Onaylanmış katkı değişiklikleri tarihçede
önceki ve yeni değerleriyle saklanıyor.

## Demo

Yerel giriş adresi http://127.0.0.1:8769/accounts/login/. Sekiz geliştirme
hesabı `seed_role_demo` komutuyla oluşturuldu. Bu çalışma alanındaki güvenli
yerel parola dosyası `work/role-demo-password`. Parolayı sohbet, Git veya
tarayıcı kaynak koduna koymadan kullan. Yeniden üretim ve dört rolün sunum
adımları [ROLE_DEMO_GUIDE.md](ROLE_DEMO_GUIDE.md) dosyasında.

## Kalan sınırlar

Katkı geçmişi denetim kayıtları olarak saklanıyor. Tek tuşla sürüm geri
yükleme ve döneme göre dondurulmuş hesap yapılandırması yok; daha önceki
öğretim sunumlarını seçerek yapılan değişiklikler o sunumun türetilmiş
sonuçlarını yeniden hesaplayabilir. Ham notlar korunur. Ayrı akademik
program/müfredat modeli ve buna bağlı filtre henüz yok; mevcut sınır
bölüm ve dönem. Atama ve kayıt ekranları sunum bazında çalışıyor; ayrı
CSV öğrenci kayıt sihirbazı yok. Django admin bakım erişimi süper
kullanıcılar için salt okunur, yönetim işlemleri özel çalışma alanında.

Masaüstü ve mobil önizlemeler: [Öğrenci](rbac-preview/student-desktop.png),
[öğretim elemanı](rbac-preview/instructor-desktop.png),
[bölüm başkanı](rbac-preview/head-desktop.png) ve
[sistem yöneticisi](rbac-preview/admin-desktop.png).

Sekiz hesap için ayrı tarayıcı kontrolü `python e2e/role_check.py` ile
yeniden çalıştırılabilir. İşlem başlamadan önce
`OUTCOMIA_ROLE_DEMO_PASSWORD`, `OUTCOMIA_URL` ve Edge kullanılıyorsa
`OUTCOMIA_BROWSER_CHANNEL=msedge` ayarlanır. Bu kontrol, varsayılan sekiz
kullanıcı adı eşleşmesine sahip yerel demo verisini bekler.

## Son doğrulama

- PostgreSQL üzerinde 30 otomatik test geçti. Bunlara iki eşzamanlı not yazma testi ve mevcut 90/80 hesap regresyonu dahil.
- Mevcut 4 Edge uçtan uca senaryosu geçti. Ayrı RBAC tarayıcı kontrolünde 8 demo hesabının girişi, 4 rolün 1440 ve 390 piksel görünümü, ders not defteri, salt okunur not ekranları, Excel indirme ve yönetim bağlantıları doğrulandı.
- Ruff, Django sistem kontrolü ve migrasyon tutarlılık kontrolü geçti. İki artımlı migrasyon yerel PostgreSQL ve ayrı paylaşım demo veritabanına uygulandı.
