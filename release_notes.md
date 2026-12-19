# Control Valve Sizing v3.8.0

IEC 60534 / ISA tabanlı kontrol vanası boyutlandırma uygulaması.

> Geçmiş sürümlerin what's new ve release notları: [CHANGELOG.md](CHANGELOG.md) veya [docs/releases/](docs/releases/index.md)

## Bu sürümde yeni

### C¹-Sürekli 2D CFD Akış Modeli & Gerçekçi Lamb–Oseen Girdapları
- **Flanş Geçişlerinde Tam Süreklilik (`flow_2d_model.py`)**: Giriş/çıkış flanşlarındaki parçalı denklem atlamaları kaldırılarak analitik boru eğimi (`_pipe_radius_and_slope`) ve birleşik $C^1$-sürekli `_point_physics(...)` alanına geçildi; pürüzsüz Mach/kavitasyon renk haritaları ve `180×64` yüksek çözünürlüklü web ızgarası eklendi.
- **Lamb–Oseen Resirkülasyon Girdapları**: Globe ve Ball için klape arkasında CCW girdap, Butterfly için ters yönlü dönen ikiz Kármán girdapları, `angle_cage` için ana gövde girdap bastırması ve ani genişlemede ($r_2 > 1.22 \, r_{\text{dn}}$) difüzör köşe girdapları (`vortex_cores`) eklendi. Kapalı dönüş oklarıyla girdap halkaları (`drawVortices`), girdapta dönüp akıma katılan lavanta parçacıklar ve engelleri sıyırarak baştan sona (`x_inlet → x_outlet`) ilerleyen RK2 parçacık/akım çizgisi adımlaması (`webapp/flow_2d_viewer.js`, `Service Worker cvs-static-v13`) sağlandı.

### Etkileşimli 2D Analiz & Süpersonik Şok Görselleştirmesi
- **Canlı Açıklık (%) Önizleme Kaydırıcısı (`#flow2d-opening`)**: Hesaplama girdilerini bozmadan 2D CFD kesiti ve 3D vana açıklığını canlı sürükleyip `↺ Hesaba Dön` düğmesiyle sıfırlama eklendi (`webapp/app.js`).
- **Radyal Hız Profili $u(r)$ (`#flow2d-radial`)**: Eksenel profil yanına yerleşen kesit grafiğiyle ileri yönlü jet (`u > 0`, camgöbeği) ve girdap geri akışı (`u < 0`, mor) varsayılan `VC` konumunda veya imlecin gezindiği herhangi bir $X$ kesitinde canlı çizilir.
- **Boğulmuş Gaz/Buhar Şok Elmasları (`shock_nodes`)**: Prandtl–Pack hücre aralığına göre sönümlenen süpersonik şok düğümleri, altın şok elması kafesleri (`"Şok Elmasları (M > 1)"`) ve `#flow2d-chip-shock` göstergesi eklendi.

### Test ve Doğrulama
- **Pytest**: 805/805 test %100 başarılı (%94.76 toplam kapsama, `flow_2d_model.py` %100) + JS birim testleri (2/2) + ESM ayrıştırma + `ruff` ve `mypy` temiz + canlı tarayıcı doğrulaması.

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
