# Control Valve Sizing v3.5.4

IEC 60534 / ISA tabanlı kontrol vanası boyutlandırma uygulaması.

> Geçmiş sürümlerin what's new ve release notları: [CHANGELOG.md](CHANGELOG.md) veya [docs/releases/](docs/releases/index.md)

## Bu sürümde yeni

### Standartlara Uygun Gaz Durum Denklemleri (EOS)
- **Seçilebilir EOS Modelleri**: `HEOS (ISO 20765-2 / GERG-2008)`, `Peng-Robinson (PR-EOS)`, `Soave-Redlich-Kwong (SRK-EOS)`, kademeli `Otomatik (HEOS → PR → SRK → İdeal)` ve `İdeal Gaz (Z=1)` tüm arayüzlere (`webapp`, Masaüstü, Streamlit) ve API'ye eklendi.
- **Yüksek H₂ & Sentez Gazı Desteği**: `H2-NG %50 (blend)`, `Sentez Gazi (Syngas)` ve `H2-CO2` karışımları artık `PR` / `SRK` üzerinden gerçek gaz olarak yakınsıyor ve boyutlandırılıyor.
- **Bileşime Duyarlı İdeal Gaz (`Z=1`)**: Sabit `k=1.4` varsayımı yerine bileşen molar ısı kapasitelerinden ($C_p/C_v$) bileşime göre özgül ısı oranı hesaplanıyor.

### Termodinamik Tutarlılık & Arayüz İyileştirmeleri
- **Joule-Thomson & Doygunluk Senkronizasyonu**: Seçilen `gas_model` artık karışım çiğ/kabarcık doygunluk noktalarına, faz teşhisine ve izentalpik Joule-Thomson düşümü hesabına da iletiliyor (`ideal` modda $\Delta T_{JT} = 0$, `pr`/`srk` modlarında kübik EOS).
- **Kriyojenik VLE Sıvı Yoğunluğu**: `flash_multicomponent_mixture()` alt sınırı `350 kg/m³` yerine `50 kg/m³` yapılarak sıvı hidrojen (`~70.8 kg/m³`) gibi kriyojenik akışkanların yoğunluğu korundu.
- **Varsayılan Model Hizalaması**: Web, Masaüstü ve Streamlit varsayılanı API ile uyumlu olarak `"auto"` (`Otomatik`) yapıldı; tüm gaz presetleri ilk seçimde hatasız çalışır.

### Test ve Doğrulama
- **Pytest**: 788/788 test %100 başarılı + `ruff` ve `mypy` kontrolleri temiz.
- **Canlı Tarayıcı Doğrulaması**: `PR`, `SRK`, `Auto` ve `Ideal` akışları canlı Webapp üzerinden test edildi.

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
