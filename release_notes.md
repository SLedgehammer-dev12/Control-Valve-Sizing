# Control Valve Sizing v3.5.3

IEC 60534 / ISA tabanlı kontrol vanası boyutlandırma uygulaması.

> Geçmiş sürümlerin what's new ve release notları: [CHANGELOG.md](CHANGELOG.md) veya [docs/releases/](docs/releases/index.md)

## Bu sürümde yeni

### Mühendislik & Termodinamik Doğruluk Düzeltmeleri
- **Kavitasyon & Flashing Sınıflandırması**: `two_phase.cavitation_severity()` eşikleri ISA-RP75.23 ile hizalandı; `trim_guidance.evaluate_cavitation_severity()` içinde `P2 <= Pv` flashing kontrolü eklenerek flashing servislerine yanlışlıkla çok kademeli anti-kavitasyon trim önerilmesi engellendi.
- **Termodinamik & Buhar Motoru**: `thermo.Chemical.Cp` 1000× birim şişirme hatası giderildi; `get_gas_saturation_info()` için kütle→mol kesri dönüşümü ve baskın bileşen seçimi eklendi; `size_steam_valve()` içinde `fp` ölçeklemesi, doymuş buhar (`Q=1.0`) ve alt-soğutulmuş/ıslak buhar uyarısı eklendi.
- **Aktüatör, Multi-Case & PSV Güvenliği**: `select_actuator` güvenlik marjı `min(open, close)` itkisine göre düzeltildi ve `DA-350` stroku `80 mm`'ye çıkarıldı; `size_multicase` tüm çalışma durumlarında taşma kontrolüne geçirildi.

### Tarayıcı Web UI, Masaüstü ve API Güvenlik Sertleştirmesi
- **Web UI (`webapp/`)**: `kPa_a`/`MPa_a`/`atm_a` basınç dönüşümleri, ΔP rozeti ve buhar faz kontrolü birim değişimlerine senkronize edildi; 2B CFD simülasyonunda gaz/buhar gerçek hacimsel debisi, ISA-20 akışkan/servis alanları, çoklu-durum debi dönüşümleri, proje kaydet/aç şeması, yapışkan sonuç çubuğu ve CSP uyumu düzeltildi.
- **Masaüstü & Streamlit**: `app_desktop.py` üretici değişiminde `FL`/`Fd`/`xT` katsayılarını otomatik günceller; `app_web.py` 3B marj yüzeyi ölçeği ve faz kontrolleri API ile hizalandı.
- **API & Çekirdek Korumaları**: `NaN`/`Inf`/`P<=0` sınır doğrulamaları, 1 MB chunked gövde ve 512 KB proje içe aktarma boyut limitleri, ISA-20 HTML/Excel formül enjeksiyon koruması eklendi.

### Test ve Doğrulama
- **Pytest**: 786/786 test %100 başarılı (**%94.20** toplam kapsama) + JavaScript birim testleri (`node --test`).
- **Bağımsız IEC Doğrulama (`verify_scenarios.py`)**: 12/12 senaryo %100 başarılı.
- **Endüstriyel Tesis Doğrulama (`verify_50_scenarios.py`)**: 52/52 senaryo %100 başarılı.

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
