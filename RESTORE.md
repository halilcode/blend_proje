# Yetkili özel yedeği geri yükleme

Bu teslimdeki özel arşiv yerel PostgreSQL sentetik verisini taşır. Ayrı ngrok SQLite veritabanı ve yetkisi doğrulanmamış kayıtları kapsam dışındadır. Arşiv, hesapları ve Django parola özetlerini içerir. Yalnızca yetkili alıcıyla özel kanaldan paylaşın.

## 1. Arşivi açın

Dosyaları Git çalışma klasörü dışında, yalnızca sizin erişebildiğiniz bir dizine açın. 7-Zip uygulamasında **Extract** seçin ve parolayı yerel isteme girin. Windows, macOS veya Linux komut satırında 7-Zip yürütülebilir dosyası yapılandırılmışsa:

~~~powershell
7z x .\Outcomia-Private-Backup.7z "-o.\outcomia-private-restore"
~~~

~~~sh
7z x Outcomia-Private-Backup.7z -o./outcomia-private-restore
~~~

Arşiv parolasını arşivden ayrı, yetkili özel kanaldan alın. Parolayı komut satırı argümanına, destek yazışmasına veya depoya yazmayın. Arşiv içindeki `backup-manifest.json` kayıt türlerini, `account-inventory.json` hesap durumunu ve `synthetic-demo-logins.json` doğrulanmış sentetik girişleri açıklar.

## 2. PostgreSQL’i geri yükleyin

1. PostgreSQL 17 veya uyumlu daha yeni bir PostgreSQL istemcisi ve sunucusu hazırlayın. Kaynak uygulamanızı durdurmanız gerekmez.
2. Yeni ve boş bir hedef veritabanı açın. Taşıma başarılı olana kadar herhangi bir mevcut veritabanını hedef olarak kullanmayın.
3. Parolayı istemci sorunca girin. Aşağıdaki kullanıcı ve bağlantı adlarını kendi yetkili hedefinizle uyarlayın.

PowerShell:

~~~powershell
$env:PGHOST = '127.0.0.1'
$env:PGPORT = '5432'
$env:PGUSER = 'outcomia'
createdb outcomia_restored
pg_restore --dbname=outcomia_restored --exit-on-error --single-transaction --no-owner --no-privileges .\outcomia-private-restore\Outcomia-Private-Backup\outcomia-postgresql.dump
~~~

macOS/Linux:

~~~sh
export PGHOST=127.0.0.1 PGPORT=5432 PGUSER=outcomia
createdb outcomia_restored
pg_restore --dbname=outcomia_restored --exit-on-error --single-transaction --no-owner --no-privileges ./outcomia-private-restore/Outcomia-Private-Backup/outcomia-postgresql.dump
~~~

4. Uygulama klasöründe PowerShell için `.\setup.ps1 -Mode restore`, macOS/Linux için `sh setup.sh --mode restore` çalıştırın.
5. `.env` içindeki yeni `SECRET_KEY` değerini koruyun. `DATABASE_URL` veya `POSTGRES_*` alanlarıyla uygulamayı **outcomia_restored** hedefine bağlayın.
6. Sanal ortam Python’uyla `python manage.py showmigrations`, `python manage.py migrate --plan`, `python manage.py migrate --noinput`, `python manage.py check --database default` ve `python manage.py database_stats` çalıştırın. Döküm yabancı anahtar denetimleriyle geri yüklenir.
7. Uygulamayı çalıştırın. Özel envanterden yetkili bir öğrenci, öğretim elemanı, bölüm başkanı ve yöneticiyle giriş yapın. Ders, not ve çıktı eşleme toplamlarını `backup-manifest.json` ile karşılaştırın. Geçiş sonrası uygulama yeni giriş ister. Hesap parolaları ve ilişkiler korunur.

## 3. Yetkili SQLite kopyası bulunursa

Bu teslimde geri yüklenebilir SQLite dosyası yoktur. İleride yetkilendirilmiş bir SQLite yedeği sağlanırsa onu uygulama dışında yeni bir dosya yoluna çıkarın. `.env` içinde `DATABASE_URL` ile `POSTGRES_HOST` alanlarını boş bırakıp `OUTCOMIA_SQLITE_PATH` değerini o dosyaya ayarlayın. Mevcut SQLite dosyasının üzerine yazmadan önce yeni yoldaki kopyada `manage.py migrate --plan` ve `manage.py check` çalıştırın.

## 4. Medya ve sonraki yedekler

Bu projede kalıcı bir medya dizini yapılandırılmamış. Syllabus sürümleri PostgreSQL kayıtlarının parçasıdır. Uygulama ve şema değişikliklerinden önce `pg_dump --format=custom` ile yeni yedek alın ve ayrı bir veritabanına geri yükleyerek doğrulayın. Çalışan SQLite veritabanları için SQLite backup API veya `.backup` kullanın. Doğrulama tamamlanınca geçici açık kopyaları, ilgili saklama politikanız doğrultusunda kaldırın.

