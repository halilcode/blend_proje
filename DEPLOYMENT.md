# GitHub ve Render yayını

## 1. GitHub’a kaynak yükleme

Önce GitHub’da boş bir depo oluşturun. ZIP’ten çıkan **Outcomia** içeriğini yeni depoya koyun. Mevcut bir takım deposu varsa önce onu klonlayıp bu dosyaları ilgili dala ekleyin. Böylece gerçek katkı geçmişi korunur. Teslim edilen çalışma kopyasında bir Git deposu saptanmadığı için ZIP Git geçmişi içermez.

Yeni boş depo için proje kökünde:

~~~sh
git init -b main
git add .
git diff --cached --name-only
git commit -m "Import Outcomia application"
git remote add origin https://github.com/KULLANICI/DEPO.git
git push -u origin main
~~~

`git add` sonrasında listeyi inceleyin. `.env`, özel 7z arşivi, arşiv parolası, hesap envanteri, veritabanı dump’ları, SQLite dosyaları, kişisel medya veya sertifika anahtarları GitHub’a yüklenmez. Yalnızca kaynak ZIP’ten çıkan proje dosyalarını ekleyin. `.env.example`, geçişler, orijinal `static/` dosyaları ve GitHub Actions iş akışları depoda bulunmalı.

## 2. Render servisini hazırlama

Render Dashboard’da GitHub deponuzu bağlayın. Proje kökünde `render.yaml` bulunduğu için Blueprint kullanabilirsiniz. Blueprint ücretli Frankfurt web ve özel PostgreSQL planlarını tanımlar. Oluşturmadan önce planı ve ücretleri gözden geçirin. PostgreSQL’in dahili bağlantı URL’si `DATABASE_URL` olarak aktarılır. `SECRET_KEY` Render tarafından üretilir.

| Ayar | Değer |
|---|---|
| Runtime | Python 3.14.x |
| Build | `pip install -r requirements.txt && python manage.py collectstatic --noinput` |
| Pre-deploy | `python manage.py migrate --noinput` |
| Start | `gunicorn config.wsgi:application --bind "0.0.0.0:$PORT"` |
| Sağlık kontrolü | `/healthz/` |
| Ortam | `DEBUG=0`, yeni `SECRET_KEY`, `DATABASE_URL`, güvenilir Render proxy’sinde `OUTCOMIA_TRUST_HTTPS_PROXY=1` |

Render, kendi dış alan adını uygulamaya sağlar. Özel alan adı için Render servisindeki **Custom Domains** bölümünü ve DNS kayıtlarını yapılandırın. Alan adını `ALLOWED_HOSTS`, tam HTTPS origin’ini `CSRF_TRUSTED_ORIGINS` içine ekleyin. Session ve CSRF çerezleri üretim modunda HTTPS gerektirir.

WhiteNoise, `collectstatic` ile üretilen varlıkları sunar. Bu sürüm geçici içe aktarma dosyaları kullanır ve kalıcı kullanıcı medya dizini gerektirmez. Syllabus içerikleri veritabanında saklanır. E-posta kullanacaksanız SMTP bağlantısını platformun özel değişkenlerinde tanımlayın. Aktivite saklama süresinin fiziksel temizliği için aynı üretim ortamında günlük `python manage.py purge_activity` görevi tanımlayın.

## 3. Üretim verisi ve doğrulama

Boş bir üretim veritabanıyla başlarken geçişleri tamamlayın, ardından platform kabuğunda `python manage.py createsuperuser` çalıştırın. Yetkilendirilmiş bir üretim verisi taşınacaksa [RESTORE.md](RESTORE.md) sırasını uygulayın ve taşıma için ayrı PostgreSQL hedefi kullanın. Demo verileri veya demo parolaları üretime aktarılmamalı. Bu paketteki özel yedek sentetik geliştirme verisidir.

Yayın sonrası `/healthz/`, giriş sayfası, statik dosyalar, dört rolün yetki sınırları, rapor, not defteri ve katılımcı ekranlarını kontrol edin. Yerel ve izole doğrulama bu teslimin kapsamındadır. Bulut yayını, alan adı ve GitHub işlemleri alıcıya aittir.

[Render Django kılavuzu](https://render.com/docs/deploy-django) · [Blueprint alanları](https://render.com/docs/blueprint-spec)

