import pytest

from urun_bulucu import config


@pytest.fixture(autouse=True)
def _eksik_arama_araligi_kapali(monkeypatch):
    """Testler bugünün tarihine göre kayıt üretir; gerçek PAZAR_EKSIK_ARALIK (belirli günlerde yapılmış
    kayıtların yeniden aranması) sonuçları güne bağlı kılmasın. İlgili test aralığı kendisi ayarlar."""
    monkeypatch.setattr(config, "PAZAR_EKSIK_ARALIK", ("2000-01-01T00:00:00+00:00", "2000-01-01T00:00:00+00:00"))
