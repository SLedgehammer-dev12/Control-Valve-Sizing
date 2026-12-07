# Control Valve Sizing v3.6.0

IEC 60534 / ISA tabanlı kontrol vanası boyutlandırma uygulaması.

> Geçmiş sürümlerin what's new ve release notları: [CHANGELOG.md](CHANGELOG.md) veya [docs/releases/](docs/releases/index.md)

## Bu sürümde yeni

### Üretici Bültenleriyle Doğrulanmış Vana Katalogları (`vendor_catalog.py`)
- **Satır Bazlı $C_v$ / $F_L$ / $x_T$ Güncellemeleri**: Masoneilan (Camflex II 35002 & 21000), SAMSON (Type 3241 T 8012/T 8015), ARCA (ECOTROL 8C/6N), Flowserve Valtek (Mark One), Valmet/Neles (G-Series, R-Series, Neldisc), Fisher (8560/8580 CL150) ve WuZhong (HCB/CV3000) katalogları güncel teknik bültenlere göre güncellendi.
- **Geometrik DN250–DN1000 Ölçekleme & Küçük Çaplar**: Döner vanalarda kaybolan DN250/DN300 boyutları ve fiziksel olmayan $C_v$ sıçramaları geometrik $DN^2$ ölçeklemesiyle giderildi; DN15/DN20 boyutları, `default_characteristic`, `rangeability` ve `"USA / Global"` / `"Europe / Global"` bölge filtreleri eklendi.

### Hesaplama Motorları & Mühendislik Doğruluğu
- **ISA-20 PSV & API 14E Düzeltmeleri**: `datasheet_isa20.py` ↔ `safety_piping.py` anahtar uyuşmazlığı giderildi (H₂ ve yüksek basınçlı buhardaki 3×–4× eksik PSV yükü düzeltildi); API 14E kontrolü çıkış yoğunluğu ($\rho_2$) ve iki fazlı flashing hızıyla hizalandı.
- **Buhar, Flashing & Termodinamik**: `size_steam_valve` alt-soğutulmuş/süperkritik koruması + `fp > 0`, entegre Clausius-Clapeyron + $T_2$ buhar yoğunluğu, CoolProp viskozite izolasyonu & `@lru_cache` kopya güvenliği, ASME B16.34 malzeme bazlı MAWP / WCB MDMT uyarıları ve ANSI/FCI 70-2 Sınıf VI kabarcık tablosu, J-T H₂ işareti, Schedule 40 et kalınlığı ve gerçek gaz ses hızı ($Z$) eklendi.

### 3D Görünüm, 2D CFD, API & Kullanıcı Arayüzleri
- **3D & 2D Görselleştirme**: `valve_3d.py` `_sphere` üçgenleme/normal ve `_cylinder` kapak normalleri düzeltildi; `/api/valve-mesh` DN1000'e çıkarıldı; Three.js `BoxGeometry` bellek sızıntısı ve `webglcontextlost` koruması ile `flow_2d_viewer.js` ekran dışı 60 FPS duraklatması (`IntersectionObserver`) eklendi.
- **Web, Masaüstü & Streamlit**: Web UI'daki `NaN kN` aktüatör itme hatası, flashing/kavitasyon servis ayrımı, `#diag-jt`, proje JSON `Pv`/`Pc` birim dönüşümü, açık tema kontrastı + WCAG `:focus-visible`/ARIA, Safari preset filtresi, Desktop `readonly`/kayıt/debounce ve Streamlit `<= 0 bar(g)` gösterge basıncı düzeltildi.

### Test ve Doğrulama
- **Pytest**: 796/796 test %100 başarılı + JS birim testleri (2/2) + `ruff check .` 0 hata.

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
