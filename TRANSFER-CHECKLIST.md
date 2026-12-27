# Outcomia devir kontrol listesi

- [ ] Kaynak ZIP teslim alındı.
- [ ] Özel yedek ve parola, yetkili ayrı kanallardan alındı.
- [ ] Her iki arşivin SHA-256 değeri `checksums.txt` ile karşılaştırıldı.
- [ ] Python 3.12+ ve proje bağımlılıkları kuruldu.
- [ ] Yerel `.env` yeni anahtarla yapılandırıldı.
- [ ] Yetkili PostgreSQL yedeği ayrı bir veritabanına geri yüklendi.
- [ ] Hesap, ders, not ve eşleme toplamları doğrulandı.
- [ ] Yetkili mevcut hesaplarla giriş yapıldı.
- [ ] Statik dosyalar ve dört rolün ekranları kontrol edildi.
- [ ] Yerel uygulama çalıştırıldı.
- [ ] GitHub deposu hazırlandı veya mevcut takım geçmişi korundu.
- [ ] Hassas dosyaların sahneye alınmadığı `git diff --cached --name-only` ile kontrol edildi.
- [ ] Üretim PostgreSQL, statik dosya ve HTTPS ayarları yapılandırıldı.
- [ ] Yayın alıcı geliştirici tarafından tamamlandı ve sağlık kontrolü çalıştı.

Windows: `Get-FileHash .\Outcomia-Full-Project.zip, .\Outcomia-Private-Backup.7z -Algorithm SHA256`

Linux: `sha256sum -c checksums.txt`

macOS: `shasum -a 256 -c checksums.txt`

