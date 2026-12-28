# GitHub ve Render yayını

## 1. Akış

1. `main`'e birleşen her değişiklikte GitHub Actions kod denetimini, SQLite ve PostgreSQL testlerini ve tarayıcı testlerini çalıştırır.
2. Hepsi geçerse `deploy` işi `production` dalını o commit'e taşır. Test kırmızıysa dal yerinde kalır.
3. Sunucu bu dala dakikada bir bakar, değiştiyse yeni sürümü kurar. Yeni sürüm açılmazsa eskisini geri başlatır.
4. `deploy` işi canlı sitenin `/healthz/` adresinden yeni commit'i görene kadar bekler, göremezse kırmızı olur.

Sunucunun parolası veya anahtarı GitHub'a verilmez.

## 2. Sunucuya kurulum (bir kez)

Docker kurulu bir Ubuntu sunucusunda root olarak:

~~~sh
git clone https://github.com/halilcode/blend_proje /opt/outcomia
~~~

~~~sh
bash /opt/outcomia/deploy/install.sh
~~~

Betik parolaları üretir, `deploy/server.env` dosyasına yazar ve site adresini gösterir. PostgreSQL, Redis ve site ayrı bir Docker projesinde çalışır, sunucudaki diğer projelere dokunmaz.

Alan adı eklemek için iki yol var, sonradan birinden diğerine geçilebilir:

- `bash deploy/domain.sh`: adres sunucuya yönlendirilmişse sunucudaki nginx üzerinden, HTTPS sertifikasıyla açar.
- `bash deploy/tunnel.sh`: Cloudflare tüneli kullanır, port ve nginx gerektirmez.

Alan adı olmadan site HTTP ile çalışır. Yalnızca kurgusal demo verisi için uygundur: gerçek öğrenci verisinden önce alan adı, HTTPS, yedekleme eklenmeli ve demo hesapları kapatılmalıdır. Render'a kurmak isterseniz `render.yaml` hazırdır.

Güncelleme günlüğü: `journalctl -u outcomia-update`

## 3. Üretim verisi ve doğrulama

Boş bir üretim veritabanıyla başlarken geçişleri tamamlayın, ardından platform kabuğunda `python manage.py createsuperuser` çalıştırın. Yetkilendirilmiş bir üretim verisi taşınacaksa [RESTORE.md](RESTORE.md) sırasını uygulayın ve taşıma için ayrı PostgreSQL hedefi kullanın. Demo verileri veya demo parolaları üretime aktarılmamalı. Bu paketteki özel yedek sentetik geliştirme verisidir.

Yayın sonrası `/healthz/`, giriş sayfası, statik dosyalar, dört rolün yetki sınırları, rapor, not defteri ve katılımcı ekranlarını kontrol edin. Yerel ve izole doğrulama bu teslimin kapsamındadır. Bulut yayını, alan adı ve GitHub işlemleri alıcıya aittir.

[Render Django kılavuzu](https://render.com/docs/deploy-django) · [Blueprint alanları](https://render.com/docs/blueprint-spec)

