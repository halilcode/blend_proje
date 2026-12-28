# GitHub ve Render yayını

## 1. Akış

`main` branch'ine birleşen her değişiklikte GitHub Actions kod denetimini, SQLite ve PostgreSQL testlerini ve tarayıcı testlerini çalıştırır. Hepsi geçerse `deploy` işi Render'a yayın isteği gönderir. Test kırmızıysa yayın olmaz.

## 2. Render kurulumu (bir kez)

1. Render'da **New → Blueprint** ile bu depoyu seçin. `render.yaml` ücretsiz web servisi ve PostgreSQL tanımlar.
2. `OUTCOMIA_ROLE_DEMO_PASSWORD` için güçlü bir parola yazın. Demo hesapları ilk açılışta bir kez oluşur.
3. Web servisinin **Settings → Deploy Hook** adresini kopyalayın.
4. GitHub'da **Settings → Secrets and variables → Actions** altında `RENDER_DEPLOY_HOOK_URL` adıyla kaydedin. Bu adres gizlidir, depoya yazmayın.

Ücretsiz planda site kullanılmadığında uyur ve ilk açılış yaklaşık bir dakika sürer. Ücretsiz veritabanı 30 gün sonra kapanır. Gerçek öğrenci verisi için ücretli plan ve yedekleme gerekir, `OUTCOMIA_ALLOW_DEMO` da kaldırılmalıdır.

E-posta bildirimi isteğe bağlıdır. Render'ın ücretsiz servisleri SMTP bağlantısına izin vermez.

## 3. Üretim verisi ve doğrulama

Boş bir üretim veritabanıyla başlarken geçişleri tamamlayın, ardından platform kabuğunda `python manage.py createsuperuser` çalıştırın. Yetkilendirilmiş bir üretim verisi taşınacaksa [RESTORE.md](RESTORE.md) sırasını uygulayın ve taşıma için ayrı PostgreSQL hedefi kullanın. Demo verileri veya demo parolaları üretime aktarılmamalı. Bu paketteki özel yedek sentetik geliştirme verisidir.

Yayın sonrası `/healthz/`, giriş sayfası, statik dosyalar, dört rolün yetki sınırları, rapor, not defteri ve katılımcı ekranlarını kontrol edin. Yerel ve izole doğrulama bu teslimin kapsamındadır. Bulut yayını, alan adı ve GitHub işlemleri alıcıya aittir.

[Render Django kılavuzu](https://render.com/docs/deploy-django) · [Blueprint alanları](https://render.com/docs/blueprint-spec)

