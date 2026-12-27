# Outcomia kurulumu

## 1. Projeyi açın

`Outcomia-Full-Project.zip` dosyasını çıkarın. VS Code’da **File → Open Folder** ile içinde `manage.py` bulunan **Outcomia** klasörünü açın. Proje Python **3.14.x** ile çalışır. Node.js kurulumu gerekmez.

## 2. Sıfırdan geliştirme kurulumu

Windows PowerShell’de ZIP’in çıkarıldığı dizinden:

~~~powershell
Set-Location .\Outcomia
python --version
powershell -NoProfile -ExecutionPolicy Bypass -File .\setup.ps1 -Mode fresh -Demo
powershell -NoProfile -ExecutionPolicy Bypass -File .\start.ps1
~~~

macOS/Linux terminalinde:

~~~sh
cd Outcomia
python3.14 --version
sh setup.sh --mode fresh --demo
sh start.sh
~~~

`-Demo` veya `--demo`, uygulama size yeni bir sentetik parola sorduktan sonra örnek ders, not ve dört rolü açar. Parola girişi ekrana yazılmaz. Boş veritabanı istiyorsanız demo seçeneğini çıkarın. Kurulum, sanal ortamı oluşturur, bağımlılıkları yükler, `.env` dosyasına yerel anahtar üretir ve boş veritabanına geçişleri uygular. Dolu bir hedef bulduğunda durur.

[http://127.0.0.1:8000/accounts/login/](http://127.0.0.1:8000/accounts/login/) adresini açın. Demo kurulumunda `demo-student`, `demo-instructor-1`, `demo-head` veya `demo-admin` ile kurulumda verdiğiniz yeni parolayı kullanın.

## 3. Sanal ortamı elle kurma

Windows PowerShell:

~~~powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
python scripts/configure_local.py --mode fresh --demo
python manage.py runserver 127.0.0.1:8000
~~~

Aktivasyon betiği kısıtlıysa `.\.venv\Scripts\python.exe` ile aynı komutları çalıştırabilirsiniz.

macOS/Linux:

~~~sh
python3.14 -m venv .venv
. .venv/bin/activate
python -m pip install -r requirements.txt
python scripts/configure_local.py --mode fresh --demo
python manage.py runserver 127.0.0.1:8000
~~~

## 4. Veritabanı ve ortam değişkenleri

SQLite yerel varsayılandır ve ilk geçişte oluşur. PostgreSQL kullanacaksanız önceden boş bir veritabanı oluşturun. `.env.example` dosyasından `.env` oluşturup yeni, rastgele bir `SECRET_KEY` tanımlayın. `DATABASE_URL` veya `POSTGRES_HOST`, `POSTGRES_PORT`, `POSTGRES_DB`, `POSTGRES_USER`, `POSTGRES_PASSWORD` grubundan birini doldurun. `DATABASE_URL` tanımlıysa önceliklidir. Dış ortamdan gelen değişkenler `.env` değerlerinin önüne geçer.

Ortam hazır olduğunda boş veritabanını `python manage.py migrate` ile kurabilirsiniz. Ardından ortamda size ait `OUTCOMIA_DEMO_PASSWORD` varsa `python manage.py seed_demo` sentetik veri ekler. Docker Compose kullanıyorsanız `.env` içindeki `SECRET_KEY` ve `POSTGRES_PASSWORD` alanlarını ayarlayıp `docker compose up --build` çalıştırın.

## 5. Mevcut veritabanını geri yükleme

Windows’ta `.\setup.ps1 -Mode restore`, macOS/Linux’ta `sh setup.sh --mode restore` çalıştırın. Bu mod bağımlılıkları ve ortam dosyasını hazırlar. Geri yükleme ve geçiş sırası için [RESTORE.md](RESTORE.md) dosyasını kullanın. Özel yedekteki mevcut yetkili hesaplar kendi parolalarıyla giriş yapar.

## 6. Sık karşılaşılan sorunlar

| Belirti | Kontrol |
|---|---|
| Django kurulumu Python sürümünü reddediyor | `python --version` veya `python3.14 --version` ile 3.14.x kullandığınızdan emin olun. |
| PostgreSQL bağlantı hatası | Hizmetin çalıştığını ve host, port, kullanıcı, parola ile veritabanı adının uyumlu olduğunu kontrol edin. |
| `relation does not exist` | Doğru veritabanını seçip `python manage.py migrate` çalıştırın. Geri dönüş için önce RESTORE.md sırasını uygulayın. |
| Port zaten kullanımda | `.\start.ps1 -Port 8769` veya `sh start.sh 8769` kullanın. |
| Statik dosyalar üretimde eksik | `python manage.py collectstatic --noinput` çalıştırın ve build logunu kontrol edin. |
| CSRF veya host hatası | Tam HTTPS origin’ini `CSRF_TRUSTED_ORIGINS`, yalnızca alan adını `ALLOWED_HOSTS` içine ekleyin. |

