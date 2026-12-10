<div align="center">
  <img src="assets/icon.png" alt="PSX Auto-Helper Icon" width="96" />
  <h1>PSX Auto-Helper</h1>
  <p><strong>Smart Multi-Drive Local Proxy for PS4 &amp; PS5 Game Data (.pkg &amp; .json)</strong></p>
  <p><em>Powered by RezaHafezi</em></p>

  <p>
    <a href="https://rezahafezii.github.io/psx-auto-helper/"><strong>🌐 Official Website</strong></a> ·
    <a href="https://rezahafezii.github.io/psx-auto-helper/fa/"><strong>وب‌سایت فارسی</strong></a> ·
    <a href="README.md"><strong>English</strong></a> ·
    <a href="README.fa.md"><strong>فارسی (Persian)</strong></a>
  </p>

  <p>
    <img src="https://img.shields.io/badge/Platform-Windows%2010%2F11-0078D6?style=flat-square&logo=windows" alt="Windows" />
    <img src="https://img.shields.io/badge/Consoles-PS4%20%7C%20PS5-003791?style=flat-square&logo=playstation" alt="PS4 & PS5" />
    <img src="https://img.shields.io/badge/Python-3.10%2B-3776AB?style=flat-square&logo=python" alt="Python" />
    <img src="https://img.shields.io/badge/License-MIT-22c55e?style=flat-square" alt="MIT License" />
  </p>

  <br />
  <img src="assets/preview.jpg" alt="PSX Auto-Helper UI Preview" width="880" />
</div>

---

## ✨ Why PSX Auto-Helper?

Traditional **PSX Download Helper** forces you to manually switch folders or hard drives every time you switch between **PS4 / PS5**, **EP / UP regions**, or external drives — and its log freezes under heavy Range requests.

**PSX Auto-Helper** solves all of that in a lightweight, standalone Windows desktop app with a dynamic PS5-inspired UI:

- **🔄 Zero Manual Folder Switching:** Automatically indexes all connected hard drives (both root directories and nested subfolders) for `.pkg` and `.json` files.
- **🔌 Plug & Play USB Drive Detection:** Plug in an external HDD and it is indexed automatically in seconds — unplug it and stale entries are cleared immediately.
- **🛡️ 100% Read-Only & Safe:** Never writes to or modifies your game data drives (0% risk to HDD health or game files).
- **⚠️ Smart Update & Corrupt File Detection:** Detects version mismatches (e.g., local `V0102` vs console requesting `V0105`) and checks file sizes against Sony servers before transferring — with **1-click Copy Links for IDM**.
- **🚀 Anti-Freeze Grouped PSX Log:** Deduplicates rapid HTTP Range requests into clean, stable rows with hit counters (`×14`), data-only filtering, and a **Pause** button.
- **🔀 1-Click Free Mode (PC Internet Bypass):** Temporarily bypass local drives to let the console download a few damaged megabytes from PC internet, then switch straight back to HDD speed with one click.
- **📴 Offline Mode:** Skip remote size checks for 0ms local LAN transfers when internet is unavailable or slow.
- **💚 Drive Health & Storage Monitor:** View real-time SMART health status, wear/error alerts, and Total / Used / Free capacity for every connected PC drive inside the **Drives** tab (zero background disk wakeups).
- **📦 Smart PS5 & PS4 Update Manager (Updates Tab):** Connect an external HDD with fresh updates to automatically compare against your archive — safely overwrites newer **PS5 (`PPSA`)** versions part-by-part with atomic `.psx_tmp` + size verification (with your explicit approval), and guides **PS4 (`CUSA`)** updates through a strict 2-step confirmation (delete old update files while keeping Base Game files 100% protected → transfer new update).
- **⏱️ Auto-Shutdown Timer (Timer Tab):** Automatically shut down or sleep your PC once PS4/PS5 data transfers finish and a configurable idle grace period expires (so it never powers off between `.pkg` parts), with live countdown and instant Cancel.
- **🌐 8-Language Instant Switcher:** Switch the entire UI on the fly between **English, فارسی (Persian), العربية (Arabic), Türkçe, Русский, 中文, Español, and Français** with automatic RTL/LTR support.
- **🖥️ Native Standalone Window:** Runs as a clean Windows desktop app (`pywebview` + WebView2) with 60fps dynamic PS5 luminous light waves — no browser tabs, no console window.

---

## 🚀 Quick Start (Windows `.exe`)

1. Download **`PSX_Auto_Helper.exe`** from the [**Releases**](../../releases) tab.
2. Double-click `PSX_Auto_Helper.exe` *(allow Windows Firewall on port `8080` if prompted)*.
3. On your **PS4 / PS5**, configure your LAN/Wi-Fi proxy:
   - **Proxy IP:** `192.168.137.1` *(or the IP shown in the top bar of the app)*
   - **Proxy Port:** `8080`
   - **DNS (Optional for offline safety):** `108.61.128.158`
4. Start installing any PS4 or PS5 game — **PSX Auto-Helper** automatically locates the exact `.pkg` / `.json` across all your hard drives!

> **Note:** Make sure the classic PSX Download Helper is closed before launching, as both use port `8080`.

---

## 🛠️ Run or Build from Source

```bash
git clone https://github.com/rezahafezii/psx-auto-helper.git
cd psx-auto-helper
pip install -r requirements.txt
python main.py
```

### Build Standalone `.exe`
```bash
python -m PyInstaller --noconfirm --onefile --windowed --clean --name PSX_Auto_Helper --icon ps30.ico --add-data "ps30.ico;." --add-data "ps30.png;." --collect-all webview --collect-all pythonnet --collect-all clr_loader main.py
```

### Run Automated Tests
```bash
python test_psx_helper.py
```

---

## ❤️ Support & Donate

If **PSX Auto-Helper** saves you time in your game shop or personal PS4/PS5 setup, please give the repo a **⭐ Star** and consider supporting ongoing development:

| Currency | Network | Wallet Address |
| :--- | :--- | :--- |
| **Bitcoin (BTC)** | BTC (Legacy) | `1KGqKK744aXCmrRJEbRMcWfZ6Sv5JPhdRk` |
| **Litecoin (LTC)** | LTC | `MEySz2udsMZCKC73Eburu5ni1Y1YVYEPzh` |

Every contribution and ⭐ star helps keep this project free and actively improved!

---

## ⚖️ Disclaimer

This project is an independent, open-source local HTTP proxy utility created for backing up and transferring legally obtained game data over a local network. It is **not** affiliated with, endorsed by, or connected to Sony Interactive Entertainment or PlayStation.

## 📄 License

Released under the [MIT License](LICENSE) — © 2026 **RezaHafezi**.
