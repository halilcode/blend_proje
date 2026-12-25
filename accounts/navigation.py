"""The site menu. A new screen is added here once and appears in the menu and on the home page."""

from dataclasses import dataclass

from .models import User

ADMIN = User.Role.ADMIN
HEAD = User.Role.DEPARTMENT_HEAD
INSTRUCTOR = User.Role.INSTRUCTOR
STUDENT = User.Role.STUDENT


@dataclass(frozen=True)
class MenuItem:
    label: str
    url_name: str
    description: str
    roles: tuple


MENU = [
    MenuItem("Derslerim", "academics:course_list",
             "Öğrenme çıktılarını, değerlendirmeleri ve ağırlıkları düzenle.", (INSTRUCTOR,)),
    MenuItem("Not girişi", "grading:grade_entry",
             "Notları tabloda gir ya da dosyadan yükle.", (INSTRUCTOR,)),
    MenuItem("Raporlar", "reports:index",
             "Dönemin ders × PO ortalamalarını incele.", (HEAD,)),
    MenuItem("Katkı matrisi", "reports:contributions",
             "Derslerin program çıktılarına katkısını (1–5) düzenle.", (HEAD,)),
    MenuItem("Bildirimler", "notifications:index",
             "Açıklanan notlarını gör.", (STUDENT,)),
    MenuItem("Öğrenci aktarma", "accounts:obs_import",
             "OBS'den alınan öğrenci ve ders kayıt dosyasını yükle.", (ADMIN,)),
    MenuItem("Yönetim paneli", "admin:index",
             "Yetkin olan kayıtları tek tek görüntüle ve düzenle.", (ADMIN, HEAD, INSTRUCTOR)),
]


def menu_for(user):
    """Menu items of the signed-in user's role, in display order."""
    if not user.is_authenticated:
        return []
    return [item for item in MENU if user.role in item.roles]
