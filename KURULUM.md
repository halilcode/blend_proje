# Outcomia kurulumu

## 1. En kısa kurulum

Python 3.12 veya üstü gerekir. Terminalde sırayla:

~~~sh
git clone https://github.com/halilcode/blend_proje
~~~

~~~sh
cd blend_proje
~~~

~~~sh
python -m venv .venv
~~~

~~~sh
source .venv/bin/activate        # Windows: .venv\Scripts\activate
~~~

~~~sh
pip install -r requirements.txt
~~~

~~~sh
python manage.py migrate
~~~

~~~sh
python manage.py seed_role_demo  # örnek dersler, notlar ve dört rol
~~~

~~~sh
python manage.py runserver
~~~

http://127.0.0.1:8000 adresini açın. Yerel demo hesaplarının parolası `outcomia-demo-2026`:

| Kullanıcı | Rol |
|---|---|
| `elif`, `can`, `deniz`, `mert` | Öğrenci |
| `hoca` (CSE 311), `hoca2` (CSE 321) | Öğretim üyesi |
| `bolum_baskani` | Bölüm başkanı |
| `admin` | Sistem yöneticisi |

Parolayı değiştirmek için komuttan önce `OUTCOMIA_ROLE_DEMO_PASSWORD` tanımlayın. Canlı ortamda bu değişken zorunludur.

## PostgreSQL ve cache ile çalıştırma

Varsayılan kurulum SQLite kullanır. Materialized view yalnızca PostgreSQL'de vardır, bu yüzden demo ve veri sistemleri bölümü için PostgreSQL önerilir.

- **Kendi bilgisayarınızda:** [PostgreSQL](https://www.postgresql.org/download/) kurun, sonra `python scripts/use_postgres.py` çalıştırın. Veritabanını, tabloları ve demo hesaplarını oluşturur, cache'i açar. SQLite'a dönmek için `.env` dosyasını silin.
- **Docker veya Codespaces'te:** `docker compose up --build` PostgreSQL, Redis ve siteyi birlikte başlatır.

## 2. Hazır kurulum betikleri

`setup.ps1 -Mode fresh -Demo` (Windows) ve `sh setup.sh --mode fresh --demo` (macOS/Linux) aynı işi yapar, `.env` dosyasını da oluşturur. Bu yolda örnek hesaplar `demo-student`, `demo-instructor-1`, `demo-head` ve `demo-admin` olur, parolayı siz belirlersiniz.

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
python3 -m venv .venv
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
| Django kurulumu Python sürümünü reddediyor | `python --version` ile 3.12 veya üstünü kullandığınızdan emin olun. |
| PostgreSQL bağlantı hatası | Hizmetin çalıştığını ve host, port, kullanıcı, parola ile veritabanı adının uyumlu olduğunu kontrol edin. |
| `relation does not exist` | Doğru veritabanını seçip `python manage.py migrate` çalıştırın. Geri dönüş için önce RESTORE.md sırasını uygulayın. |
| Port zaten kullanımda | `.\start.ps1 -Port 8769` veya `sh start.sh 8769` kullanın. |
| Statik dosyalar üretimde eksik | `python manage.py collectstatic --noinput` çalıştırın ve build logunu kontrol edin. |
| CSRF veya host hatası | Tam HTTPS origin’ini `CSRF_TRUSTED_ORIGINS`, yalnızca alan adını `ALLOWED_HOSTS` içine ekleyin. |

