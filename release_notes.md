# Control Valve Sizing v3.9.0

IEC 60534 / ISA tabanlı kontrol vanası boyutlandırma uygulaması.

> Geçmiş sürümlerin what's new ve release notları: [CHANGELOG.md](CHANGELOG.md) veya [docs/releases/](docs/releases/index.md)

## Bu sürümde yeni

### 3D Vana Modeli (Three.js & Plotly) — Kesit/Şeffaf Gövde, İç Trim & Canlı İç Akış
- **Kesit, Şeffaf ve Katı Gövde Modları (`webapp/valve_3d_fx.js`, `webapp/app.js`, `webapp/index.html`, `webapp/styles.css`)**: `#card-valve-3d` üzerine `Kesit` / `Şeffaf` / `Katı` görünüm anahtarı, `Akış` aç/kapa ve `↺` kamera sıfırlama kontrolleri eklendi. Tüm 4 vana tipi (`globe`, `butterfly`, `ball`, `angle_cage`) için açıklık kaydırıcısı (`#flow2d-opening`) ile senkron hareket eden iç trim (`Sit Halkası`, parabolik `İç Klape`/piston, PTFE yataklar ve döner küresel geçiş) eklendi (`Service Worker cvs-static-v14`, `/valve_3d_fx.js`).
- **Canlı 3D İç Akış Çizgileri & Parçacıklar**: 7 renk kodlu `TubeGeometry` akım çizgisi ve 140 `InstancedMesh` akış parçacığı, boğaz hızlanması ve kavitasyon/flaşlama/tıkanma rejim etiketleriyle (`.v3d-regime-pill`) 3D boru içinden geçirildi; ekran dışı, gizli sekme ve `prefers-reduced-motion` durumlarında otomatik duraklatma sağlandı.
- **Stüdyo PBR Aydınlatma & CAD Gölgelendirme**: `42°` kenar koruma açılı normaller (`buildCreasedNormals`), dış ağsız sentetik stüdyo `PMREMGenerator` yansıma haritası, parça bazlı PBR materyaller ve `ACESFilmicToneMapping` uygulandı.
- **Streamlit Plotly 3D Yükseltmesi (`valve_3d.py`, `app_web.py`)**: `build_valve_figure()` fonksiyonuna geriye dönük uyumlu `view_mode` (`cutaway` / `xray` / `solid`), `opening_pct`, `show_flow` akım çizgileri ve gelişmiş metalik ışık eklendi; `tab_model` sekmesine vana tipi ve görünüm modu kontrolleri eklendi.

### Test ve Doğrulama
- **Pytest & Node**: 807/807 Python testi %100 başarılı (%94.67 toplam kapsama, `valve_3d.py` %98) + 9/9 Node birim testi + `ruff` ve `mypy` temiz + Three.js ve Streamlit canlı tarayıcı WebGL doğrulaması.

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
