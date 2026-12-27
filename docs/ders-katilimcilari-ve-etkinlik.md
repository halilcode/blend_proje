# Outcomia ders katılımcıları ve etkinlik

## Demo akışı

1. [Yerel Outcomia](http://127.0.0.1:8769/accounts/login/) veya [ngrok demosuna](the active demo URL) giriş yapın.
2. Öğretim elemanı olarak bir ders şubesini açın. **Participants** sekmesinde grupları, filtreleri ve profil çekmecesini kontrol edin. **Course Engagement** ekranında gerçekten kaydedilen günlük ve haftalık etkinliği inceleyin.
3. Öğrenci olarak **My Courses → Open academic record → Participants** yolunu kullanın. Kendi platform ve ders etkinliğiniz **Profile & Settings → Activity & privacy** altında yer alır.
4. Bölüm başkanı **Course engagement** sayfasında kendi bölümünün şubelerini döneme göre karşılaştırabilir. Yönetici **Activity settings** üzerinden paylaşım politikasına, saklama süresine ve yetkili platform kayıtlarına erişebilir.

## Görünürlük ve kayıt

Kayıtlar ders bazında tutulur. Öğrenci yalnızca arşivlenmemiş kaydının olduğu şubeye, öğretim elemanı atanmış şubelerine, bölüm başkanı kendi bölüm kapsamına erişir. Katılımcı profili ad, rol, bölüm ve izinli ortak ders bilgilerini sunar. Öğrenci numarasıyla arama yetkili personelle sınırlıdır. Profil çekmecesi not, iletişim bilgisi veya başka ders geçmişi içermez.

Akran paylaşımı başlangıçta kurum düzeyinde kapalıdır. Yönetici izin verse bile çevrimiçi durum ile son ders etkinliği için kullanıcı tercihleri ayrı ayrı uygulanır. Akran gizleme tercihi iki yönlüdür. Yetkili personelin ders etkileşim kayıtları bu paylaşım tercihlerinden ayrı tutulur.

Görünür sayfa açılışı ve gerçek etkileşimler en sık 30 saniyede bir yazılır. Gizli sekme ve boşta bekleme platform etkinliğini yenilemez. Sistem tuş, fare veya hareket içeriğini saklamaz. Çevrimiçi durum 2 dakikaya kadar, uzakta durumu 2–10 dakika, çevrimdışı durumu 10 dakikanın üzeri için kullanılır. Günlük ders etkinliği kullanıcı, şube ve gün başına tek kayıttır. Gün hesabında Django'nun `Europe/Istanbul` saati kullanılır. Görünen saatler tarayıcı saat dilimine çevrilir.

## Şema ve saklama

**0006_activitypolicy_userpresence_courseactivity_and_more** dört model ekler.

| Model | İçerik |
| --- | --- |
| ActivityPolicy | Kurumun akran paylaşımı izni ve saklama süresi |
| UserPresence | Son platform etkinliği, son kabul edilen sinyal ve kişisel tercihler |
| CourseActivity | Şube bazında ilk erişim, son açılış ve son etkileşim |
| CourseDailyActivity | Kullanıcı, şube ve güne göre benzersiz etkinlik kaydı |

Varsayılan saklama süresi 90 gündür. Ekranlar seçilen sürenin dışındaki etkinliği göstermeyi bırakır. Fiziksel temizlik için her gün `python manage.py purge_activity` komutu bir zamanlayıcıyla çalıştırılabilir. Yönetici politikayı değiştirdiğinde mevcut tercih kayıtları ve Django giriş geçmişi korunur.

## Değişen dosyalar

- Veri ve izinler `academics/models.py`, `academics/policies.py`, `academics/presence.py`, `academics/participants.py`, `academics/migrations/0006_activitypolicy_userpresence_courseactivity_and_more.py`
- Entegrasyon `academics/records.py`, `academics/templatetags/participant_ui.py`, `config/urls.py`, mevcut ders ve profil şablonları
- Arayüz `templates/participants.html`, `templates/participant_*.html`, `templates/activity_*.html`, `templates/course_engagement.html`, `templates/department_engagement.html`, `static/participants.css`, `static/participants.js`
- Testler ve bakım `academics/test_participants.py`, `e2e/participants.py`, `academics/management/commands/purge_activity.py`

## Sınırlar

Projede asistan rolü bulunmadığından dizin öğretim elemanları ve öğrencilere açılır. Etkileşim verisi geriye dönük üretilmez. **No recorded access**, mevcut saklama penceresinde etkinlik görülmediğini belirtir. Bölümde %50 altındaki haftalık erişim oranı inceleme için işaretlenir. Bu oran akademik performans ölçümü değildir. Mevcut kurulumda PostgreSQL veya SQLite kullanılır.


## Doğrulama

- PostgreSQL üzerinde 58 Django testi geçti. Testler ders ve bölüm kapsamı, katılımcı gizliliği, yetkisiz erişim, saklama, gün sınırı ve giriş geçmişini kapsıyor.
- Edge ve Playwright ile 8 tarayıcı testi geçti. Gizli sekme sinyal üretmedi, boşta kalan sayfa etkinliği yenilemedi ve ikinci sekme kendi görünürlüğüne göre çalıştı. Profil çekmecesi ve 390 piksel görünüm de kontrol edildi.
- Ngrok’da öğrenci katılımcı ekranı, öğretim elemanı ders raporu, bölüm başkanı etkileşim görünümü ve yönetici politikası açıldı.


