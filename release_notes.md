# Control Valve Sizing v3.7.0

IEC 60534 / ISA tabanlı kontrol vanası boyutlandırma uygulaması.

> Geçmiş sürümlerin what's new ve release notları: [CHANGELOG.md](CHANGELOG.md) veya [docs/releases/](docs/releases/index.md)

## Bu sürümde yeni

### Geliştirilmiş 2D Eksenel Akış Kesiti (CFD Simülasyonu)
- **Kalibre Renk Ölçeği & Eksenel Profil**: Aktif katmana duyarlı (`velocity` m/s, sıvıda $P_v$ işaretçili `pressure` bar(a), `mach`) kalibre renk ölçeği ile senkronize **Statik Basınç $P(x)$ / Tepe Hız $|V|(x)$** profil grafiği (`#flow2d-profile`, `Sit`/`VC` işaretçileri ve $P(x) \le P_v$ kavitasyon bölgesi dolgu vurgusu) eklendi; iki kanvas arasında senkron imleç ve HUD sağlandı.
- **CAD Kesiti & Akış Katmanları**: 45° taralı boru et kalınlığı, flanş yakaları, vana mili, kafesli trim (`angle_cage`) port slotları, giriş yönü okları, RK2 orta nokta akım çizgileri, hız vektörü katmanı, 5 noktalı kuyruklu parçacık izleri ve kavitasyon mikro-kabarcıkları eklendi; Oynat/Duraklat, kompozit PNG dışa aktarma (`flow_2d_cfd_<tip>.png`), `Mach_max` ve `Re₁` metrikleri eklendi (`flow_2d_model.py`, `webapp/flow_2d_viewer.js`).

### 3D Vana Geometri Çeşitliliği & 3 Fazlı Denetim Düzeltmeleri
- **3D Vana Modelleri (`valve_3d.py`)**: `"globe"` modeli için 8 parçalı uyumluluk korunurken `"butterfly"`, `"ball"` ve `"angle_cage"` için özgün 3D geometriler, akış yönü oku, Webapp'te DN ölçekleme ve `webglcontextrestored` kurtarma eklendi.
- **Hesaplama Motorları & Termodinamik**: Ters globe/angle_cage 2D klape kinematiği, sıkıştırılabilir boğulmuş $P_{vc}$ / ses hızı sınırları, `Ammonia` / saf H₂-He J-T kuralı, süperkritik CO₂ faz teşhisi, sıvıda `Pv`/`Pc` ve `FL`/`Fd` koruma sınırları, `cavitation_severity` (`sigma <= 1.0`), `design_split_range_valves` (`required_cv` bazlı), çok kademeli kavitasyon üst sınırı (12), ASME B16.34 yüksek sıcaklık MAWP düşümü ve `reporting.py` 4 noktalı eğri + tembel `FPDF` içe aktarımı düzeltildi.
- **API, Başlatıcı & Arayüzler**: Pure ASGI güvenlik/boyut ara katmanı, `project_io.py` özyinelemeli `NaN`/`Infinity` engeli, Desktop/Streamlit/Webapp tutarlılığı, açık tema kontrastı, WCAG/ARIA erişilebilirliği ve canlı tarayıcıda doğrulanan `390x844` sıfır yatay taşmalı mobil düzen sağlandı (`Service Worker cvs-static-v9`).

### Test ve Doğrulama
- **Pytest**: 802/802 test %100 başarılı (%94.71 toplam kapsama, `flow_2d_model.py` %100) + JS birim testleri (2/2) + `verify_50_scenarios.py` (52/52) + `verify_scenarios.py` (12/12) + `ruff` ve `mypy` temiz + canlı tarayıcı doğrulaması.

---

## İndirilen Paketler ve Kurulum

| Sürüm / Paket | Platform | Dosya |
|---|---|---|
| **Web UI Disk İmajı** | macOS (Apple Silicon M1+) | `ControlValveSizing_Web_macos_arm64_<version>.dmg` |
| **Web UI Kurulum Sihirbazı** | Windows (x86_64) | `ControlValveSizing_Web_Setup_<version>.exe` |
| **Web UI Taşınabilir** | Windows (x86_64) | `ControlValveSizing_Web_windows_x86_64_<version>.zip` |
| **Web Konteyner (Docker)** | Linux / Container | `ghcr.io/sledgehammer-dev12/control-valve-sizing:<version>` |

### Windows Notları
- `.exe` kurulum dosyasını çalıştırın ve kurulum sihirbazını izleyin.
- İmzasız açık kaynak paket olduğu için **SmartScreen "More info → Run anyway"** uyarısı verebilir.
