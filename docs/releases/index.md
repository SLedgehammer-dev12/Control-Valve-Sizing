# Release Notları — Dizin

Control Valve Sizing sürümlerinin what's new ve release notları. Her sürüm kendi dosyasında saklanır;
`release_notes.md` (repo kökü) güncel sürümün GitHub Release body'sidir.

| Sürüm | Tarih | Öne Çıkanlar |
|---|---|---|
| [v3.9.0](../../release_notes.md) | 2026-12-20 | 3D Kesit/Şeffaf/Katı gövde, hareketli iç trim, canlı 3D iç akış çizgileri/parçacıkları ve stüdyo PBR aydınlatma |
| [v3.8.0](v3.8.0.md) | 2026-12-19 | C¹-sürekli 2D CFD akış modeli, Lamb–Oseen girdapları, canlı açıklık kaydırıcısı, radyal u(r) kesiti ve boğulmuş şok elmasları |
| [v3.7.0](v3.7.0.md) | 2026-12-19 | Geliştirilmiş 2D CFD kesit görselleştirmesi, 4 vana tipi 3D geometri ve 3 fazlı derin denetim düzeltmeleri |
| [v3.6.0](v3.6.0.md) | 2026-12-07 | Kapsamlı denetim düzeltmeleri (PSV/IEC/CoolProp/3D/UI) ve üretici bültenleriyle doğrulanmış katalog Cv tabloları |
| [v3.5.4](v3.5.4.md) | 2026-12-02 | Standartlara uygun gaz EOS modelleri (HEOS, Peng-Robinson, SRK, Auto, bileşim duyarlı İdeal), JT/doygunluk model uyumu |
| [v3.5.3](v3.5.3.md) | 2026-12-02 | 5 fazlı mühendislik/kavitasyon/buhar, tarayıcı birim/CFD/ISA-20, masaüstü/API güvenlik ve test iyileştirmeleri |
| [v3.5.2](v3.5.2.md) | 2026-10-26 | Peng-Robinson VLE flash yoğuşma, dinamik hesaplama optimizasyonu, interaktif parametre info modalı |
| [v3.5.1](v3.5.1.md) | 2026-10-26 | Gaz/buhar IEC 60534-2-1 giriş basıncı düzeltmesi, Windows uvicorn isatty launcher fix |
| [v3.5.0](v3.5.0.md) | 2026-10-25 | 40" vana katalogları, 2D CFD gradyan ve boru ölçeklendirmesi, 11 UI/UX sezgisel iyileştirme |
| [v3.4.0](v3.4.0.md) | 2026-10-23 | Bağımsız Web paketleri (.dmg/.exe), küresel katalog (Masoneilan, Flowserve, IMI, WZI, Azbil), split-range |
| [v3.3.4](v3.3.4.md) | 2026-10-21 | Proje round-trip, Pv/Pc, 3D, CSP/API sertleştirme |
| [v3.2.0](v3.2.0.md) | 2026-08-20 | Hesaplama doğrulama paketi (12 senaryo, 12/12 PASS) |
| [v3.1.0](v3.1.0.md) | 2026-08-18 | Sektör birim seçicileri, canlı hesaplama, Windows + macOS release pipeline |
| [v3.0.0](v3.0.0.md) | 2026-08-18 | IEC benchmark'ları, gürültü/aktüatör, açıklık & marj, flashing Cv, vana spec & trim |
| [v2.0.0](v2.0.0.md) | 2026-05-18 | `SizingResult` dataclass, steam IEC hizalaması, `_size_iteration()`, LRU cache |
| [v1.1.0](v1.1.0.md) | 2026-07-01 | 22 bug fix, gürültü/aktüatör entegrasyonu, IEC kavitasyon |
| [v1.0.0](v1.0.0.md) | 2026-06-05 | İlk sürüm: liquid/gas/steam sizing, CoolProp, Fisher katalog, dual UI |

## Yayın Tarihçesi

- **v3.1.0+** sürümleri GitHub Actions ile **Windows (x86_64)** ve **macOS (Apple Silicon/arm64)** için
  PyInstaller paketleri olarak derlenip yayınlanır (`ControlValveSizing_windows_x86_64.zip`,
  `ControlValveSizing_macos_arm64.zip`).
- **v1.0.0 / v1.1.0** yalnızca Windows için tek `.exe` ile yayınlanmıştır.
- **v2.0.0 / v3.0.0** kaynak sürümlerdir; paketlenmiş ikili dosya yayınlanmamıştır.

## Paket Kurulum Notları

- Windows: ZIP'i açın, `ControlValveSizing.exe`'yi çalıştırın. İmzasız olduğu için SmartScreen
  **"More info → Run anyway"** isteyebilir.
- macOS: `.app`'i `/Applications`'a taşıyın; noter onayı olmadığı için ilk açılışta karantina bayrağını
  kaldırın: `xattr -dr com.apple.quarantine "/Applications/ControlValveSizing.app"`