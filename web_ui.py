import http.server
import json
import os
import socketserver
import sys
import threading
import urllib.parse
from pathlib import Path

from config import get_available_windows_drives, get_local_ips, save_config


def _get_resource_path(filename: str) -> Path:
    base = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent))
    p = base / filename
    if p.exists():
        return p
    return Path(__file__).resolve().parent / filename


DASHBOARD_HTML = r"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8" />
<meta name="viewport" content="width=device-width, initial-scale=1.0" />
<title>PSX Auto-Helper — Powered by RezaHafezi</title>
<link rel="icon" href="/favicon.ico" type="image/x-icon" />
<style>
  :root {
    --bg-deep: #040814;
    --sidebar-bg: rgba(7, 13, 28, 0.72);
    --glass: rgba(15, 29, 58, 0.44);
    --glass-hover: rgba(20, 40, 78, 0.56);
    --glass-border: rgba(118, 204, 255, 0.28);
    --glass-border-strong: rgba(125, 215, 255, 0.48);
    --text: #f3f7ff;
    --muted: #8ea2c4;
    --cyan: #19d3ff;
    --blue: #0072ff;
    --green: #22e58b;
    --amber: #ffb830;
    --red: #ff5468;
    --radius: 16px;
  }

  * { box-sizing: border-box; margin: 0; padding: 0; user-select: none; }

  html, body {
    width: 100%;
    height: 100%;
    overflow: hidden;
    background: var(--bg-deep);
    color: var(--text);
    font-family: "Segoe UI", "Vazirmatn", Tahoma, system-ui, -apple-system, sans-serif;
    font-size: 13.5px;
    -webkit-font-smoothing: antialiased;
  }

  /* Dynamic PS5 Wave Canvas */
  #ps5Canvas {
    position: fixed;
    inset: 0;
    width: 100%;
    height: 100%;
    z-index: 0;
    pointer-events: none;
  }

  .app-shell {
    position: relative;
    z-index: 1;
    display: flex;
    width: 100%;
    height: 100%;
  }

  /* Slim Left Sidebar (Model 1) */
  .sidebar {
    width: 84px;
    flex-shrink: 0;
    background: var(--sidebar-bg);
    backdrop-filter: blur(22px);
    -webkit-backdrop-filter: blur(22px);
    border-right: 1px solid rgba(115, 195, 255, 0.14);
    display: flex;
    flex-direction: column;
    align-items: center;
    padding: 18px 0;
    justify-content: space-between;
  }

  .ps-logo {
    width: 40px;
    height: 40px;
    display: flex;
    align-items: center;
    justify-content: center;
    border-radius: 11px;
    overflow: hidden;
    box-shadow: 0 0 18px rgba(0, 140, 255, 0.22);
  }
  .ps-logo img {
    width: 38px;
    height: 38px;
    object-fit: contain;
  }

  .ps-symbols {
    display: flex;
    flex-direction: column;
    align-items: center;
    gap: 9px;
    opacity: 0.22;
    font-size: 10px;
    color: #b7d2ff;
    letter-spacing: 0;
    pointer-events: none;
  }

  .nav-group {
    display: flex;
    flex-direction: column;
    align-items: center;
    gap: 5px;
    width: 100%;
  }

  .nav-btn {
    position: relative;
    width: 100%;
    background: transparent;
    border: none;
    color: var(--muted);
    display: flex;
    flex-direction: column;
    align-items: center;
    gap: 4px;
    padding: 7px 4px;
    cursor: pointer;
    transition: color 0.2s ease, transform 0.15s ease;
    font-family: inherit;
    font-size: 10.5px;
    font-weight: 500;
  }
  .nav-btn:hover { color: #dbeafe; }
  .nav-btn svg {
    width: 22px;
    height: 22px;
    stroke: currentColor;
    fill: none;
    stroke-width: 1.7;
    stroke-linecap: round;
    stroke-linejoin: round;
  }
  .nav-btn.active {
    color: #5ee2ff;
  }
  .nav-btn.active::before {
    content: "";
    position: absolute;
    left: 0;
    top: 16%;
    bottom: 16%;
    width: 3.5px;
    border-radius: 0 4px 4px 0;
    background: linear-gradient(180deg, #4ce6ff, #0072ff);
    box-shadow: 0 0 14px rgba(25, 211, 255, 0.95);
  }
  .nav-btn.active::after {
    content: "";
    position: absolute;
    inset: 4px 10px;
    border-radius: 12px;
    background: radial-gradient(circle at center, rgba(25, 211, 255, 0.22), transparent 72%);
    z-index: -1;
  }
  .nav-dot {
    position: absolute;
    top: 8px;
    right: 22px;
    width: 8px;
    height: 8px;
    border-radius: 50%;
    background: var(--amber);
    box-shadow: 0 0 8px var(--amber);
    display: none;
  }

  /* Main Area */
  .main {
    flex: 1;
    display: flex;
    flex-direction: column;
    min-width: 0;
    height: 100%;
  }

  /* Minimal Top Bar (Model 1) */
  .topbar {
    height: 70px;
    flex-shrink: 0;
    padding: 0 28px;
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: 16px;
  }

  .brand-line {
    display: flex;
    align-items: baseline;
    gap: 12px;
    min-width: 0;
  }
  .brand-title {
    font-size: 20px;
    font-weight: 600;
    letter-spacing: -0.2px;
    color: #ffffff;
  }
  .brand-author {
    font-size: 12.5px;
    color: var(--muted);
    font-weight: 400;
  }

  .top-controls {
    display: flex;
    align-items: center;
    gap: 16px;
  }

  .ip-status {
    display: flex;
    align-items: center;
    gap: 9px;
    font-family: Consolas, "Cascadia Mono", monospace;
    font-size: 13.5px;
    color: #d8e6ff;
  }
  .live-dot {
    width: 10px;
    height: 10px;
    border-radius: 50%;
    background: var(--green);
    box-shadow: 0 0 12px rgba(34, 229, 139, 0.9);
  }
  .live-dot.bypass {
    background: var(--amber);
    box-shadow: 0 0 12px rgba(255, 184, 48, 0.9);
  }

  /* PS5 Pill Toggle Switch (Hard Mode ON / Free PC-Net OFF) */
  .switch-wrap {
    display: flex;
    align-items: center;
    gap: 8px;
    cursor: pointer;
    title: "";
  }
  .switch-lbl {
    font-size: 11.5px;
    color: var(--muted);
    direction: rtl;
  }
  .ps-switch {
    position: relative;
    width: 48px;
    height: 26px;
    border-radius: 999px;
    background: rgba(255, 184, 48, 0.25);
    border: 1px solid rgba(255, 184, 48, 0.55);
    transition: all 0.25s ease;
    cursor: pointer;
    padding: 0;
  }
  .ps-switch.on {
    background: linear-gradient(90deg, #0066ff, #19b8ff);
    border-color: rgba(110, 220, 255, 0.65);
    box-shadow: 0 0 16px rgba(0, 145, 255, 0.55);
  }
  .ps-switch .knob {
    position: absolute;
    top: 3px;
    left: 3px;
    width: 18px;
    height: 18px;
    border-radius: 50%;
    background: #ffffff;
    box-shadow: 0 2px 6px rgba(0, 0, 0, 0.35);
    transition: transform 0.25s cubic-bezier(.4, 0, .2, 1);
  }
  .ps-switch.on .knob {
    transform: translateX(22px);
  }

  .btn-outline {
    background: rgba(12, 24, 48, 0.45);
    color: #e6f0ff;
    border: 1px solid rgba(150, 205, 255, 0.35);
    border-radius: 10px;
    padding: 7px 16px;
    font-size: 13px;
    font-weight: 500;
    cursor: pointer;
    font-family: inherit;
    transition: all 0.2s ease;
    backdrop-filter: blur(10px);
  }
  .btn-outline:hover {
    border-color: var(--cyan);
    background: rgba(25, 160, 255, 0.16);
    box-shadow: 0 0 14px rgba(25, 211, 255, 0.2);
  }
  .btn-primary {
    background: linear-gradient(90deg, #006eff, #0db9ff);
    color: #fff;
    border: none;
    border-radius: 10px;
    padding: 7px 15px;
    font-size: 12.5px;
    font-weight: 600;
    cursor: pointer;
    font-family: inherit;
    box-shadow: 0 0 14px rgba(0, 140, 255, 0.35);
  }
  .btn-primary:hover { filter: brightness(1.1); }
  .btn-danger {
    background: rgba(255, 84, 104, 0.14);
    color: #ff7a8a;
    border: 1px solid rgba(255, 84, 104, 0.35);
    border-radius: 9px;
    padding: 6px 12px;
    font-size: 12px;
    cursor: pointer;
    font-family: inherit;
  }
  .btn-danger:hover { background: rgba(255, 84, 104, 0.24); }

  /* Language Dropdown Menu */
  .lang-wrap {
    position: relative;
  }
  .lang-btn {
    display: inline-flex;
    align-items: center;
    gap: 6px;
    background: rgba(12, 24, 48, 0.52);
    color: #e6f0ff;
    border: 1px solid rgba(150, 205, 255, 0.32);
    border-radius: 10px;
    padding: 6px 12px;
    font-size: 12.5px;
    font-weight: 500;
    cursor: pointer;
    font-family: inherit;
    backdrop-filter: blur(12px);
    transition: all 0.2s ease;
  }
  .lang-btn:hover {
    border-color: var(--cyan);
    background: rgba(25, 160, 255, 0.16);
  }
  .lang-menu {
    position: absolute;
    top: calc(100% + 8px);
    right: 0;
    min-width: 162px;
    background: rgba(8, 17, 36, 0.94);
    border: 1px solid rgba(125, 215, 255, 0.35);
    border-radius: 12px;
    padding: 6px;
    box-shadow: 0 18px 44px rgba(0, 5, 20, 0.72);
    backdrop-filter: blur(22px);
    -webkit-backdrop-filter: blur(22px);
    display: none;
    flex-direction: column;
    gap: 2px;
    z-index: 200;
  }
  .lang-menu.open { display: flex; }
  .lang-opt {
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: 10px;
    width: 100%;
    background: transparent;
    border: none;
    color: #d6e6ff;
    padding: 7px 11px;
    border-radius: 8px;
    font-size: 12.5px;
    font-family: inherit;
    cursor: pointer;
    text-align: left;
    transition: background 0.15s ease, color 0.15s ease;
  }
  .lang-opt:hover {
    background: rgba(25, 190, 255, 0.14);
    color: #ffffff;
  }
  .lang-opt.active {
    background: rgba(0, 128, 255, 0.28);
    color: #6ce8ff;
    font-weight: 600;
  }
  .lang-code {
    font-family: Consolas, monospace;
    font-size: 10.5px;
    opacity: 0.65;
    text-transform: uppercase;
  }

  /* RTL helpers for localized text blocks */
  .rtl-block { direction: rtl; text-align: right; }
  .ltr-block { direction: ltr; text-align: left; }

  /* Bypass Notice Strip */
  .bypass-strip {
    display: none;
    margin: 0 28px 6px;
    padding: 9px 14px;
    border-radius: 11px;
    background: rgba(255, 184, 48, 0.14);
    border: 1px solid rgba(255, 184, 48, 0.45);
    color: #ffd37a;
    font-size: 12.5px;
    direction: rtl;
    text-align: center;
    backdrop-filter: blur(14px);
  }

  /* Views Container */
  .stage {
    flex: 1;
    overflow-y: auto;
    padding: 10px 32px 28px;
    display: flex;
    flex-direction: column;
  }
  .stage::-webkit-scrollbar { width: 6px; }
  .stage::-webkit-scrollbar-thumb { background: rgba(130, 185, 255, 0.25); border-radius: 99px; }

  .tab-view { display: none; width: 100%; height: 100%; }
  .tab-view.active { display: flex; flex-direction: column; }

  /* TAB 1: TRANSFER (Exact Model 1 + 4 Centered Minimal Composition) */
  #view-transfer.active {
    align-items: center;
    justify-content: center;
    gap: 18px;
    padding-bottom: 24px;
  }

  .glass-card {
    background: var(--glass);
    backdrop-filter: blur(22px);
    -webkit-backdrop-filter: blur(22px);
    border: 1px solid var(--glass-border);
    border-radius: var(--radius);
    box-shadow: 0 18px 48px rgba(0, 6, 22, 0.5), inset 0 1px 0 rgba(255, 255, 255, 0.08);
    transition: border-color 0.25s ease, background 0.25s ease, transform 0.2s ease;
  }

  .hero-card {
    position: relative;
    width: 100%;
    max-width: 650px;
    padding: 26px 30px 24px;
    border-color: var(--glass-border-strong);
    box-shadow: 0 22px 60px rgba(0, 18, 56, 0.55), 0 0 36px rgba(0, 140, 255, 0.14), inset 0 1px 0 rgba(255, 255, 255, 0.12);
  }

  .corner-marks {
    position: absolute;
    top: 16px;
    right: 20px;
    font-size: 10px;
    letter-spacing: 3px;
    color: rgba(190, 220, 255, 0.35);
    pointer-events: none;
  }

  .hero-header {
    display: flex;
    align-items: center;
    gap: 12px;
    margin-bottom: 20px;
    padding-right: 48px;
  }

  .platform-badge {
    background: rgba(235, 245, 255, 0.9);
    color: #091326;
    font-weight: 800;
    font-size: 12px;
    padding: 4px 11px;
    border-radius: 6px;
    letter-spacing: 0.8px;
    flex-shrink: 0;
  }

  .hero-title {
    font-size: 18px;
    font-weight: 500;
    color: #f4f8ff;
    white-space: nowrap;
    overflow: hidden;
    text-overflow: ellipsis;
  }

  .speed-row {
    display: flex;
    align-items: baseline;
    justify-content: space-between;
    margin-bottom: 14px;
  }
  .speed-big {
    font-size: 46px;
    font-weight: 600;
    letter-spacing: -1px;
    line-height: 1;
    color: #ffffff;
  }
  .speed-big .unit {
    font-size: 28px;
    font-weight: 400;
    color: #dbeafe;
    margin-left: 4px;
  }
  .pct-big {
    font-size: 20px;
    font-weight: 400;
    color: #b7c8e6;
  }

  .progress-track {
    width: 100%;
    height: 7px;
    border-radius: 999px;
    background: rgba(255, 255, 255, 0.11);
    overflow: hidden;
    margin-bottom: 14px;
  }
  .progress-fill {
    height: 100%;
    width: 0%;
    border-radius: 999px;
    background: linear-gradient(90deg, #0077ff, #1ce5ff);
    box-shadow: 0 0 14px rgba(28, 229, 255, 0.85);
    transition: width 0.35s ease;
  }

  .hero-meta {
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: 10px;
    font-size: 13px;
    color: #9cb3d6;
  }
  .hero-meta .path-chip {
    font-family: Consolas, monospace;
    font-size: 12px;
    color: #7ea3d4;
    overflow: hidden;
    text-overflow: ellipsis;
    white-space: nowrap;
    max-width: 55%;
  }

  /* Two Bottom Summary Cards (Model 1) */
  .summary-row {
    width: 100%;
    max-width: 650px;
    display: grid;
    grid-template-columns: 1fr 1fr;
    gap: 16px;
  }

  .summary-card {
    position: relative;
    padding: 20px 22px;
    cursor: pointer;
  }
  .summary-card:hover {
    background: var(--glass-hover);
    border-color: var(--glass-border-strong);
    transform: translateY(-1px);
  }
  .summary-title {
    font-size: 19px;
    font-weight: 500;
    color: #f3f7ff;
    display: flex;
    align-items: center;
    gap: 10px;
    margin-bottom: 12px;
  }
  .drive-tiles {
    display: flex;
    flex-wrap: wrap;
    gap: 8px;
  }
  .drive-tile {
    width: 30px;
    height: 30px;
    border-radius: 7px;
    border: 1px solid rgba(90, 175, 255, 0.5);
    background: rgba(20, 75, 165, 0.28);
    color: #9ed4ff;
    display: flex;
    align-items: center;
    justify-content: center;
    font-size: 13px;
    font-weight: 600;
    font-family: Consolas, monospace;
  }
  .drive-tile.offline {
    border-color: rgba(255, 84, 104, 0.4);
    background: rgba(255, 84, 104, 0.12);
    color: #ff8c9a;
  }
  .alert-orb {
    width: 11px;
    height: 11px;
    border-radius: 50%;
    background: #38bdf8;
    box-shadow: 0 0 12px rgba(56, 189, 248, 0.9);
  }
  .alert-orb.warn {
    background: var(--amber);
    box-shadow: 0 0 14px rgba(255, 184, 48, 0.95);
  }
  .summary-sub {
    font-size: 13px;
    color: var(--muted);
    direction: rtl;
    text-align: left;
  }

  /* Secondary Views (Alerts / Log / Drives) - Clean & Spacious */
  .panel {
    width: 100%;
    max-width: 880px;
    margin: 6px auto 0;
    padding: 22px 24px;
  }
  .panel-head {
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    justify-content: space-between;
    gap: 10px;
    margin-bottom: 16px;
    direction: rtl;
  }
  .panel-title {
    font-size: 16px;
    font-weight: 600;
    color: #fff;
  }
  .controls-row {
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    gap: 8px;
  }

  .list-stack {
    display: flex;
    flex-direction: column;
    gap: 9px;
    direction: rtl;
  }
  .row-item {
    background: rgba(7, 15, 32, 0.56);
    border: 1px solid rgba(115, 195, 255, 0.16);
    border-radius: 12px;
    padding: 12px 14px;
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: 12px;
  }
  .row-item.warn { border-right: 3.5px solid var(--amber); }
  .row-item.err { border-right: 3.5px solid var(--red); }
  .row-item.ok { border-right: 3.5px solid var(--green); }

  .pill-tag {
    display: inline-flex;
    align-items: center;
    padding: 2px 9px;
    border-radius: 999px;
    font-size: 11px;
    font-weight: 600;
    white-space: nowrap;
  }
  .t-ok { background: rgba(34, 229, 139, 0.15); color: var(--green); }
  .t-info { background: rgba(25, 211, 255, 0.15); color: #67e8ff; }
  .t-warn { background: rgba(255, 184, 48, 0.16); color: var(--amber); }
  .t-err { background: rgba(255, 84, 104, 0.16); color: #ff7a8a; }
  .t-cnt { background: rgba(255, 255, 255, 0.1); color: #e2eeff; }

  .mono {
    font-family: Consolas, "Cascadia Mono", monospace;
    font-size: 12px;
    direction: ltr;
    unicode-bidi: embed;
    user-select: text;
  }
  .muted { color: var(--muted); font-size: 12px; }

  .drives-grid {
    display: grid;
    grid-template-columns: repeat(2, 1fr);
    gap: 10px;
    direction: rtl;
    margin-bottom: 14px;
  }

  /* PC Drives Health & Storage Cards (Devices Tab ONLY) */
  .pc-drives-grid {
    display: grid;
    grid-template-columns: repeat(2, 1fr);
    gap: 12px;
    margin-bottom: 18px;
  }
  .pc-drive-card {
    background: rgba(7, 15, 34, 0.62);
    border: 1px solid rgba(118, 204, 255, 0.2);
    border-radius: 13px;
    padding: 13px 15px;
    display: flex;
    flex-direction: column;
    gap: 9px;
  }
  .pc-drive-card.h-healthy { border-color: rgba(34, 229, 139, 0.32); }
  .pc-drive-card.h-warning { border-color: rgba(255, 184, 48, 0.55); background: rgba(45, 30, 10, 0.32); }
  .pc-drive-card.h-critical { border-color: rgba(255, 84, 104, 0.65); background: rgba(55, 12, 22, 0.38); }
  .pc-drive-top {
    display: flex;
    align-items: flex-start;
    justify-content: space-between;
    gap: 8px;
  }
  .pc-drive-id {
    display: flex;
    align-items: center;
    gap: 9px;
    min-width: 0;
  }
  .pc-letter {
    width: 34px;
    height: 34px;
    border-radius: 9px;
    background: rgba(0, 118, 255, 0.24);
    border: 1px solid rgba(90, 185, 255, 0.48);
    color: #96ddff;
    font-family: Consolas, monospace;
    font-weight: 700;
    font-size: 14px;
    display: flex;
    align-items: center;
    justify-content: center;
    flex-shrink: 0;
  }
  .pc-model {
    font-size: 11px;
    color: var(--muted);
    white-space: nowrap;
    overflow: hidden;
    text-overflow: ellipsis;
    max-width: 210px;
  }
  .cap-track {
    width: 100%;
    height: 6px;
    border-radius: 999px;
    background: rgba(255, 255, 255, 0.1);
    overflow: hidden;
  }
  .cap-fill {
    height: 100%;
    border-radius: 999px;
    background: linear-gradient(90deg, #0077ff, #1ce5ff);
  }
  .cap-fill.cap-warn { background: linear-gradient(90deg, #f59e0b, #fbbf24); }
  .cap-fill.cap-crit { background: linear-gradient(90deg, #ef4444, #fb7185); }
  .cap-stats {
    display: flex;
    flex-wrap: wrap;
    justify-content: space-between;
    gap: 6px;
    font-size: 11.5px;
    color: #b8cbe8;
  }
  .section-divider {
    height: 1px;
    background: rgba(118, 204, 255, 0.14);
    margin: 16px 0 14px;
  }
  @media (max-width: 780px) {
    .pc-drives-grid, .drives-grid { grid-template-columns: 1fr; }
  }

  .add-form {
    display: flex;
    gap: 8px;
    direction: rtl;
  }
  .add-form input {
    flex: 1;
    background: rgba(6, 13, 28, 0.65);
    border: 1px solid rgba(118, 204, 255, 0.25);
    border-radius: 10px;
    padding: 9px 13px;
    color: #fff;
    font-family: Consolas, monospace;
    direction: ltr;
    outline: none;
    user-select: text;
  }
  .add-form input:focus { border-color: var(--cyan); }

  .settings-strip {
    margin-top: 16px;
    padding-top: 16px;
    border-top: 1px solid rgba(118, 204, 255, 0.14);
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    justify-content: space-between;
    gap: 12px;
    direction: rtl;
  }

  .toast {
    position: fixed;
    bottom: 22px;
    right: 26px;
    background: rgba(16, 40, 82, 0.92);
    border: 1px solid rgba(25, 211, 255, 0.55);
    color: #e6f7ff;
    padding: 9px 16px;
    border-radius: 10px;
    font-size: 12.5px;
    font-weight: 500;
    box-shadow: 0 10px 30px rgba(0, 0, 0, 0.45);
    backdrop-filter: blur(12px);
    display: none;
    z-index: 99;
    direction: rtl;
  }

  /* Updates & Timer Tabs */
  .upd-toolbar {
    display: grid;
    grid-template-columns: 1fr 1fr;
    gap: 12px;
    margin-bottom: 14px;
  }
  .upd-box {
    background: rgba(7, 15, 34, 0.58);
    border: 1px solid rgba(118, 204, 255, 0.18);
    border-radius: 13px;
    padding: 12px 14px;
    display: flex;
    flex-direction: column;
    gap: 8px;
  }
  .upd-box label.field-lbl {
    font-size: 12px;
    color: #b7d2ff;
    font-weight: 600;
  }
  .upd-select, .upd-input {
    width: 100%;
    background: rgba(5, 11, 24, 0.78);
    border: 1px solid rgba(118, 204, 255, 0.26);
    border-radius: 9px;
    padding: 8px 11px;
    color: #fff;
    font-family: Consolas, monospace;
    font-size: 12.5px;
    direction: ltr;
    outline: none;
    user-select: text;
  }
  .upd-select:focus, .upd-input:focus { border-color: var(--cyan); }
  .target-chips {
    display: flex;
    flex-wrap: wrap;
    gap: 7px;
  }
  .target-chip {
    display: inline-flex;
    align-items: center;
    gap: 6px;
    padding: 5px 10px;
    border-radius: 9px;
    border: 1px solid rgba(118, 204, 255, 0.25);
    background: rgba(12, 28, 58, 0.6);
    color: #d9ecff;
    font-family: Consolas, monospace;
    font-size: 12px;
    cursor: pointer;
    transition: all 0.15s ease;
  }
  .target-chip.selected {
    border-color: var(--cyan);
    background: rgba(0, 122, 255, 0.28);
    color: #fff;
  }
  .target-chip.disabled {
    opacity: 0.35;
    pointer-events: none;
  }
  .upd-card {
    background: rgba(7, 15, 34, 0.64);
    border: 1px solid rgba(118, 204, 255, 0.22);
    border-radius: 14px;
    padding: 14px 16px;
    display: flex;
    flex-direction: column;
    gap: 10px;
  }
  .upd-card.ps5 { border-top: 2.5px solid #22d3ee; }
  .upd-card.ps4 { border-top: 2.5px solid #60a5fa; }
  .upd-card.done { border-color: rgba(34, 229, 139, 0.45); }
  .upd-card-head {
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    justify-content: space-between;
    gap: 8px;
  }
  .upd-file-box {
    background: rgba(4, 10, 22, 0.6);
    border: 1px solid rgba(118, 204, 255, 0.12);
    border-radius: 10px;
    padding: 8px 10px;
    max-height: 150px;
    overflow-y: auto;
    display: flex;
    flex-direction: column;
    gap: 4px;
  }
  .upd-file-row {
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: 10px;
    font-size: 11.5px;
    color: #cfe3ff;
  }
  .upd-job-banner {
    background: rgba(0, 88, 195, 0.24);
    border: 1px solid rgba(25, 211, 255, 0.48);
    border-radius: 14px;
    padding: 14px 16px;
    margin-bottom: 14px;
    display: none;
    flex-direction: column;
    gap: 8px;
  }

  /* Timer Tab */
  .timer-hero {
    background: rgba(7, 15, 34, 0.66);
    border: 1px solid rgba(118, 204, 255, 0.24);
    border-radius: 15px;
    padding: 18px 20px;
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    justify-content: space-between;
    gap: 16px;
    margin-bottom: 14px;
  }
  .timer-hero.armed {
    border-color: rgba(25, 211, 255, 0.55);
    box-shadow: 0 0 24px rgba(0, 140, 255, 0.16);
  }
  .timer-hero.counting {
    border-color: rgba(255, 184, 48, 0.65);
    background: rgba(45, 28, 8, 0.36);
  }
  .timer-clock {
    font-family: Consolas, "Cascadia Mono", monospace;
    font-size: 38px;
    font-weight: 700;
    letter-spacing: 1px;
    color: #5ee2ff;
    direction: ltr;
  }
  .timer-hero.counting .timer-clock { color: var(--amber); }
  .timer-grid {
    display: grid;
    grid-template-columns: repeat(2, 1fr);
    gap: 12px;
    margin-bottom: 14px;
  }
  .pill-choices {
    display: flex;
    flex-wrap: wrap;
    gap: 7px;
  }
  .choice-pill {
    padding: 6px 12px;
    border-radius: 9px;
    border: 1px solid rgba(118, 204, 255, 0.24);
    background: rgba(12, 26, 54, 0.6);
    color: #cfe3ff;
    font-size: 12px;
    font-family: inherit;
    cursor: pointer;
    transition: all 0.15s ease;
  }
  .choice-pill:hover { border-color: var(--cyan); color: #fff; }
  .choice-pill.active {
    background: linear-gradient(135deg, rgba(0, 128, 255, 0.55), rgba(25, 211, 255, 0.35));
    border-color: var(--cyan);
    color: #fff;
    font-weight: 600;
  }
  .timer-tip {
    background: rgba(7, 15, 34, 0.5);
    border: 1px solid rgba(118, 204, 255, 0.15);
    border-radius: 12px;
    padding: 11px 14px;
    font-size: 12px;
    color: var(--muted);
    line-height: 1.65;
  }

  /* Frosted Glass Confirmation Modal */
  .modal-backdrop {
    position: fixed;
    inset: 0;
    background: rgba(2, 6, 18, 0.74);
    backdrop-filter: blur(8px);
    -webkit-backdrop-filter: blur(8px);
    display: none;
    align-items: center;
    justify-content: center;
    z-index: 200;
    padding: 18px;
  }
  .modal-backdrop.open { display: flex; }
  .modal-box {
    width: 100%;
    max-width: 560px;
    background: rgba(11, 23, 48, 0.94);
    border: 1px solid rgba(118, 204, 255, 0.42);
    border-radius: 18px;
    padding: 20px 22px;
    box-shadow: 0 24px 60px rgba(0, 0, 0, 0.65);
    display: flex;
    flex-direction: column;
    gap: 12px;
  }
  .modal-title {
    font-size: 16px;
    font-weight: 700;
    color: #fff;
  }
  .modal-desc {
    font-size: 13px;
    color: #c7dbf7;
    line-height: 1.65;
  }
  .modal-actions {
    display: flex;
    justify-content: flex-end;
    gap: 9px;
    margin-top: 4px;
  }
  @media (max-width: 780px) {
    .upd-toolbar, .timer-grid { grid-template-columns: 1fr; }
  }
</style>
</head>
<body>
<canvas id="ps5Canvas"></canvas>

<div class="app-shell">
  <!-- Slim Left Sidebar -->
  <aside class="sidebar">
    <div style="display:flex;flex-direction:column;align-items:center;gap:14px;">
      <div class="ps-logo" title="PSX Auto-Helper • 30th Edition">
        <img src="/ps30.png" alt="PS" onerror="this.style.display='none'" />
      </div>
      <div class="ps-symbols"><span>△</span><span>○</span><span>×</span><span>□</span></div>
    </div>

    <nav class="nav-group">
      <button class="nav-btn active" id="nav-transfer" onclick="switchTab('transfer')">
        <svg viewBox="0 0 24 24"><path d="M7 16l-4-4 4-4"/><path d="M3 12h18"/><path d="M17 8l4 4-4 4"/></svg>
        <span id="lblNavTransfer">Transfer</span>
      </button>
      <button class="nav-btn" id="nav-alerts" onclick="switchTab('alerts')">
        <span class="nav-dot" id="alertDot"></span>
        <svg viewBox="0 0 24 24"><path d="M18 8a6 6 0 0 0-12 0c0 7-3 9-3 9h18s-3-2-3-9"/><path d="M13.73 21a2 2 0 0 1-3.46 0"/></svg>
        <span id="lblNavAlerts">Alerts</span>
      </button>
      <button class="nav-btn" id="nav-log" onclick="switchTab('log')">
        <svg viewBox="0 0 24 24"><rect x="4" y="3" width="16" height="18" rx="2"/><path d="M8 8h8"/><path d="M8 12h8"/><path d="M8 16h5"/></svg>
        <span id="lblNavLog">Log</span>
      </button>
      <button class="nav-btn" id="nav-drives" onclick="switchTab('drives')">
        <svg viewBox="0 0 24 24"><path d="M4 13l2-8h12l2 8"/><rect x="3" y="13" width="18" height="7" rx="2"/><circle cx="7.5" cy="16.5" r="0.8" fill="currentColor"/></svg>
        <span id="lblNavDrives">Drives</span>
      </button>
      <button class="nav-btn" id="nav-updates" onclick="switchTab('updates')">
        <span class="nav-dot" id="updateDot" style="background:var(--cyan);box-shadow:0 0 8px var(--cyan);"></span>
        <svg viewBox="0 0 24 24"><path d="M21 12a9 9 0 0 0-9-9 9.75 9.75 0 0 0-6.74 2.74L3 8"/><path d="M3 3v5h5"/><path d="M3 12a9 9 0 0 0 9 9 9.75 9.75 0 0 0 6.74-2.74L21 16"/><path d="M16 16h5v5"/></svg>
        <span id="lblNavUpdates">Updates</span>
      </button>
      <button class="nav-btn" id="nav-timer" onclick="switchTab('timer')">
        <span class="nav-dot" id="timerDot"></span>
        <svg viewBox="0 0 24 24"><circle cx="12" cy="13" r="8"/><path d="M12 9v4l2.5 2"/><path d="M9 2h6"/><path d="M12 2v3"/></svg>
        <span id="lblNavTimer">Timer</span>
      </button>
    </nav>

    <div class="ps-symbols"><span>△</span><span>○</span><span>×</span><span>□</span></div>
  </aside>

  <!-- Main Column -->
  <div class="main">
    <!-- Minimal Top Bar -->
    <header class="topbar">
      <div class="brand-line">
        <span class="brand-title">PSX Auto-Helper</span>
        <span class="brand-author">Powered by RezaHafezi</span>
      </div>
      <div class="top-controls">
        <div class="ip-status">
          <span class="live-dot" id="liveDot"></span>
          <span id="proxyAddr">192.168.137.1 : 8080</span>
        </div>
        <div class="switch-wrap" id="modeSwitchWrap" onclick="toggleBypass()">
          <span class="switch-lbl" id="modeLabel">حالت هارد</span>
          <button class="ps-switch on" id="modeSwitch" type="button"><span class="knob"></span></button>
        </div>
        <div class="lang-wrap" id="langWrap">
          <button class="lang-btn" id="langBtn" type="button" onclick="toggleLangMenu(event)">
            <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><circle cx="12" cy="12" r="10"/><path d="M2 12h20"/><path d="M12 2a15.3 15.3 0 0 1 4 10 15.3 15.3 0 0 1-4 10 15.3 15.3 0 0 1-4-10 15.3 15.3 0 0 1 4-10z"/></svg>
            <span id="currentLangLabel">فارسی</span>
            <span style="opacity:0.7;font-size:10px;">▾</span>
          </button>
          <div class="lang-menu" id="langMenu"></div>
        </div>
        <button class="btn-outline" id="scanBtn" onclick="triggerScan()">Rescan</button>
      </div>
    </header>

    <div class="bypass-strip" id="bypassBanner">
      ⚠️ حالت آزاد (نت PC) فعال است — کنسول مستقیم از اینترنت PC دانلود می‌کند. پس از رد شدن قسمت خراب، سوییچ بالا را دوباره روشن کنید.
    </div>

    <main class="stage">
      <!-- TAB 1: TRANSFER -->
      <section class="tab-view active" id="view-transfer">
        <div class="glass-card hero-card">
          <div class="corner-marks">△ ○ × □</div>
          <div class="hero-header">
            <span class="platform-badge" id="heroPlatform">PS5 / PS4</span>
            <div class="hero-title" id="heroFile">Ready — Waiting for Console</div>
          </div>
          <div class="speed-row">
            <div class="speed-big"><span id="heroSpeed">0</span><span class="unit">MB/s</span></div>
            <div class="pct-big" id="heroPct">0%</div>
          </div>
          <div class="progress-track">
            <div class="progress-fill" id="heroBar"></div>
          </div>
          <div class="hero-meta">
            <span id="heroMetaLeft">0.0 GB / 0.0 GB • Active Proxy Ready</span>
            <span class="path-chip" id="heroPath">DNS: 108.61.128.158</span>
          </div>
        </div>

        <div class="summary-row">
          <div class="glass-card summary-card" onclick="switchTab('drives')">
            <div class="corner-marks" style="top:14px;right:16px;">△</div>
            <div class="summary-title" id="sumDrivesTitle">0 Active Drives</div>
            <div class="drive-tiles" id="sumDriveTiles"></div>
          </div>

          <div class="glass-card summary-card" onclick="switchTab('alerts')">
            <div class="summary-title">
              <span id="sumAlertsTitle">0 Update Alerts</span>
              <span class="alert-orb" id="sumAlertOrb"></span>
            </div>
            <div class="summary-sub" id="sumAlertSub">همه فایل‌ها آماده انتقال هستند</div>
          </div>
        </div>
      </section>

      <!-- TAB 2: ALERTS -->
      <section class="tab-view" id="view-alerts">
        <div class="glass-card panel" id="panelAlerts">
          <div class="panel-head">
            <div class="panel-title" id="lblAlertsTitle">هشدار آپدیت، فایل ناقص و لینک‌های کمبود</div>
            <div class="controls-row">
              <button class="btn-outline" id="btnCopyAllAlerts" onclick="copyAllAlerts()">کپی همه لینک‌ها برای IDM</button>
              <button class="btn-danger" id="btnClearAlerts" onclick="clearAlerts()">پاک کردن</button>
            </div>
          </div>
          <div class="list-stack" id="alertsList">
            <div class="muted">هیچ هشداری ثبت نشده است.</div>
          </div>
        </div>
      </section>

      <!-- TAB 3: PSX LOG -->
      <section class="tab-view" id="view-log">
        <div class="glass-card panel" id="panelLog">
          <div class="panel-head">
            <div class="panel-title" id="lblLogTitle">لاگ زنده PSX (ضد-هنگ و گروه‌بندی‌شده)</div>
            <div class="controls-row">
              <label class="muted" style="display:flex;align-items:center;gap:5px;cursor:pointer;">
                <input type="checkbox" id="onlyDataChk" checked onchange="renderLogs()" />
                <span id="lblOnlyData">فقط فایل‌های دیتا (.pkg / .json)</span>
              </label>
              <button class="btn-outline" id="pauseLogBtn" onclick="togglePauseLog()">توقف نمایش</button>
              <button class="btn-outline" id="btnCopyLogLinks" onclick="copyLogDataLinks()">کپی لینک‌های دیتا</button>
              <button class="btn-danger" id="btnClearLogs" onclick="clearLogs()">پاک کردن</button>
            </div>
          </div>
          <div class="list-stack" id="logsList">
            <div class="muted">هنوز درخواستی از کنسول ثبت نشده است.</div>
          </div>
        </div>
      </section>

      <!-- TAB 4: DEVICES / DRIVES & HEALTH (Health & Storage ONLY shown here) -->
      <section class="tab-view" id="view-drives">
        <div class="glass-card panel" id="panelDrives">
          <div class="panel-head">
            <div class="panel-title" id="lblPcDrivesTitle">سلامت و ظرفیت همه هاردهای متصل به سیستم</div>
            <button class="btn-outline" id="btnRefreshHealth" style="padding:5px 12px;font-size:12px;" onclick="refreshDiskHealth()">به‌روزرسانی سلامت</button>
          </div>
          <div class="pc-drives-grid" id="pcDrivesList">
            <div class="muted">در حال خواندن اطلاعات هاردها...</div>
          </div>

          <div class="section-divider"></div>

          <div class="panel-head">
            <div class="panel-title" id="lblDrivesTitle" style="font-size:14.5px;">پوشه‌ها و درایوهای اسکن‌شده برای PS4 / PS5 (Plug &amp; Play — Read-Only)</div>
            <span class="muted" id="scanInfo"></span>
          </div>
          <div class="drives-grid" id="drivesList"></div>
          <div class="add-form" id="addForm">
            <input id="newPathInput" placeholder="مثلاً H:\ یا G:\PS5_Data" />
            <button class="btn-primary" id="btnAddPath" onclick="addPath()">افزودن مسیر</button>
          </div>
          <div class="settings-strip" id="settingsStrip">
            <div style="display:flex;align-items:center;gap:10px;">
              <button class="ps-switch" id="offlineSwitch" type="button" onclick="toggleOffline()"><span class="knob"></span></button>
              <div>
                <div style="font-weight:600;font-size:13px;" id="lblOfflineTitle">حالت بدون اینترنت (Offline Mode)</div>
                <div class="muted" id="lblOfflineDesc">حذف مکث چک حجم سرور سونی در زمان قطع اینترنت (ارسال با ۰ ثانیه تأخیر)</div>
              </div>
            </div>
            <div class="mono muted" id="dnsInfo">DNS: 108.61.128.158</div>
          </div>
        </div>
      </section>

      <!-- TAB 5: SMART UPDATE MANAGER (PS5 PPSA & PS4 CUSA) -->
      <section class="tab-view" id="view-updates">
        <div class="glass-card panel" id="panelUpdates">
          <div class="panel-head">
            <div>
              <div class="panel-title" id="lblUpdTitle">مدیریت و انتقال هوشمند آپدیت (PS5 / PS4)</div>
              <div class="muted" id="lblUpdSub" style="margin-top:3px;">هارد جدید وصل‌شده را انتخاب کن تا آپدیت‌های جدیدتر PPSA و CUSA را تشخیص دهد و با اجازه تو و بدون خرابی فایل منتقل کند</div>
            </div>
            <button class="btn-primary" id="btnUpdScan" onclick="runUpdateScan()">اسکن و مقایسه آپدیت‌ها</button>
          </div>

          <div class="upd-toolbar" id="updToolbar">
            <div class="upd-box">
              <label class="field-lbl" id="lblUpdSource">هارد یا پوشه مبدأ (آپدیت‌های جدید — Read-Only):</label>
              <select class="upd-select" id="updSourceSelect" onchange="onUpdSourceChange()"></select>
              <input class="upd-input" id="updSourceCustom" oninput="onUpdSourceChange()" placeholder="یا مسیر دلخواه مثلاً G:\Updates" />
            </div>
            <div class="upd-box">
              <label class="field-lbl" id="lblUpdTargets">هاردهای آرشیو مقصد (سیستم):</label>
              <div class="target-chips" id="updTargetChips"></div>
              <div class="muted" id="lblUpdTargetHint" style="font-size:11px;">فایل‌های PS5 پارت‌به‌پارت ایمن جایگزین می‌شوند؛ فایل بیس PS4 دست‌نخورده می‌ماند.</div>
            </div>
          </div>

          <div class="upd-job-banner" id="updJobBanner">
            <div style="display:flex;justify-content:space-between;align-items:center;gap:10px;flex-wrap:wrap;">
              <div style="display:flex;align-items:center;gap:8px;flex-wrap:wrap;">
                <span class="pill-tag t-info" id="updJobPlat">PS5</span>
                <strong id="updJobTitle" class="mono" style="color:#fff;">PPSA00000</strong>
                <span class="muted" id="updJobPhase">در حال کپی ایمن...</span>
              </div>
              <div style="display:flex;align-items:center;gap:10px;">
                <span class="mono" id="updJobSpeed" style="color:#5ee2ff;font-weight:700;">0 MB/s</span>
                <span class="mono" id="updJobPct" style="color:#fff;font-weight:700;">0%</span>
                <button class="btn-danger" id="btnUpdCancelJob" onclick="cancelUpdateJob()">لغو انتقال</button>
              </div>
            </div>
            <div class="progress-track" style="height:8px;"><div class="progress-fill" id="updJobBar" style="width:0%"></div></div>
            <div style="display:flex;justify-content:space-between;gap:8px;font-size:11.5px;color:#b7d2ff;flex-wrap:wrap;">
              <span class="mono" id="updJobFile" style="overflow:hidden;text-overflow:ellipsis;white-space:nowrap;max-width:520px;"></span>
              <span id="updJobBytes"></span>
            </div>
          </div>

          <div id="updSummaryRow" style="display:none;gap:8px;flex-wrap:wrap;margin-bottom:12px;align-items:center;"></div>
          <div class="list-stack" id="updItemsList">
            <div class="muted" id="lblUpdEmpty">هارد مبدأ را انتخاب کن و روی «اسکن و مقایسه آپدیت‌ها» بزن.</div>
          </div>
        </div>
      </section>

      <!-- TAB 6: AUTO-SHUTDOWN TIMER -->
      <section class="tab-view" id="view-timer">
        <div class="glass-card panel" id="panelTimer">
          <div class="panel-head">
            <div>
              <div class="panel-title" id="lblTimerTitle">تایمر خاموشی خودکار کامپیوتر</div>
              <div class="muted" id="lblTimerSub" style="margin-top:3px;">بعد از تمام شدن انتقال دیتای PS5 / PS4 و گذشت زمان اطمینان، کامپیوتر را خودکار خاموش یا Sleep می‌کند</div>
            </div>
            <div style="display:flex;align-items:center;gap:10px;">
              <span id="lblTimerToggleText" style="font-size:12.5px;font-weight:600;color:var(--muted);">غیرفعال</span>
              <button class="ps-switch" id="timerEnableSwitch" type="button" onclick="toggleTimerEnabled()"><span class="knob"></span></button>
            </div>
          </div>

          <div class="timer-hero" id="timerHeroBox">
            <div style="display:flex;flex-direction:column;gap:6px;">
              <div style="display:flex;align-items:center;gap:8px;flex-wrap:wrap;">
                <span class="pill-tag t-cnt" id="timerStateBadge">غیرفعال</span>
                <span class="muted" id="timerModeSummary"></span>
              </div>
              <div id="timerStateDesc" style="font-size:13px;color:#d6e7ff;">تایمر خاموش است. برای فعال‌سازی سوییچ بالا را روشن کن.</div>
            </div>
            <div style="display:flex;align-items:center;gap:14px;">
              <div class="timer-clock" id="timerClock">03:00</div>
              <button class="btn-danger" id="btnTimerCancel" style="display:none;padding:9px 15px;font-size:13px;font-weight:600;" onclick="cancelShutdownTimer()">لغو فوری خاموشی</button>
            </div>
          </div>

          <div class="timer-grid" id="timerGrid">
            <div class="upd-box">
              <label class="field-lbl" id="lblTimerMode">شرط اجرا (حالت تایمر):</label>
              <div class="pill-choices">
                <button type="button" class="choice-pill active" id="btnModeAfterTransfer" onclick="setTimerSetting({mode:'after_transfer'})">پس از اتمام انتقال دیتای PS4 / PS5</button>
                <button type="button" class="choice-pill" id="btnModeCountdown" onclick="setTimerSetting({mode:'countdown'})">شمارش معکوس دستی</button>
              </div>
            </div>

            <div class="upd-box">
              <label class="field-lbl" id="lblTimerAction">عملیات در پایان تایمر:</label>
              <div class="pill-choices">
                <button type="button" class="choice-pill active" id="btnActionShutdown" onclick="setTimerSetting({action:'shutdown'})">خاموش کردن کامپیوتر (Shutdown)</button>
                <button type="button" class="choice-pill" id="btnActionSleep" onclick="setTimerSetting({action:'sleep'})">حالت خواب (Sleep)</button>
              </div>
            </div>

            <div class="upd-box" id="boxIdleDelay" style="grid-column: 1 / -1;">
              <label class="field-lbl" id="lblTimerGrace">زمان اطمینان پس از اتمام آخرین پارت (تا بین پارت‌ها وسط کار خاموش نشود):</label>
              <div class="pill-choices" id="gracePills">
                <button type="button" class="choice-pill" data-min="1" onclick="setTimerSetting({idle_minutes:1})">1m</button>
                <button type="button" class="choice-pill" data-min="2" onclick="setTimerSetting({idle_minutes:2})">2m</button>
                <button type="button" class="choice-pill active" data-min="3" onclick="setTimerSetting({idle_minutes:3})">3m</button>
                <button type="button" class="choice-pill" data-min="5" onclick="setTimerSetting({idle_minutes:5})">5m</button>
                <button type="button" class="choice-pill" data-min="10" onclick="setTimerSetting({idle_minutes:10})">10m</button>
                <button type="button" class="choice-pill" data-min="15" onclick="setTimerSetting({idle_minutes:15})">15m</button>
                <button type="button" class="choice-pill" data-min="30" onclick="setTimerSetting({idle_minutes:30})">30m</button>
              </div>
            </div>

            <div class="upd-box" id="boxCountdownDelay" style="grid-column: 1 / -1; display:none;">
              <label class="field-lbl" id="lblTimerCountdown">مدت زمان شمارش معکوس دستی:</label>
              <div class="pill-choices" id="countdownPills">
                <button type="button" class="choice-pill" data-cmin="15" onclick="setTimerSetting({countdown_minutes:15})">15m</button>
                <button type="button" class="choice-pill" data-cmin="30" onclick="setTimerSetting({countdown_minutes:30})">30m</button>
                <button type="button" class="choice-pill active" data-cmin="60" onclick="setTimerSetting({countdown_minutes:60})">60m</button>
                <button type="button" class="choice-pill" data-cmin="90" onclick="setTimerSetting({countdown_minutes:90})">90m</button>
                <button type="button" class="choice-pill" data-cmin="120" onclick="setTimerSetting({countdown_minutes:120})">2h</button>
                <button type="button" class="choice-pill" data-cmin="180" onclick="setTimerSetting({countdown_minutes:180})">3h</button>
              </div>
            </div>
          </div>

          <div class="timer-tip" id="lblTimerConsoleTip">
            💡 نکته درباره کنسول PS5 / PS4: سونی به برنامه‌های کامپیوتر اجازه خاموش کردن کنسول از شبکه را نمی‌دهد. برای خاموشی خودکار خود کنسول پس از پایان دانلود، در تنظیمات کنسول بخش Power Saving (Rest Mode) زمان بیکاری را روی ۲۰ دقیقه بگذارید.
          </div>
        </div>
      </section>
    </main>
  </div>
</div>

<!-- Confirmation Modal for Safe Update Delete / Transfer -->
<div class="modal-backdrop" id="confirmModal">
  <div class="modal-box" id="confirmModalBox">
    <div class="modal-title" id="modalTitle"></div>
    <div class="modal-desc" id="modalDesc"></div>
    <div class="upd-file-box" id="modalFiles" style="max-height:190px;"></div>
    <label id="modalDeleteFirstWrap" style="display:none;align-items:center;gap:8px;font-size:12.5px;color:var(--amber);cursor:pointer;">
      <input type="checkbox" id="modalDeleteFirstChk" />
      <span id="modalDeleteFirstLbl"></span>
    </label>
    <div class="modal-actions">
      <button type="button" class="btn-outline" id="btnModalCancel" onclick="closeConfirmModal()">انصراف</button>
      <button type="button" class="btn-primary" id="btnModalOk" onclick="confirmModalExecute()">تأیید و اجرا</button>
    </div>
  </div>
</div>

<div class="toast" id="toast"></div>

<script>
/* ================= DYNAMIC PS5 LUMINOUS WAVE ENGINE ================= */
let liveSpeedFactor = 1.0;

(function initPS5Waves() {
  const canvas = document.getElementById('ps5Canvas');
  const ctx = canvas.getContext('2d');
  let w = 0, h = 0, dpr = Math.min(window.devicePixelRatio || 1, 2);
  let t = 0;

  const particles = Array.from({ length: 48 }, () => ({
    x: Math.random(),
    y: 0.35 + Math.random() * 0.55,
    r: 0.7 + Math.random() * 1.6,
    vx: 0.00018 + Math.random() * 0.00035,
    vy: (Math.random() - 0.5) * 0.00012,
    phase: Math.random() * Math.PI * 2
  }));

  function resize() {
    w = window.innerWidth;
    h = window.innerHeight;
    canvas.width = Math.floor(w * dpr);
    canvas.height = Math.floor(h * dpr);
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
  }
  window.addEventListener('resize', resize);
  resize();

  function drawRibbon(yRatio, amp1, amp2, freq1, freq2, speed, phase, lineW, colorA, colorB, fillAlpha) {
    ctx.beginPath();
    const baseY = h * yRatio;
    const steps = 72;
    for (let i = 0; i <= steps; i++) {
      const p = i / steps;
      const x = p * w;
      const envelope = Math.sin(p * Math.PI) * 0.65 + 0.35;
      const y = baseY
        + Math.sin(p * freq1 + t * speed + phase) * amp1 * envelope
        + Math.cos(p * freq2 - t * speed * 0.65 + phase * 1.4) * amp2;
      if (i === 0) ctx.moveTo(x, y);
      else ctx.lineTo(x, y);
    }

    const grad = ctx.createLinearGradient(0, baseY - amp1, w, baseY + amp1);
    grad.addColorStop(0, 'rgba(0, 110, 255, 0)');
    grad.addColorStop(0.22, colorA);
    grad.addColorStop(0.55, colorB);
    grad.addColorStop(0.82, colorA);
    grad.addColorStop(1, 'rgba(0, 110, 255, 0)');

    ctx.strokeStyle = grad;
    ctx.lineWidth = lineW;
    ctx.stroke();

    if (fillAlpha > 0) {
      ctx.lineTo(w, h);
      ctx.lineTo(0, h);
      ctx.closePath();
      const fGrad = ctx.createLinearGradient(0, baseY - amp1, 0, baseY + amp1 * 2.4);
      fGrad.addColorStop(0, `rgba(25, 195, 255, ${fillAlpha})`);
      fGrad.addColorStop(0.5, `rgba(0, 95, 235, ${fillAlpha * 0.45})`);
      fGrad.addColorStop(1, 'rgba(0, 20, 70, 0)');
      ctx.fillStyle = fGrad;
      ctx.fill();
    }
  }

  function frame() {
    if (!document.hidden) {
      t += 0.011 * liveSpeedFactor;

      // Deep PS5 midnight-indigo base gradient
      const bg = ctx.createRadialGradient(w * 0.52, h * 0.42, 40, w * 0.5, h * 0.5, Math.max(w, h) * 0.85);
      bg.addColorStop(0, '#0a1b42');
      bg.addColorStop(0.45, '#050d24');
      bg.addColorStop(1, '#020510');
      ctx.globalCompositeOperation = 'source-over';
      ctx.fillStyle = bg;
      ctx.fillRect(0, 0, w, h);

      // Luminous flowing PS5 ribbons
      ctx.globalCompositeOperation = 'screen';
      drawRibbon(0.68, 56, 22, 4.2, 2.3, 0.85, 0.0, 2.2, 'rgba(0,130,255,0.42)', 'rgba(65,225,255,0.72)', 0.10);
      drawRibbon(0.63, 72, 28, 3.6, 1.9, 0.65, 1.4, 1.6, 'rgba(15,155,255,0.34)', 'rgba(110,235,255,0.62)', 0.07);
      drawRibbon(0.74, 44, 18, 5.1, 2.8, 1.05, 2.7, 1.2, 'rgba(0,95,255,0.35)', 'rgba(40,205,255,0.52)', 0.05);
      drawRibbon(0.57, 84, 30, 3.1, 2.1, 0.52, 4.1, 1.0, 'rgba(0,105,255,0.22)', 'rgba(75,215,255,0.38)', 0.03);
      drawRibbon(0.71, 36, 15, 6.2, 3.3, 1.25, 5.2, 0.9, 'rgba(70,220,255,0.25)', 'rgba(170,245,255,0.55)', 0.0);

      // Gentle PS5 stardust particles
      for (const p of particles) {
        p.x += p.vx * liveSpeedFactor;
        p.y += p.vy;
        if (p.x > 1.02) p.x = -0.02;
        if (p.y < 0.25 || p.y > 0.95) p.vy *= -1;
        const alpha = 0.16 + 0.35 * (0.5 + 0.5 * Math.sin(t * 2.0 + p.phase));
        ctx.fillStyle = `rgba(140, 225, 255, ${alpha.toFixed(3)})`;
        ctx.beginPath();
        ctx.arc(p.x * w, p.y * h, p.r, 0, Math.PI * 2);
        ctx.fill();
      }
    }
    requestAnimationFrame(frame);
  }
  requestAnimationFrame(frame);
})();

/* ================= MULTI-LANGUAGE (i18n) ENGINE ================= */
const I18N = {
  fa: {
    name: "فارسی", dir: "rtl",
    navTransfer: "انتقال", navAlerts: "هشدارها", navLog: "لاگ", navDrives: "هاردها",
    rescan: "اسکن مجدد", scanning: "در حال اسکن...",
    hardMode: "حالت هارد", freeMode: "حالت آزاد (نت PC)",
    modeTip: "روشن = ارسال خودکار از هارد | خاموش = حالت آزاد (عبور از نت PC)",
    bypassBanner: "⚠️ حالت آزاد (نت PC) فعال است — کنسول مستقیم از اینترنت PC دانلود می‌کند. پس از رد شدن قسمت خراب، سوییچ بالا را دوباره روشن کنید.",
    heroReady: "آماده — در انتظار اتصال کنسول",
    activeStream: "جریان مستقیم پروکسی",
    completed: "تکمیل شد",
    filesIndexed: "فایل ایندکس‌شده",
    readOnlyPlug: "فقط خواندنی • Plug & Play",
    activeDrives: (n) => `${n} هارد فعال`,
    noDrives: "هنوز هاردی اضافه نشده",
    updateAlerts: (n) => `${n} هشدار آپدیت`,
    alertsReadySub: (n) => n ? `${n} مورد آماده کپی لینک برای IDM` : "همه بازی‌ها و فایل‌ها آماده انتقال هستند",
    alertsTitle: "هشدار آپدیت، فایل ناقص و لینک‌های کمبود",
    copyAllIdm: "کپی همه لینک‌ها برای IDM", clear: "پاک کردن", noAlerts: "هیچ هشداری ثبت نشده است.",
    tagUpdate: "نیاز به آپدیت", tagIncomplete: "فایل ناقص روی هارد", tagMissing: "موجود نیست",
    copyIdm: "کپی لینک IDM", copy: "کپی",
    logTitle: "لاگ زنده PSX (ضد-هنگ و گروه‌بندی‌شده)",
    onlyData: "فقط فایل‌های دیتا (.pkg / .json)",
    pauseLog: "توقف نمایش", resumeLog: "ادامه نمایش (متوقف)",
    copyLogLinks: "کپی لینک‌های دیتا", noLogs: "موردی برای نمایش در لاگ نیست.",
    tagLocal: "از هارد", tagBypass: "حالت آزاد (نت PC)", tagOnline: "از اینترنت",
    drivesTitle: "هاردها و پوشه‌های متصل (Plug & Play خودکار — Read-Only)",
    addPathPlaceholder: "مثلاً H:\\ یا G:\\PS5_Data", addPathBtn: "افزودن مسیر",
    offlineTitle: "حالت بدون اینترنت (Offline Mode)",
    offlineDesc: "حذف مکث چک حجم سرور سونی در زمان قطع اینترنت (ارسال با ۰ ثانیه تأخیر)",
    dnsPrefix: "DNS پیشنهادی کنسول:",
    online: "متصل", offline: "قطع", remove: "حذف", filesWord: "فایل",
    lastScan: (c, s) => `${c} فایل • آخرین اسکن: ${s} ثانیه`,
    toastCopied: "لینک کپی شد — آماده Paste در IDM",
    toastNoLinks: "لینکی برای کپی وجود ندارد",
    toastBypassOn: "حالت آزاد (نت PC) فعال شد",
    toastBypassOff: "حالت خودکار هارد دوباره فعال شد",
    toastOfflineOn: "حالت بدون اینترنت فعال شد (۰ ثانیه مکث)",
    toastOfflineOff: "چک کردن حجم با سرور سونی فعال شد",
    toastScanned: "اسکن هاردها تکمیل شد",
    toastPathAdded: "مسیر اضافه و اسکن شد",
    toastLang: "زبان برنامه به فارسی تغییر کرد",
    pcDrivesTitle: "سلامت و ظرفیت همه هاردهای متصل به سیستم",
    refreshHealth: "به‌روزرسانی سلامت", refreshingHealth: "در حال بررسی...",
    healthLabel: "سلامت:", healthHealthy: "سالم", healthWarning: "کاهش سلامت", healthCritical: "خطرناک", healthUnknown: "نامشخص",
    capTotal: "ظرفیت کل", capUsed: "پرشده", capFree: "خالی", tempLabel: "دما", errorsLabel: "خطای دیسک",
    toastHealthRefreshed: "وضعیت سلامت هاردها به‌روزرسانی شد",
    fmtUpdateMsg: (m) => `بازی ${m.title_id} (${m.platform} • ${m.region}) نیاز به آپدیت دارد! روی هارد: ${m.local_version} | درخواستی کنسول: ${m.requested_version}`,
    fmtIncompleteMsg: (m) => `حجم روی هارد (${(m.local_size / (1024**3)).toFixed(2)} GB) با سرور سونی (${(m.remote_size / (1024**3)).toFixed(2)} GB) یکی نیست — احتمال فایل ناقص!`,
    fmtMissingMsg: (m) => `فایل روی هیچ‌کدام از هاردها پیدا نشد (${m.platform || ''} • ${m.region || ''})`
  },
  en: {
    name: "English", dir: "ltr",
    navTransfer: "Transfer", navAlerts: "Alerts", navLog: "Log", navDrives: "Drives",
    rescan: "Rescan", scanning: "Scanning...",
    hardMode: "Hard Mode", freeMode: "Free Mode (PC Net)",
    modeTip: "ON = Auto-serve from local drives | OFF = Free Mode (bypass via PC internet)",
    bypassBanner: "⚠️ Free Mode (PC Net) is ACTIVE — Console downloads directly via PC internet. Switch back ON once past the damaged chunk.",
    heroReady: "Ready — Waiting for Console",
    activeStream: "Active Proxy Stream",
    completed: "Completed",
    filesIndexed: "files indexed",
    readOnlyPlug: "Read-Only • Plug & Play",
    activeDrives: (n) => `${n} Active Drive${n === 1 ? '' : 's'}`,
    noDrives: "No drives configured",
    updateAlerts: (n) => `${n} Update Alert${n === 1 ? '' : 's'}`,
    alertsReadySub: (n) => n ? `${n} link${n === 1 ? '' : 's'} ready to copy for IDM` : "All games & files are ready to transfer",
    alertsTitle: "Update Alerts, Incomplete & Missing Files",
    copyAllIdm: "Copy All Links (IDM)", clear: "Clear", noAlerts: "No alerts recorded yet.",
    tagUpdate: "Update Needed", tagIncomplete: "Incomplete File", tagMissing: "Missing",
    copyIdm: "Copy IDM Link", copy: "Copy",
    logTitle: "Live PSX Log (Anti-Freeze Grouped)",
    onlyData: "Data files only (.pkg / .json)",
    pauseLog: "Pause View", resumeLog: "Resume View (Paused)",
    copyLogLinks: "Copy Data Links", noLogs: "No log entries to display.",
    tagLocal: "Local HDD", tagBypass: "Free Mode (PC Net)", tagOnline: "Online",
    drivesTitle: "Connected Drives & Folders (Auto Plug & Play — Read-Only)",
    addPathPlaceholder: "e.g. H:\\ or G:\\PS5_Data", addPathBtn: "Add Path",
    offlineTitle: "Offline Mode",
    offlineDesc: "Skip remote Sony size check when internet is down (0ms local start)",
    dnsPrefix: "Recommended Console DNS:",
    online: "Online", offline: "Offline", remove: "Remove", filesWord: "files",
    lastScan: (c, s) => `${c} files • Last scan: ${s}s`,
    toastCopied: "Link copied — ready to paste in IDM",
    toastNoLinks: "No links available to copy",
    toastBypassOn: "Free Mode (PC Net) enabled",
    toastBypassOff: "Auto Hard Drive Mode enabled",
    toastOfflineOn: "Offline Mode enabled (0ms delay)",
    toastOfflineOff: "Remote size verification enabled",
    toastScanned: "Drive scan completed",
    toastPathAdded: "Path added and indexed",
    toastLang: "Language switched to English",
    pcDrivesTitle: "All Connected PC Drives — Health & Storage",
    refreshHealth: "Refresh Health", refreshingHealth: "Checking...",
    healthLabel: "Health:", healthHealthy: "Healthy", healthWarning: "Health Warning", healthCritical: "Critical", healthUnknown: "Unknown",
    capTotal: "Total", capUsed: "Used", capFree: "Free", tempLabel: "Temp", errorsLabel: "Disk Errors",
    toastHealthRefreshed: "Disk health status refreshed",
    fmtUpdateMsg: (m) => `Game ${m.title_id} (${m.platform} • ${m.region}) needs an update! Local: ${m.local_version} | Requested: ${m.requested_version}`,
    fmtIncompleteMsg: (m) => `Local size (${(m.local_size / (1024**3)).toFixed(2)} GB) differs from Sony server (${(m.remote_size / (1024**3)).toFixed(2)} GB) — incomplete file!`,
    fmtMissingMsg: (m) => `File not found on any connected drive (${m.platform || ''} • ${m.region || ''})`
  },
  ar: {
    name: "العربية", dir: "rtl",
    navTransfer: "النقل", navAlerts: "التنبيهات", navLog: "السجل", navDrives: "الأقراص",
    rescan: "إعادة الفحص", scanning: "جاري الفحص...",
    hardMode: "وضع القرص", freeMode: "الوضع الحر (نت PC)",
    modeTip: "تشغيل = الإرسال التلقائي من الأقراص | إيقاف = التحميل من إنترنت الكمبيوتر",
    bypassBanner: "⚠️ الوضع الحر (نت PC) مفعل — يتم التحميل مباشرة من إنترنت الكمبيوتر. أعد تشغيله بعد تجاوز الجزء التالف.",
    heroReady: "جاهز — بانتظار اتصال الجهاز",
    activeStream: "بث بروكسي نشط",
    completed: "مكتمل",
    filesIndexed: "ملف مفهرس",
    readOnlyPlug: "للقراءة فقط • Plug & Play",
    activeDrives: (n) => `${n} أقراص نشطة`,
    noDrives: "لا توجد أقراص مضافة",
    updateAlerts: (n) => `${n} تنبيهات تحديث`,
    alertsReadySub: (n) => n ? `${n} روابط جاهزة للنسخ إلى IDM` : "جميع الألعاب والملفات جاهزة للنقل",
    alertsTitle: "تنبيهات التحديث والملفات الناقصة",
    copyAllIdm: "نسخ جميع الروابط لـ IDM", clear: "مسح", noAlerts: "لا توجد تنبيهات مسجلة.",
    tagUpdate: "يحتاج تحديث", tagIncomplete: "ملف ناقص", tagMissing: "غير موجود",
    copyIdm: "نسخ رابط IDM", copy: "نسخ",
    logTitle: "سجل PSX المباشر (ضد التعليق)",
    onlyData: "ملفات البيانات فقط (.pkg / .json)",
    pauseLog: "إيقاف العرض", resumeLog: "متابعة العرض (متوقف)",
    copyLogLinks: "نسخ روابط البيانات", noLogs: "لا توجد طلبات للعرض.",
    tagLocal: "من القرص", tagBypass: "الوضع الحر (نت PC)", tagOnline: "من الإنترنت",
    drivesTitle: "الأقراص والمجلدات المتصلة (تلقائي — للقراءة فقط)",
    addPathPlaceholder: "مثال: H:\\ أو G:\\PS5_Data", addPathBtn: "إضافة مسار",
    offlineTitle: "الوضع بدون إنترنت (Offline Mode)",
    offlineDesc: "تخطي فحص الحجم من سيرفر سوني عند انقطاع الإنترنت (بدون تأخير)",
    dnsPrefix: "DNS المقترح للجهاز:",
    online: "متصل", offline: "غير متصل", remove: "حذف", filesWord: "ملف",
    lastScan: (c, s) => `${c} ملف • آخر فحص: ${s} ثانية`,
    toastCopied: "تم نسخ الرابط — جاهز للصق في IDM",
    toastNoLinks: "لا توجد روابط للنسخ",
    toastBypassOn: "تم تفعيل الوضع الحر (نت PC)",
    toastBypassOff: "تم إعادة تفعيل وضع القرص التلقائي",
    toastOfflineOn: "تم تفعيل الوضع بدون إنترنت",
    toastOfflineOff: "تم تفعيل فحص الحجم من سوني",
    toastScanned: "اكتمل فحص الأقراص",
    toastPathAdded: "تمت إضافة المسار وفهرسته",
    toastLang: "تم تغيير اللغة إلى العربية",
    pcDrivesTitle: "صحة وسعة جميع الأقراص المتصلة بالكمبيوتر",
    refreshHealth: "تحديث الصحة", refreshingHealth: "جاري الفحص...",
    healthLabel: "الصحة:", healthHealthy: "سليم", healthWarning: "انخفاض الصحة", healthCritical: "خطر", healthUnknown: "غير معروف",
    capTotal: "الإجمالي", capUsed: "المستخدم", capFree: "الفارغ", tempLabel: "الحرارة", errorsLabel: "أخطاء القرص",
    toastHealthRefreshed: "تم تحديث حالة صحة الأقراص",
    fmtUpdateMsg: (m) => `اللعبة ${m.title_id} (${m.platform} • ${m.region}) تحتاج تحديث! المتوفر: ${m.local_version} | المطلوب: ${m.requested_version}`,
    fmtIncompleteMsg: (m) => `الحجم المحلي (${(m.local_size / (1024**3)).toFixed(2)} GB) لا يطابق سيرفر سوني (${(m.remote_size / (1024**3)).toFixed(2)} GB)!`,
    fmtMissingMsg: (m) => `الملف غير موجود على أي قرص (${m.platform || ''} • ${m.region || ''})`
  },
  tr: {
    name: "Türkçe", dir: "ltr",
    navTransfer: "Aktarım", navAlerts: "Uyarılar", navLog: "Kayıt", navDrives: "Diskler",
    rescan: "Yeniden Tara", scanning: "Taranıyor...",
    hardMode: "Disk Modu", freeMode: "Serbest (PC İnternet)",
    modeTip: "AÇIK = Disklerden otomatik gönder | KAPALI = PC internetinden indir",
    bypassBanner: "⚠️ Serbest Mod (PC İnternet) AKTİF — Konsol doğrudan PC internetinden indiriyor. Sorunlu kısım geçince tekrar açın.",
    heroReady: "Hazır — Konsol Bekleniyor",
    activeStream: "Aktif Proxy Akışı",
    completed: "Tamamlandı",
    filesIndexed: "dosya indekslendi",
    readOnlyPlug: "Salt Okunur • Tak ve Çalıştır",
    activeDrives: (n) => `${n} Aktif Disk`,
    noDrives: "Disk eklenmedi",
    updateAlerts: (n) => `${n} Güncelleme Uyarısı`,
    alertsReadySub: (n) => n ? `${n} bağlantı IDM için kopyalamaya hazır` : "Tüm oyunlar ve dosyalar aktarıma hazır",
    alertsTitle: "Güncelleme Uyarıları ve Eksik Dosyalar",
    copyAllIdm: "Tüm Linkleri Kopyala (IDM)", clear: "Temizle", noAlerts: "Henüz uyarı yok.",
    tagUpdate: "Güncelleme Gerekli", tagIncomplete: "Eksik Dosya", tagMissing: "Bulunamadı",
    copyIdm: "IDM Linkini Kopyala", copy: "Kopyala",
    logTitle: "Canlı PSX Kaydı (Donmayan Gruplu)",
    onlyData: "Sadece veri dosyaları (.pkg / .json)",
    pauseLog: "Görünümü Durdur", resumeLog: "Devam Et (Duraklatıldı)",
    copyLogLinks: "Veri Linklerini Kopyala", noLogs: "Gösterilecek kayıt yok.",
    tagLocal: "Yerel Disk", tagBypass: "Serbest (PC Net)", tagOnline: "İnternet",
    drivesTitle: "Bağlı Diskler ve Klasörler (Otomatik — Salt Okunur)",
    addPathPlaceholder: "örn. H:\\ veya G:\\PS5_Data", addPathBtn: "Yol Ekle",
    offlineTitle: "Çevrimdışı Mod (Offline Mode)",
    offlineDesc: "İnternet yokken Sony boyut kontrolünü atla (0ms başlangıç)",
    dnsPrefix: "Önerilen Konsol DNS:",
    online: "Bağlı", offline: "Bağlı Değil", remove: "Kaldır", filesWord: "dosya",
    lastScan: (c, s) => `${c} dosya • Son tarama: ${s}sn`,
    toastCopied: "Link kopyalandı — IDM'ye yapıştırmaya hazır",
    toastNoLinks: "Kopyalanacak link yok",
    toastBypassOn: "Serbest Mod (PC İnternet) açıldı",
    toastBypassOff: "Otomatik Disk Modu açıldı",
    toastOfflineOn: "Çevrimdışı Mod açıldı",
    toastOfflineOff: "Uzak boyut doğrulaması açıldı",
    toastScanned: "Disk taraması tamamlandı",
    toastPathAdded: "Yol eklendi ve tarandı",
    toastLang: "Dil Türkçe olarak değiştirildi",
    pcDrivesTitle: "Bağlı Tüm PC Diskleri — Sağlık ve Kapasite",
    refreshHealth: "Sağlığı Yenile", refreshingHealth: "Kontrol...",
    healthLabel: "Sağlık:", healthHealthy: "Sağlıklı", healthWarning: "Sağlık Düştü", healthCritical: "Kritik", healthUnknown: "Bilinmiyor",
    capTotal: "Toplam", capUsed: "Dolu", capFree: "Boş", tempLabel: "Sıcaklık", errorsLabel: "Disk Hatası",
    toastHealthRefreshed: "Disk sağlık durumu güncellendi",
    fmtUpdateMsg: (m) => `${m.title_id} (${m.platform} • ${m.region}) güncelleme gerekiyor! Diskte: ${m.local_version} | İstenen: ${m.requested_version}`,
    fmtIncompleteMsg: (m) => `Disk boyutu (${(m.local_size / (1024**3)).toFixed(2)} GB) Sony sunucusuyla (${(m.remote_size / (1024**3)).toFixed(2)} GB) uyuşmuyor!`,
    fmtMissingMsg: (m) => `Dosya hiçbir diskte bulunamadı (${m.platform || ''} • ${m.region || ''})`
  },
  ru: {
    name: "Русский", dir: "ltr",
    navTransfer: "Передача", navAlerts: "События", navLog: "Лог", navDrives: "Диски",
    rescan: "Сканировать", scanning: "Сканирование...",
    hardMode: "Режим диска", freeMode: "Свободный (Интернет)",
    modeTip: "ВКЛ = Автоотдача с дисков | ВЫКЛ = Загрузка через интернет ПК",
    bypassBanner: "⚠️ Свободный режим (Интернет ПК) АКТИВЕН — Консоль качает напрямую из интернета. Включите обратно после обхода сбойного участка.",
    heroReady: "Готов — Ожидание консоли",
    activeStream: "Активный поток прокси",
    completed: "Завершено",
    filesIndexed: "файлов в индексе",
    readOnlyPlug: "Только чтение • Plug & Play",
    activeDrives: (n) => `${n} активн. диск(ов)`,
    noDrives: "Диски не добавлены",
    updateAlerts: (n) => `${n} уведомлений`,
    alertsReadySub: (n) => n ? `${n} ссылок готовы для IDM` : "Все игры и файлы готовы к передаче",
    alertsTitle: "Обновления, повреждённые и отсутствующие файлы",
    copyAllIdm: "Копировать все ссылки (IDM)", clear: "Очистить", noAlerts: "Уведомлений пока нет.",
    tagUpdate: "Нужно обновление", tagIncomplete: "Неполный файл", tagMissing: "Не найден",
    copyIdm: "Копировать для IDM", copy: "Копировать",
    logTitle: "Живой лог PSX (без зависаний)",
    onlyData: "Только файлы данных (.pkg / .json)",
    pauseLog: "Пауза", resumeLog: "Продолжить (Пауза)",
    copyLogLinks: "Копировать ссылки данных", noLogs: "Записей в логе нет.",
    tagLocal: "С диска", tagBypass: "Свободный (ПК)", tagOnline: "Интернет",
    drivesTitle: "Подключённые диски и папки (Авто — Только чтение)",
    addPathPlaceholder: "напр. H:\\ или G:\\PS5_Data", addPathBtn: "Добавить путь",
    offlineTitle: "Офлайн-режим (Offline Mode)",
    offlineDesc: "Пропустить проверку размера на сервере Sony (мгновенный старт)",
    dnsPrefix: "Рекомендуемый DNS консоли:",
    online: "Подключён", offline: "Отключён", remove: "Удалить", filesWord: "файлов",
    lastScan: (c, s) => `${c} файлов • Скан: ${s}с`,
    toastCopied: "Ссылка скопирована для IDM",
    toastNoLinks: "Нет ссылок для копирования",
    toastBypassOn: "Свободный режим (Интернет ПК) включён",
    toastBypassOff: "Авторежим дисков включён",
    toastOfflineOn: "Офлайн-режим включён",
    toastOfflineOff: "Проверка размера включена",
    toastScanned: "Сканирование дисков завершено",
    toastPathAdded: "Путь добавлен и проиндексирован",
    toastLang: "Язык изменён на Русский",
    pcDrivesTitle: "Все диски ПК — Здоровье и объём",
    refreshHealth: "Обновить статус", refreshingHealth: "Проверка...",
    healthLabel: "Здоровье:", healthHealthy: "Хорошее", healthWarning: "Снижено", healthCritical: "Критично", healthUnknown: "Неизвестно",
    capTotal: "Всего", capUsed: "Занято", capFree: "Свободно", tempLabel: "Темп.", errorsLabel: "Ошибки диска",
    toastHealthRefreshed: "Состояние дисков обновлено",
    fmtUpdateMsg: (m) => `Игре ${m.title_id} (${m.platform} • ${m.region}) нужно обновление! На диске: ${m.local_version} | Запрошено: ${m.requested_version}`,
    fmtIncompleteMsg: (m) => `Размер на диске (${(m.local_size / (1024**3)).toFixed(2)} ГБ) не совпадает с сервером Sony (${(m.remote_size / (1024**3)).toFixed(2)} ГБ)!`,
    fmtMissingMsg: (m) => `Файл не найден ни на одном диске (${m.platform || ''} • ${m.region || ''})`
  },
  zh: {
    name: "中文", dir: "ltr",
    navTransfer: "传输", navAlerts: "提醒", navLog: "日志", navDrives: "硬盘",
    rescan: "重新扫描", scanning: "扫描中...",
    hardMode: "硬盘模式", freeMode: "直连网络",
    modeTip: "开 = 自动从本地硬盘传输 | 关 = 临时走电脑网络下载",
    bypassBanner: "⚠️ 直连网络模式已开启 — 主机正在直接通过电脑网络下载。跳过损坏片段后请重新打开硬盘模式。",
    heroReady: "就绪 — 等待主机连接",
    activeStream: "本地代理传输中",
    completed: "已完成",
    filesIndexed: "个已索引文件",
    readOnlyPlug: "只读保护 • 即插即用",
    activeDrives: (n) => `${n} 个活动硬盘`,
    noDrives: "未配置硬盘",
    updateAlerts: (n) => `${n} 条更新提醒`,
    alertsReadySub: (n) => n ? `${n} 个链接可复制到 IDM` : "所有游戏与数据文件已就绪",
    alertsTitle: "更新提醒、不完整与缺失文件",
    copyAllIdm: "复制全部链接 (IDM)", clear: "清空", noAlerts: "暂无提醒记录。",
    tagUpdate: "需要更新", tagIncomplete: "文件不完整", tagMissing: "未找到",
    copyIdm: "复制 IDM 链接", copy: "复制",
    logTitle: "实时 PSX 日志（防卡顿分组）",
    onlyData: "仅显示数据文件 (.pkg / .json)",
    pauseLog: "暂停刷新", resumeLog: "继续刷新（已暂停）",
    copyLogLinks: "复制数据链接", noLogs: "暂无日志条目。",
    tagLocal: "本地硬盘", tagBypass: "直连网络", tagOnline: "在线",
    drivesTitle: "已连接的硬盘与目录（自动即插即用 — 只读）",
    addPathPlaceholder: "例如 H:\\ 或 G:\\PS5_Data", addPathBtn: "添加路径",
    offlineTitle: "离线模式 (Offline Mode)",
    offlineDesc: "断网时跳过索尼服务器文件大小校验（0延迟直接传输）",
    dnsPrefix: "推荐主机 DNS:",
    online: "在线", offline: "离线", remove: "移除", filesWord: "个文件",
    lastScan: (c, s) => `${c} 个文件 • 上次扫描: ${s}秒`,
    toastCopied: "链接已复制 — 可粘贴到 IDM",
    toastNoLinks: "没有可复制的链接",
    toastBypassOn: "已开启直连网络模式",
    toastBypassOff: "已恢复自动硬盘模式",
    toastOfflineOn: "已开启离线模式",
    toastOfflineOff: "已开启远程大小校验",
    toastScanned: "硬盘扫描完成",
    toastPathAdded: "路径已添加并完成索引",
    toastLang: "界面语言已切换为中文",
    pcDrivesTitle: "已连接的所有电脑硬盘 — 健康度与容量",
    refreshHealth: "刷新健康度", refreshingHealth: "检测中...",
    healthLabel: "健康度:", healthHealthy: "良好", healthWarning: "健康下降", healthCritical: "危险", healthUnknown: "未知",
    capTotal: "总容量", capUsed: "已用", capFree: "可用", tempLabel: "温度", errorsLabel: "磁盘错误",
    toastHealthRefreshed: "硬盘健康状态已更新",
    fmtUpdateMsg: (m) => `游戏 ${m.title_id} (${m.platform} • ${m.region}) 需要更新！本地版本: ${m.local_version} | 主机请求: ${m.requested_version}`,
    fmtIncompleteMsg: (m) => `本地大小 (${(m.local_size / (1024**3)).toFixed(2)} GB) 与索尼服务器 (${(m.remote_size / (1024**3)).toFixed(2)} GB) 不一致！`,
    fmtMissingMsg: (m) => `所有硬盘中均未找到此文件 (${m.platform || ''} • ${m.region || ''})`
  },
  es: {
    name: "Español", dir: "ltr",
    navTransfer: "Transferir", navAlerts: "Alertas", navLog: "Registro", navDrives: "Discos",
    rescan: "Reescanear", scanning: "Escaneando...",
    hardMode: "Modo Disco", freeMode: "Libre (Red PC)",
    modeTip: "ON = Servir desde discos locales | OFF = Descargar desde internet del PC",
    bypassBanner: "⚠️ Modo Libre (Red PC) ACTIVO — La consola descarga directo de internet. Vuelve a activarlo al pasar el tramo dañado.",
    heroReady: "Listo — Esperando consola",
    activeStream: "Flujo Proxy Activo",
    completed: "Completado",
    filesIndexed: "archivos indexados",
    readOnlyPlug: "Solo lectura • Plug & Play",
    activeDrives: (n) => `${n} Disco${n === 1 ? '' : 's'} Activo${n === 1 ? '' : 's'}`,
    noDrives: "Sin discos configurados",
    updateAlerts: (n) => `${n} Alerta${n === 1 ? '' : 's'}`,
    alertsReadySub: (n) => n ? `${n} enlaces listos para copiar en IDM` : "Todos los archivos están listos",
    alertsTitle: "Alertas de actualización y archivos faltantes",
    copyAllIdm: "Copiar todo (IDM)", clear: "Limpiar", noAlerts: "No hay alertas registradas.",
    tagUpdate: "Requiere actualización", tagIncomplete: "Archivo incompleto", tagMissing: "No encontrado",
    copyIdm: "Copiar enlace IDM", copy: "Copiar",
    logTitle: "Registro PSX en vivo (sin bloqueos)",
    onlyData: "Solo archivos de datos (.pkg / .json)",
    pauseLog: "Pausar vista", resumeLog: "Reanudar (Pausado)",
    copyLogLinks: "Copiar enlaces de datos", noLogs: "Sin entradas en el registro.",
    tagLocal: "Disco local", tagBypass: "Modo Libre", tagOnline: "En línea",
    drivesTitle: "Discos y carpetas conectados (Automático — Solo lectura)",
    addPathPlaceholder: "ej. H:\\ o G:\\PS5_Data", addPathBtn: "Añadir ruta",
    offlineTitle: "Modo sin conexión (Offline)",
    offlineDesc: "Omitir verificación de tamaño de Sony sin internet (inicio 0ms)",
    dnsPrefix: "DNS recomendado:",
    online: "Conectado", offline: "Desconectado", remove: "Quitar", filesWord: "archivos",
    lastScan: (c, s) => `${c} archivos • Escaneo: ${s}s`,
    toastCopied: "Enlace copiado — listo para IDM",
    toastNoLinks: "No hay enlaces para copiar",
    toastBypassOn: "Modo Libre (Red PC) activado",
    toastBypassOff: "Modo Disco automático activado",
    toastOfflineOn: "Modo sin conexión activado",
    toastOfflineOff: "Verificación remota activada",
    toastScanned: "Escaneo de discos completado",
    toastPathAdded: "Ruta añadida e indexada",
    toastLang: "Idioma cambiado a Español",
    pcDrivesTitle: "Todos los discos del PC — Salud y capacidad",
    refreshHealth: "Actualizar salud", refreshingHealth: "Comprobando...",
    healthLabel: "Salud:", healthHealthy: "Saludable", healthWarning: "Salud baja", healthCritical: "Crítico", healthUnknown: "Desconocido",
    capTotal: "Total", capUsed: "Usado", capFree: "Libre", tempLabel: "Temp.", errorsLabel: "Errores",
    toastHealthRefreshed: "Estado de salud de discos actualizado",
    fmtUpdateMsg: (m) => `El juego ${m.title_id} (${m.platform} • ${m.region}) necesita actualización. Local: ${m.local_version} | Solicitado: ${m.requested_version}`,
    fmtIncompleteMsg: (m) => `Tamaño local (${(m.local_size / (1024**3)).toFixed(2)} GB) distinto al servidor Sony (${(m.remote_size / (1024**3)).toFixed(2)} GB).`,
    fmtMissingMsg: (m) => `Archivo no encontrado en ningún disco (${m.platform || ''} • ${m.region || ''})`
  },
  fr: {
    name: "Français", dir: "ltr",
    navTransfer: "Transfert", navAlerts: "Alertes", navLog: "Journal", navDrives: "Disques",
    rescan: "Rescanner", scanning: "Scan...",
    hardMode: "Mode Disque", freeMode: "Libre (Net PC)",
    modeTip: "ON = Envoi auto depuis les disques | OFF = Téléchargement via internet du PC",
    bypassBanner: "⚠️ Mode Libre (Net PC) ACTIF — La console télécharge via internet. Réactivez après le segment corrompu.",
    heroReady: "Prêt — En attente de la console",
    activeStream: "Flux Proxy Actif",
    completed: "Terminé",
    filesIndexed: "fichiers indexés",
    readOnlyPlug: "Lecture seule • Plug & Play",
    activeDrives: (n) => `${n} Disque${n === 1 ? '' : 's'} Actif${n === 1 ? '' : 's'}`,
    noDrives: "Aucun disque configuré",
    updateAlerts: (n) => `${n} Alerte${n === 1 ? '' : 's'}`,
    alertsReadySub: (n) => n ? `${n} lien(s) prêt(s) pour IDM` : "Tous les jeux et fichiers sont prêts",
    alertsTitle: "Alertes de mise à jour et fichiers manquants",
    copyAllIdm: "Tout copier (IDM)", clear: "Effacer", noAlerts: "Aucune alerte enregistrée.",
    tagUpdate: "Mise à jour requise", tagIncomplete: "Fichier incomplet", tagMissing: "Introuvable",
    copyIdm: "Copier lien IDM", copy: "Copier",
    logTitle: "Journal PSX en direct (anti-gel)",
    onlyData: "Fichiers de données uniquement (.pkg / .json)",
    pauseLog: "Pause", resumeLog: "Reprendre (En pause)",
    copyLogLinks: "Copier liens de données", noLogs: "Aucune entrée dans le journal.",
    tagLocal: "Disque local", tagBypass: "Mode Libre", tagOnline: "En ligne",
    drivesTitle: "Disques et dossiers connectés (Auto — Lecture seule)",
    addPathPlaceholder: "ex. H:\\ ou G:\\PS5_Data", addPathBtn: "Ajouter",
    offlineTitle: "Mode hors ligne (Offline)",
    offlineDesc: "Ignorer la vérification Sony sans internet (démarrage 0ms)",
    dnsPrefix: "DNS recommandé :",
    online: "Connecté", offline: "Déconnecté", remove: "Retirer", filesWord: "fichiers",
    lastScan: (c, s) => `${c} fichiers • Scan : ${s}s`,
    toastCopied: "Lien copié — prêt pour IDM",
    toastNoLinks: "Aucun lien à copier",
    toastBypassOn: "Mode Libre (Net PC) activé",
    toastBypassOff: "Mode Disque automatique activé",
    toastOfflineOn: "Mode hors ligne activé",
    toastOfflineOff: "Vérification de taille activée",
    toastScanned: "Scan des disques terminé",
    toastPathAdded: "Chemin ajouté et indexé",
    toastLang: "Langue changée en Français",
    pcDrivesTitle: "Tous les disques du PC — Santé et capacité",
    refreshHealth: "Actualiser santé", refreshingHealth: "Vérification...",
    healthLabel: "Santé :", healthHealthy: "Bon état", healthWarning: "Santé réduite", healthCritical: "Critique", healthUnknown: "Inconnu",
    capTotal: "Total", capUsed: "Utilisé", capFree: "Libre", tempLabel: "Temp.", errorsLabel: "Erreurs",
    toastHealthRefreshed: "État de santé des disques mis à jour",
    fmtUpdateMsg: (m) => `Le jeu ${m.title_id} (${m.platform} • ${m.region}) nécessite une mise à jour ! Local : ${m.local_version} | Demandé : ${m.requested_version}`,
    fmtIncompleteMsg: (m) => `Taille locale (${(m.local_size / (1024**3)).toFixed(2)} Go) différente du serveur Sony (${(m.remote_size / (1024**3)).toFixed(2)} Go) !`,
    fmtMissingMsg: (m) => `Fichier introuvable sur les disques (${m.platform || ''} • ${m.region || ''})`
  }
};

const I18N_EXTRA = {
  fa: {
    navUpdates: "آپدیت", navTimer: "تایمر",
    updTitle: "مدیریت و انتقال هوشمند آپدیت (PS5 / PS4)",
    updSub: "هارد جدید وصل‌شده را انتخاب کن تا آپدیت‌های جدیدتر PPSA و CUSA را تشخیص دهد و با اجازه تو و بدون خرابی فایل منتقل کند",
    updScanBtn: "اسکن و مقایسه آپدیت‌ها", updScanning: "در حال مقایسه...",
    updSourceLbl: "هارد یا پوشه مبدأ (آپدیت‌های جدید — Read-Only):",
    updSourcePh: "یا مسیر دلخواه مثلاً G:\\Updates",
    updTargetsLbl: "هاردهای آرشیو مقصد (سیستم):",
    updTargetHint: "فایل‌های PS5 پارت‌به‌پارت ایمن جایگزین می‌شوند؛ فایل بیس PS4 دست‌نخورده می‌ماند.",
    updEmpty: "هارد مبدأ را انتخاب کن و روی «اسکن و مقایسه آپدیت‌ها» بزن.",
    updNoMatches: "آپدیت جدیدتری برای بازی‌های موجود در آرشیو پیدا نشد (یا همه بازی‌ها به‌روز هستند).",
    updCancelJob: "لغو انتقال",
    updSummaryPs5: (n) => `${n} آپدیت PS5 آماده`,
    updSummaryPs4: (n) => `${n} آپدیت PS4 آماده`,
    updSummaryUpToDate: (n) => `${n} بازی به‌روز`,
    updSummaryUnmatched: (n) => `${n} مورد خارج از آرشیو`,
    updDestFolder: "پوشه مقصد:", updFreeSpace: "فضای آزاد:",
    updNewFiles: "فایل‌های آپدیت جدید (مبدأ):", updOldFiles: "فایل‌های قدیمی در مقصد:",
    updBaseProtected: (n) => `🔒 ${n} فایل بیس بازی محفوظ می‌ماند`,
    updLowSpaceWarn: "⚠️ فضای خالی مقصد کمتر از یک پارت کامل است (حالت حذف قبل از کپی در پنجره تأیید موجود است)",
    updBtnPs5Apply: "تأیید و جایگزینی ایمن PS5",
    updBtnPs4Del: (n) => `مرحله ۱: تأیید و حذف آپدیت قدیمی (${n} فایل)`,
    updBtnPs4Copy: (n) => `مرحله ۲: تأیید و انتقال آپدیت جدید (${n} فایل)`,
    updStep1Done: "آپدیت قدیمی پاک شد ✓ — آماده مرحله ۲",
    updDoneBadge: "با موفقیت منتقل و جایگزین شد ✓",
    updPhaseCopy: "در حال کپی ایمن...", updPhaseVerify: "در حال تأیید سلامت حجم...", updPhaseDel: "در حال حذف نسخه قدیمی...",
    modalCancel: "انصراف", modalConfirm: "تأیید و اجرا", modalDeleteBtn: "بله، پاک کن", modalCopyBtn: "بله، منتقل کن",
    modalPs5Title: "تأیید جایگزینی ایمن آپدیت PS5",
    modalPs5Desc: (it) => `آپدیت جدید ${it.title_id} (${it.old_version} → ${it.new_version}) به صورت پارت‌به‌پارت (کپی موقت + تأیید حجم سالم) به پوشه مقصد منتقل و جایگزین نسخه قدیمی می‌شود. فایل هارد مبدأ اصلاً تغییر نمی‌کند.`,
    modalDeleteFirstLbl: "فضای هارد مقصد کم است: اول فایل‌های قدیمی همین بازی را پاک کن و بعد جدیدها را کپی کن",
    modalPs4DelTitle: "مرحله ۱: تأیید حذف فایل‌های آپدیت قدیمی PS4",
    modalPs4DelDesc: (it) => `فقط فایل‌های آپدیت قدیمی زیر برای ${it.title_id} پاک می‌شوند (فایل‌های بیس بازی اصلاً دست نمی‌خورند). آیا اجازه حذف این فایل‌ها را می‌دهی؟`,
    modalPs4CopyTitle: "مرحله ۲: تأیید انتقال آپدیت جدید PS4",
    modalPs4CopyDesc: (it) => `آپدیت جدید ${it.title_id} (${it.new_version}) به صورت ایمن (با تأیید سلامت حجم) به پوشه بازی منتقل می‌شود. ادامه می‌دهی؟`,
    toastUpdScanDone: "مقایسه آپدیت‌ها انجام شد",
    toastUpdPs5Started: "انتقال ایمن PS5 شروع شد",
    toastUpdPs4Deleted: "آپدیت قدیمی PS4 پاک شد — حالا برای انتقال جدید تأیید بده",
    toastUpdPs4Started: "انتقال ایمن آپدیت جدید PS4 شروع شد",
    toastUpdCancelled: "درخواست لغو انتقال ارسال شد",
    timerTitle: "تایمر خاموشی خودکار کامپیوتر",
    timerSub: "بعد از تمام شدن انتقال دیتای PS5 / PS4 و گذشت زمان اطمینان، کامپیوتر را خودکار خاموش یا Sleep می‌کند",
    timerOn: "فعال", timerOff: "غیرفعال",
    timerCancelBtn: "لغو فوری خاموشی",
    timerModeLbl: "شرط اجرا (حالت تایمر):",
    timerModeAfter: "پس از اتمام انتقال دیتای PS4 / PS5",
    timerModeCountdown: "شمارش معکوس دستی",
    timerActionLbl: "عملیات در پایان تایمر:",
    timerActionShutdown: "خاموش کردن کامپیوتر (Shutdown)",
    timerActionSleep: "حالت خواب (Sleep)",
    timerGraceLbl: "زمان اطمینان پس از اتمام آخرین پارت (تا بین پارت‌ها وسط کار خاموش نشود):",
    timerCountdownLbl: "مدت زمان شمارش معکوس دستی:",
    timerStateOff: "غیرفعال",
    timerStateWaiting: "در انتظار شروع انتقال PS4 / PS5...",
    timerStateTransferring: "در حال انتقال دیتا (تایمر آماده)",
    timerStateCountdown: "شمارش معکوس خاموشی فعال است!",
    timerStateTriggered: "دستور خاموشی صادر شد (۱۵ ثانیه فرصت لغو)",
    timerDescOff: "تایمر خاموش است. برای فعال‌سازی سوییچ بالا را روشن کن.",
    timerDescWaiting: "تایمر آماده است؛ به محض شروع و اتمام انتقال دیتای کنسول، شمارش معکوس آغاز می‌شود.",
    timerDescTransferring: "انتقال دیتای کنسول در جریان است — کامپیوتر تا پایان کامل انتقال + زمان اطمینان روشن می‌ماند.",
    timerDescCountdown: (act) => `انتقال تمام شد! اگر درخواست جدیدی از کنسول نیاید، پس از پایان شمارش معکوس کامپیوتر ${act} می‌شود.`,
    timerDescTriggered: "دستور خاموشی به ویندوز ارسال شد. با دکمه لغو می‌توانی فوری متوقفش کنی.",
    timerWordShutdown: "خاموش", timerWordSleep: "وارد حالت Sleep",
    timerConsoleTip: "💡 نکته درباره کنسول PS5 / PS4: سونی به برنامه‌های کامپیوتر اجازه خاموش کردن کنسول از شبکه را نمی‌دهد. برای خاموشی خودکار خود کنسول پس از پایان دانلود، در تنظیمات کنسول بخش Power Saving (Rest Mode) زمان بیکاری را روی ۲۰ دقیقه بگذارید.",
    toastTimerOn: "تایمر خاموشی خودکار فعال شد",
    toastTimerOff: "تایمر خاموشی لغو و غیرفعال شد"
  },
  en: {
    navUpdates: "Updates", navTimer: "Timer",
    updTitle: "Smart Update Manager (PS5 / PS4)",
    updSub: "Select your newly connected HDD to detect newer PPSA & CUSA updates and transfer them safely with your permission",
    updScanBtn: "Scan & Compare Updates", updScanning: "Comparing...",
    updSourceLbl: "Source Drive / Folder (New Updates — Read-Only):",
    updSourcePh: "Or custom path e.g. G:\\Updates",
    updTargetsLbl: "Destination Archive Drives (PC):",
    updTargetHint: "PS5 files replace safely part-by-part; PS4 Base Game files are strictly protected.",
    updEmpty: "Select a source drive and click \"Scan & Compare Updates\".",
    updNoMatches: "No newer updates found for games in your archive (everything is already up to date).",
    updCancelJob: "Cancel Transfer",
    updSummaryPs5: (n) => `${n} PS5 Ready`,
    updSummaryPs4: (n) => `${n} PS4 Ready`,
    updSummaryUpToDate: (n) => `${n} Up to Date`,
    updSummaryUnmatched: (n) => `${n} Not in Archive`,
    updDestFolder: "Destination:", updFreeSpace: "Free Space:",
    updNewFiles: "New Update Files (Source):", updOldFiles: "Old Files in Destination:",
    updBaseProtected: (n) => `🔒 ${n} Base Game file(s) protected`,
    updLowSpaceWarn: "⚠️ Low destination free space for atomic copy (delete-old-first option available in confirm dialog)",
    updBtnPs5Apply: "Approve & Safe Overwrite PS5",
    updBtnPs4Del: (n) => `Step 1: Confirm & Delete Old Update (${n} files)`,
    updBtnPs4Copy: (n) => `Step 2: Confirm & Transfer New Update (${n} files)`,
    updStep1Done: "Old update deleted ✓ — Ready for Step 2",
    updDoneBadge: "Transferred & Updated Successfully ✓",
    updPhaseCopy: "Copying safely...", updPhaseVerify: "Verifying file integrity...", updPhaseDel: "Removing old version...",
    modalCancel: "Cancel", modalConfirm: "Confirm", modalDeleteBtn: "Yes, Delete Old", modalCopyBtn: "Yes, Transfer Now",
    modalPs5Title: "Confirm Safe PS5 Update Overwrite",
    modalPs5Desc: (it) => `New PS5 update ${it.title_id} (${it.old_version} → ${it.new_version}) will be copied safely part-by-part (.psx_tmp + size verification) and replace the old version. Source HDD stays untouched.`,
    modalDeleteFirstLbl: "Low disk space: delete old files of this game first, then copy the new ones",
    modalPs4DelTitle: "Step 1: Confirm Deleting Old PS4 Update",
    modalPs4DelDesc: (it) => `Only the old PS4 update files below for ${it.title_id} will be deleted (Base Game files are NEVER touched). Allow deletion?`,
    modalPs4CopyTitle: "Step 2: Confirm Transferring New PS4 Update",
    modalPs4CopyDesc: (it) => `New PS4 update ${it.title_id} (${it.new_version}) will be safely copied with integrity check to the game folder. Proceed?`,
    toastUpdScanDone: "Update comparison complete",
    toastUpdPs5Started: "Safe PS5 update transfer started",
    toastUpdPs4Deleted: "Old PS4 update deleted — now confirm Step 2 to transfer",
    toastUpdPs4Started: "Safe PS4 update transfer started",
    toastUpdCancelled: "Cancellation requested",
    timerTitle: "Auto-Shutdown Timer",
    timerSub: "Automatically shut down or sleep this PC once PS5 / PS4 data transfers finish and the idle grace period expires",
    timerOn: "Enabled", timerOff: "Disabled",
    timerCancelBtn: "Cancel Shutdown",
    timerModeLbl: "Trigger Mode:",
    timerModeAfter: "After PS4 / PS5 Transfer Finishes",
    timerModeCountdown: "Manual Countdown",
    timerActionLbl: "Power Action:",
    timerActionShutdown: "Shut Down PC",
    timerActionSleep: "Sleep PC",
    timerGraceLbl: "Idle Grace Delay after last part finishes (prevents shutting down between .pkg parts):",
    timerCountdownLbl: "Manual Countdown Duration:",
    timerStateOff: "Disabled",
    timerStateWaiting: "Waiting for PS4 / PS5 Transfer...",
    timerStateTransferring: "Transfer Active (Armed)",
    timerStateCountdown: "Shutdown Countdown Active!",
    timerStateTriggered: "Shutdown Issued (15s to cancel)",
    timerDescOff: "Timer is off. Turn on the switch above to arm auto-shutdown.",
    timerDescWaiting: "Armed — countdown will begin automatically once console data transfer starts and completes.",
    timerDescTransferring: "Console data transfer in progress — PC stays awake until transfer completes + grace delay.",
    timerDescCountdown: (act) => `Transfer finished! Unless new console requests arrive, PC will ${act} when countdown hits zero.`,
    timerDescTriggered: "Windows shutdown command sent. Click Cancel immediately to abort.",
    timerWordShutdown: "shut down", timerWordSleep: "go to sleep",
    timerConsoleTip: "💡 Note about PS5 / PS4 console power: Sony does not allow PC apps to power off stock consoles over LAN. To auto-sleep the console too, enable Power Saving / Rest Mode idle timer (e.g. 20 min) in your PS5/PS4 Settings.",
    toastTimerOn: "Auto-shutdown timer armed",
    toastTimerOff: "Auto-shutdown timer cancelled"
  },
  ar: {
    navUpdates: "التحديثات", navTimer: "المؤقت",
    updTitle: "مدير التحديثات الذكي (PS5 / PS4)",
    updSub: "اختر القرص الخارجي الجديد لاكتشاف تحديثات PPSA و CUSA الأحدث ونقلها بأمان بعد موافقتك",
    updScanBtn: "فحص ومقارنة التحديثات", updScanning: "جارٍ المقارنة...",
    updSourceLbl: "قرص المصدر (التحديثات الجديدة — قراءة فقط):",
    updSourcePh: "أو مسار مخصص مثل G:\\Updates",
    updTargetsLbl: "أقراص الأرشيف الوجهة (الكمبيوتر):",
    updTargetHint: "يتم استبدال ملفات PS5 بأمان جزءاً بجزء؛ ملفات اللعبة الأساسية لـ PS4 محمية تماماً.",
    updEmpty: "اختر قرص المصدر واضغط «فحص ومقارنة التحديثات».",
    updNoMatches: "لم يتم العثور على تحديثات أحدث للألعاب الموجودة في الأرشيف.",
    updCancelJob: "إلغاء النقل",
    updSummaryPs5: (n) => `${n} تحديث PS5 جاهز`, updSummaryPs4: (n) => `${n} تحديث PS4 جاهز`,
    updSummaryUpToDate: (n) => `${n} محدّثة`, updSummaryUnmatched: (n) => `${n} خارج الأرشيف`,
    updDestFolder: "المجلد الوجهة:", updFreeSpace: "المساحة الحرة:",
    updNewFiles: "ملفات التحديث الجديد:", updOldFiles: "الملفات القديمة في الوجهة:",
    updBaseProtected: (n) => `🔒 ${n} ملفات أساسية محمية`,
    updLowSpaceWarn: "⚠️ المساحة الحرة منخفضة (يمكنك تفعيل الحذف أولاً في نافذة التأكيد)",
    updBtnPs5Apply: "موافقة واستبدال آمن لـ PS5",
    updBtnPs4Del: (n) => `الخطوة 1: تأكيد وحذف التحديث القديم (${n} ملف)`,
    updBtnPs4Copy: (n) => `الخطوة 2: تأكيد ونقل التحديث الجديد (${n} ملف)`,
    updStep1Done: "تم حذف التحديث القديم ✓ — جاهز للخطوة 2", updDoneBadge: "تم النقل والتحديث بنجاح ✓",
    updPhaseCopy: "جارٍ النسخ بأمان...", updPhaseVerify: "التحقق من سلامة الملف...", updPhaseDel: "حذف النسخة القديمة...",
    modalCancel: "إلغاء", modalConfirm: "تأكيد", modalDeleteBtn: "نعم، احذف القديم", modalCopyBtn: "نعم، انقل الآن",
    modalPs5Title: "تأكيد استبدال تحديث PS5 بأمان",
    modalPs5Desc: (it) => `سيتم نسخ تحديث ${it.title_id} (${it.old_version} → ${it.new_version}) بأمان والتحقق من الحجم قبل استبدال القديم.`,
    modalDeleteFirstLbl: "المساحة منخفضة: احذف الملفات القديمة لهذه اللعبة أولاً ثم انسخ الجديدة",
    modalPs4DelTitle: "الخطوة 1: تأكيد حذف تحديث PS4 القديم",
    modalPs4DelDesc: (it) => `سيتم حذف ملفات التحديث القديمة فقط للعبة ${it.title_id} دون لمس ملفات اللعبة الأساسية. هل توافق؟`,
    modalPs4CopyTitle: "الخطوة 2: تأكيد نقل تحديث PS4 الجديد",
    modalPs4CopyDesc: (it) => `سيتم نقل التحديث الجديد ${it.title_id} (${it.new_version}) بأمان إلى مجلد اللعبة. متابعة؟`,
    toastUpdScanDone: "اكتملت مقارنة التحديثات", toastUpdPs5Started: "بدأ نقل تحديث PS5 الآمن",
    toastUpdPs4Deleted: "تم حذف تحديث PS4 القديم — أكد الخطوة 2 للنقل", toastUpdPs4Started: "بدأ نقل تحديث PS4 الجديد",
    toastUpdCancelled: "تم طلب الإلغاء",
    timerTitle: "مؤقت إيقاف التشغيل التلقائي",
    timerSub: "إيقاف تشغيل الكمبيوتر تلقائياً بعد انتهاء نقل بيانات PS5 / PS4 وانتهاء مهلة الأمان",
    timerOn: "مفعّل", timerOff: "معطّل", timerCancelBtn: "إلغاء الإيقاف فوراً",
    timerModeLbl: "وضع التشغيل:", timerModeAfter: "بعد انتهاء نقل بيانات PS4 / PS5", timerModeCountdown: "عد تنازلي يدوي",
    timerActionLbl: "الإجراء:", timerActionShutdown: "إيقاف تشغيل الكمبيوتر", timerActionSleep: "وضع السكون (Sleep)",
    timerGraceLbl: "مهلة الأمان بعد آخر ملف (لمنع الإيقاف بين أجزاء pkg):", timerCountdownLbl: "مدة العد التنازلي اليدوي:",
    timerStateOff: "معطّل", timerStateWaiting: "بانتظار بدء النقل...", timerStateTransferring: "النقل نشط (المؤقت جاهز)",
    timerStateCountdown: "العد التنازلي للإيقاف نشط!", timerStateTriggered: "تم إرسال أمر الإيقاف (15 ثانية للإلغاء)",
    timerDescOff: "المؤقت متوقف. فعّل المفتاح أعلاه لتشغيله.",
    timerDescWaiting: "المؤقت جاهز؛ سيبدأ العد التنازلي تلقائياً بعد انتهاء نقل اللعبة.",
    timerDescTransferring: "جارٍ نقل البيانات — سيبقى الكمبيوتر يعمل حتى الانتهاء الكامل.",
    timerDescCountdown: (act) => `انتهى النقل! سيتم ${act} عند انتهاء العد التنازلي ما لم تصل طلبات جديدة.`,
    timerDescTriggered: "تم إرسال أمر إيقاف التشغيل إلى ويندوز. اضغط إلغاء فوراً لإيقافه.",
    timerWordShutdown: "إيقاف التشغيل", timerWordSleep: "الدخول في السكون",
    timerConsoleTip: "💡 ملاحظة حول جهاز PS5 / PS4: سوني لا تسمح بإيقاف الجهاز من الكمبيوتر عبر الشبكة. فعّل خيار Power Saving / Rest Mode في إعدادات الجهاز لإيقافه تلقائياً بعد التحميل.",
    toastTimerOn: "تم تفعيل مؤقت الإيقاف التلقائي", toastTimerOff: "تم إلغاء مؤقت الإيقاف"
  },
  tr: {
    navUpdates: "Güncelleme", navTimer: "Zamanlayıcı",
    updTitle: "Akıllı Güncelleme Yöneticisi (PS5 / PS4)",
    updSub: "Yeni taktığınız diski seçin; yeni PPSA ve CUSA güncellemelerini bulup onayınızla güvenle aktarsın",
    updScanBtn: "Tara ve Karşılaştır", updScanning: "Karşılaştırılıyor...",
    updSourceLbl: "Kaynak Disk / Klasör (Yeni Güncellemeler — Salt Okunur):",
    updSourcePh: "Veya özel yol örn. G:\\Updates",
    updTargetsLbl: "Hedef Arşiv Diskleri (PC):",
    updTargetHint: "PS5 dosyaları parça parça güvenle değiştirilir; PS4 ana oyun dosyaları tamamen korunur.",
    updEmpty: "Kaynak diski seçip «Tara ve Karşılaştır» düğmesine tıklayın.",
    updNoMatches: "Arşivdeki oyunlar için daha yeni güncelleme bulunamadı.",
    updCancelJob: "Aktarımı İptal Et",
    updSummaryPs5: (n) => `${n} PS5 Hazır`, updSummaryPs4: (n) => `${n} PS4 Hazır`,
    updSummaryUpToDate: (n) => `${n} Güncel`, updSummaryUnmatched: (n) => `${n} Arşivde Yok`,
    updDestFolder: "Hedef:", updFreeSpace: "Boş Alan:",
    updNewFiles: "Yeni Güncelleme Dosyaları:", updOldFiles: "Hedefteki Eski Dosyalar:",
    updBaseProtected: (n) => `🔒 ${n} Ana Oyun dosyası korunuyor`,
    updLowSpaceWarn: "⚠️ Hedef diskte alan az (onay penceresinde önce eskiyi sil seçeneği mevcut)",
    updBtnPs5Apply: "Onayla ve Güvenle Üzerine Yaz (PS5)",
    updBtnPs4Del: (n) => `Adım 1: Eski Güncellemeyi Sil (${n} dosya)`,
    updBtnPs4Copy: (n) => `Adım 2: Yeni Güncellemeyi Aktar (${n} dosya)`,
    updStep1Done: "Eski güncelleme silindi ✓ — Adım 2 hazır", updDoneBadge: "Başarıyla Güncellendi ✓",
    updPhaseCopy: "Güvenle kopyalanıyor...", updPhaseVerify: "Boyut doğrulanıyor...", updPhaseDel: "Eski sürüm siliniyor...",
    modalCancel: "İptal", modalConfirm: "Onayla", modalDeleteBtn: "Evet, Eskiyi Sil", modalCopyBtn: "Evet, Aktar",
    modalPs5Title: "Güvenli PS5 Güncelleme Onayı",
    modalPs5Desc: (it) => `${it.title_id} (${it.old_version} → ${it.new_version}) güvenli geçici kopyalama ve doğrulama ile eski sürümün yerine yazılacak.`,
    modalDeleteFirstLbl: "Alan az: önce bu oyunun eski dosyalarını sil, sonra yenilerini kopyala",
    modalPs4DelTitle: "Adım 1: Eski PS4 Güncellemesini Silme Onayı",
    modalPs4DelDesc: (it) => `${it.title_id} için yalnızca aşağıdaki eski güncelleme dosyaları silinecek (Ana oyun dosyalarına dokunulmaz). Onaylıyor musunuz?`,
    modalPs4CopyTitle: "Adım 2: Yeni PS4 Güncellemesini Aktarma Onayı",
    modalPs4CopyDesc: (it) => `${it.title_id} (${it.new_version}) güncellemesi oyun klasörüne güvenle aktarılacak. Devam edilsin mi?`,
    toastUpdScanDone: "Karşılaştırma tamamlandı", toastUpdPs5Started: "PS5 güvenli aktarımı başladı",
    toastUpdPs4Deleted: "Eski PS4 güncellemesi silindi — Adım 2'yi onaylayın", toastUpdPs4Started: "PS4 güncelleme aktarımı başladı",
    toastUpdCancelled: "İptal istendi",
    timerTitle: "Otomatik Kapatma Zamanlayıcısı",
    timerSub: "PS5 / PS4 veri aktarımı bitip bekleme süresi dolduğunda bilgisayarı otomatik kapatır veya uyutur",
    timerOn: "Aktif", timerOff: "Kapalı", timerCancelBtn: "Kapatmayı İptal Et",
    timerModeLbl: "Çalışma Modu:", timerModeAfter: "PS4 / PS5 Aktarımı Bittikten Sonra", timerModeCountdown: "Manuel Geri Sayım",
    timerActionLbl: "İşlem:", timerActionShutdown: "Bilgisayarı Kapat", timerActionSleep: "Uyku Modu (Sleep)",
    timerGraceLbl: "Son parçadan sonra güvenlik bekleme süresi (parçalar arası erken kapanmayı önler):", timerCountdownLbl: "Manuel Süre:",
    timerStateOff: "Kapalı", timerStateWaiting: "Aktarım bekleniyor...", timerStateTransferring: "Aktarım sürüyor (Hazır)",
    timerStateCountdown: "Kapatma geri sayımı aktif!", timerStateTriggered: "Kapatma komutu verildi (15 sn)",
    timerDescOff: "Zamanlayıcı kapalı. Başlatmak için yukarıdaki anahtarı açın.",
    timerDescWaiting: "Hazır — konsol aktarımı başlayıp bittiğinde geri sayım otomatik başlar.",
    timerDescTransferring: "Aktarım devam ediyor — bitene kadar PC açık kalır.",
    timerDescCountdown: (act) => `Aktarım bitti! Yeni istek gelmezse süre sonunda PC ${act}.`,
    timerDescTriggered: "Windows kapatma komutu gönderildi. İptal için hemen tıklayın.",
    timerWordShutdown: "kapanacak", timerWordSleep: "uykuya geçecek",
    timerConsoleTip: "💡 PS5 / PS4 konsolu hakkında: Sony, bilgisayar uygulamalarının konsolu ağdan kapatmasına izin vermez. Konsol ayarlarından Power Saving / Rest Mode süresini aktif edebilirsiniz.",
    toastTimerOn: "Otomatik kapatma etkinleştirildi", toastTimerOff: "Zamanlayıcı iptal edildi"
  },
  ru: {
    navUpdates: "Обновления", navTimer: "Таймер",
    updTitle: "Менеджер обновлений (PS5 / PS4)",
    updSub: "Выберите подключённый диск для поиска новых обновлений PPSA/CUSA и безопасного переноса с подтверждением",
    updScanBtn: "Сканировать и сравнить", updScanning: "Сравнение...",
    updSourceLbl: "Исходный диск / папка (Read-Only):", updSourcePh: "Или путь, напр. G:\\Updates",
    updTargetsLbl: "Целевые архивные диски (ПК):",
    updTargetHint: "Файлы PS5 заменяются безопасно по частям; базовая игра PS4 полностью защищена.",
    updEmpty: "Выберите исходный диск и нажмите «Сканировать и сравнить».",
    updNoMatches: "Новых обновлений для игр в архиве не найдено.",
    updCancelJob: "Отменить перенос",
    updSummaryPs5: (n) => `${n} PS5 готово`, updSummaryPs4: (n) => `${n} PS4 готово`,
    updSummaryUpToDate: (n) => `${n} актуально`, updSummaryUnmatched: (n) => `${n} нет в архиве`,
    updDestFolder: "Папка назначения:", updFreeSpace: "Свободно:",
    updNewFiles: "Новые файлы обновления:", updOldFiles: "Старые файлы в архиве:",
    updBaseProtected: (n) => `🔒 ${n} базовых файлов защищено`,
    updLowSpaceWarn: "⚠️ Мало свободного места (в окне подтверждения доступно удаление старых файлов сначала)",
    updBtnPs5Apply: "Подтвердить и заменить (PS5)",
    updBtnPs4Del: (n) => `Шаг 1: Удалить старое обновление (${n} ф.)`,
    updBtnPs4Copy: (n) => `Шаг 2: Перенести новое обновление (${n} ф.)`,
    updStep1Done: "Старое обновление удалено ✓ — готов Шаг 2", updDoneBadge: "Успешно обновлено ✓",
    updPhaseCopy: "Безопасное копирование...", updPhaseVerify: "Проверка размера...", updPhaseDel: "Удаление старой версии...",
    modalCancel: "Отмена", modalConfirm: "Подтвердить", modalDeleteBtn: "Да, удалить старое", modalCopyBtn: "Да, перенести",
    modalPs5Title: "Подтвердить замену обновления PS5",
    modalPs5Desc: (it) => `Новое обновление ${it.title_id} (${it.old_version} → ${it.new_version}) будет безопасно скопировано с проверкой размера и заменит старую версию.`,
    modalDeleteFirstLbl: "Мало места: сначала удалить старые файлы этой игры, затем скопировать новые",
    modalPs4DelTitle: "Шаг 1: Удаление старого обновления PS4",
    modalPs4DelDesc: (it) => `Будут удалены ТОЛЬКО старые файлы обновления ${it.title_id} (базовая игра не затрагивается). Подтвердить?`,
    modalPs4CopyTitle: "Шаг 2: Перенос нового обновления PS4",
    modalPs4CopyDesc: (it) => `Новое обновление ${it.title_id} (${it.new_version}) будет безопасно скопировано в папку игры. Продолжить?`,
    toastUpdScanDone: "Сравнение завершено", toastUpdPs5Started: "Начат безопасный перенос PS5",
    toastUpdPs4Deleted: "Старое обновление PS4 удалено — подтвердите Шаг 2", toastUpdPs4Started: "Начат перенос обновления PS4",
    toastUpdCancelled: "Запрошена отмена",
    timerTitle: "Таймер автовыключения ПК",
    timerSub: "Автоматически выключает или переводит ПК в сон после завершения передачи данных PS5 / PS4",
    timerOn: "Включён", timerOff: "Выключен", timerCancelBtn: "Отменить выключение",
    timerModeLbl: "Режим:", timerModeAfter: "После окончания передачи PS4 / PS5", timerModeCountdown: "Ручной таймер",
    timerActionLbl: "Действие:", timerActionShutdown: "Выключить ПК", timerActionSleep: "Спящий режим",
    timerGraceLbl: "Задержка после последнего файла (защита между частями .pkg):", timerCountdownLbl: "Длительность таймера:",
    timerStateOff: "Выключен", timerStateWaiting: "Ожидание передачи...", timerStateTransferring: "Идёт передача (готов)",
    timerStateCountdown: "Обратный отсчёт выключения!", timerStateTriggered: "Команда выключения отправлена (15 сек)",
    timerDescOff: "Таймер выключен. Включите переключатель выше.",
    timerDescWaiting: "Готов — отсчёт начнётся автоматически после завершения передачи.",
    timerDescTransferring: "Идёт передача данных — ПК останется включён до полного завершения.",
    timerDescCountdown: (act) => `Передача завершена! ПК выполнит «${act}» по окончании отсчёта.`,
    timerDescTriggered: "Команда отправлена Windows. Нажмите Отмена, чтобы остановить.",
    timerWordShutdown: "выключение", timerWordSleep: "сон",
    timerConsoleTip: "💡 О консоли PS5 / PS4: Sony не позволяет ПК выключать консоль по сети. Настройте автопереход в режим покоя (Power Saving) в настройках самой консоли.",
    toastTimerOn: "Таймер автовыключения включён", toastTimerOff: "Таймер отменён"
  },
  zh: {
    navUpdates: "更新管理", navTimer: "定时关机",
    updTitle: "智能更新管理 (PS5 / PS4)",
    updSub: "选择新接入的硬盘，自动识别更新版本的 PPSA / CUSA 并经您确认后安全校验传输",
    updScanBtn: "扫描并对比更新", updScanning: "对比中...",
    updSourceLbl: "来源硬盘 / 目录（新更新 — 只读）：", updSourcePh: "或自定义路径如 G:\\Updates",
    updTargetsLbl: "目标存档硬盘（本机）：",
    updTargetHint: "PS5 分段安全校验替换；PS4 本体游戏文件严格受保护。",
    updEmpty: "请选择来源硬盘并点击「扫描并对比更新」。",
    updNoMatches: "未发现比本地存档更新的版本。",
    updCancelJob: "取消传输",
    updSummaryPs5: (n) => `${n} 个 PS5 待更新`, updSummaryPs4: (n) => `${n} 个 PS4 待更新`,
    updSummaryUpToDate: (n) => `${n} 个已是最新`, updSummaryUnmatched: (n) => `${n} 个不在存档中`,
    updDestFolder: "目标文件夹：", updFreeSpace: "可用空间：",
    updNewFiles: "新更新文件（来源）：", updOldFiles: "目标旧文件：",
    updBaseProtected: (n) => `🔒 ${n} 个本体文件受保护`,
    updLowSpaceWarn: "⚠️ 目标空间不足（可在确认窗口勾选先删旧文件）",
    updBtnPs5Apply: "确认并安全覆盖 PS5",
    updBtnPs4Del: (n) => `第 1 步：确认删除旧更新 (${n} 文件)`,
    updBtnPs4Copy: (n) => `第 2 步：确认传输新更新 (${n} 文件)`,
    updStep1Done: "旧更新已删除 ✓ — 请确认第 2 步", updDoneBadge: "传输并更新成功 ✓",
    updPhaseCopy: "安全复制中...", updPhaseVerify: "校验完整性...", updPhaseDel: "清理旧版本...",
    modalCancel: "取消", modalConfirm: "确认", modalDeleteBtn: "确认删除旧版", modalCopyBtn: "确认传输新版",
    modalPs5Title: "确认安全覆盖 PS5 更新",
    modalPs5Desc: (it) => `将把 ${it.title_id} (${it.old_version} → ${it.new_version}) 分段安全复制并校验后替换旧版，来源硬盘只读不改。`,
    modalDeleteFirstLbl: "空间不足：先删除该游戏旧文件，再复制新文件",
    modalPs4DelTitle: "第 1 步：确认删除 PS4 旧更新",
    modalPs4DelDesc: (it) => `仅删除以下 ${it.title_id} 的旧更新文件，绝不触碰游戏本体。确认删除？`,
    modalPs4CopyTitle: "第 2 步：确认传输 PS4 新更新",
    modalPs4CopyDesc: (it) => `将 ${it.title_id} (${it.new_version}) 安全复制校验至游戏目录。是否继续？`,
    toastUpdScanDone: "更新对比完成", toastUpdPs5Started: "已开始 PS5 安全传输",
    toastUpdPs4Deleted: "已删除 PS4 旧更新 — 请确认第 2 步传输", toastUpdPs4Started: "已开始 PS4 安全传输",
    toastUpdCancelled: "已请求取消",
    timerTitle: "传输完成自动关机定时器",
    timerSub: "PS5 / PS4 数据传输完成并经过安全等待时间后，自动关闭电脑或进入睡眠",
    timerOn: "已开启", timerOff: "已关闭", timerCancelBtn: "立即取消关机",
    timerModeLbl: "触发模式：", timerModeAfter: "PS4 / PS5 传输完成后", timerModeCountdown: "手动倒计时",
    timerActionLbl: "电源操作：", timerActionShutdown: "关闭电脑", timerActionSleep: "睡眠模式",
    timerGraceLbl: "最后分包完成后的安全等待时间（防止分包切换误关机）：", timerCountdownLbl: "手动倒计时时长：",
    timerStateOff: "已关闭", timerStateWaiting: "等待主机传输...", timerStateTransferring: "传输进行中（已就绪）",
    timerStateCountdown: "关机倒计时中！", timerStateTriggered: "已发送关机命令（15秒可取消）",
    timerDescOff: "定时器未开启，打开上方开关即可启用。",
    timerDescWaiting: "已就绪 — 主机传输开始并完成后将自动启动倒计时。",
    timerDescTransferring: "正在传输数据 — 传输全部完成前电脑不会关机。",
    timerDescCountdown: (act) => `传输已完成！若无新请求，倒计时结束后电脑将${act}。`,
    timerDescTriggered: "已向 Windows 发送关机指令，点击取消可立即中止。",
    timerWordShutdown: "关机", timerWordSleep: "睡眠",
    timerConsoleTip: "💡 关于 PS5 / PS4 主机：索尼不允许电脑通过局域网关闭未破解主机，请在主机「省电设定 / 待机模式」中设置空闲自动休眠。",
    toastTimerOn: "自动关机定时已开启", toastTimerOff: "定时关机已取消"
  },
  es: {
    navUpdates: "Actualiz.", navTimer: "Temporiz.",
    updTitle: "Gestor Inteligente de Actualizaciones (PS5 / PS4)",
    updSub: "Elige el disco nuevo conectado para detectar actualizaciones PPSA/CUSA y transferirlas con seguridad y tu permiso",
    updScanBtn: "Escanear y comparar", updScanning: "Comparando...",
    updSourceLbl: "Disco / carpeta origen (Solo lectura):", updSourcePh: "O ruta ej. G:\\Updates",
    updTargetsLbl: "Discos de archivo destino (PC):",
    updTargetHint: "PS5 se reemplaza de forma segura parte por parte; el juego base de PS4 está protegido.",
    updEmpty: "Selecciona un disco origen y pulsa «Escanear y comparar».",
    updNoMatches: "No se encontraron actualizaciones más recientes para tus juegos.",
    updCancelJob: "Cancelar",
    updSummaryPs5: (n) => `${n} PS5 listas`, updSummaryPs4: (n) => `${n} PS4 listas`,
    updSummaryUpToDate: (n) => `${n} al día`, updSummaryUnmatched: (n) => `${n} fuera del archivo`,
    updDestFolder: "Destino:", updFreeSpace: "Espacio libre:",
    updNewFiles: "Archivos nuevos:", updOldFiles: "Archivos antiguos en destino:",
    updBaseProtected: (n) => `🔒 ${n} archivo(s) base protegidos`,
    updLowSpaceWarn: "⚠️ Poco espacio libre (opción de borrar antiguos primero disponible al confirmar)",
    updBtnPs5Apply: "Aprobar y sobrescribir PS5",
    updBtnPs4Del: (n) => `Paso 1: Borrar actualización antigua (${n} arch.)`,
    updBtnPs4Copy: (n) => `Paso 2: Transferir nueva actualización (${n} arch.)`,
    updStep1Done: "Antigua borrada ✓ — Listo para Paso 2", updDoneBadge: "Actualizado correctamente ✓",
    updPhaseCopy: "Copiando con seguridad...", updPhaseVerify: "Verificando integridad...", updPhaseDel: "Eliminando versión anterior...",
    modalCancel: "Cancelar", modalConfirm: "Confirmar", modalDeleteBtn: "Sí, borrar antigua", modalCopyBtn: "Sí, transferir",
    modalPs5Title: "Confirmar sobrescritura segura PS5",
    modalPs5Desc: (it) => `Se copiará ${it.title_id} (${it.old_version} → ${it.new_version}) con verificación de tamaño antes de reemplazar la versión anterior.`,
    modalDeleteFirstLbl: "Poco espacio: borrar primero los archivos antiguos de este juego",
    modalPs4DelTitle: "Paso 1: Confirmar borrado de actualización PS4",
    modalPs4DelDesc: (it) => `Solo se borrarán los archivos de actualización antiguos de ${it.title_id} (nunca el juego base). ¿Confirmas?`,
    modalPs4CopyTitle: "Paso 2: Confirmar transferencia PS4",
    modalPs4CopyDesc: (it) => `Se transferirá la nueva actualización ${it.title_id} (${it.new_version}) con verificación. ¿Continuar?`,
    toastUpdScanDone: "Comparación completada", toastUpdPs5Started: "Transferencia segura PS5 iniciada",
    toastUpdPs4Deleted: "Actualización antigua borrada — confirma Paso 2", toastUpdPs4Started: "Transferencia PS4 iniciada",
    toastUpdCancelled: "Cancelación solicitada",
    timerTitle: "Temporizador de apagado automático",
    timerSub: "Apaga o suspende el PC automáticamente al terminar la transferencia PS5 / PS4",
    timerOn: "Activo", timerOff: "Desactivado", timerCancelBtn: "Cancelar apagado",
    timerModeLbl: "Modo:", timerModeAfter: "Al terminar transferencia PS4 / PS5", timerModeCountdown: "Cuenta atrás manual",
    timerActionLbl: "Acción:", timerActionShutdown: "Apagar PC", timerActionSleep: "Suspender (Sleep)",
    timerGraceLbl: "Espera de seguridad tras el último archivo (evita apagar entre partes .pkg):", timerCountdownLbl: "Duración manual:",
    timerStateOff: "Desactivado", timerStateWaiting: "Esperando transferencia...", timerStateTransferring: "Transferencia activa (Armado)",
    timerStateCountdown: "¡Cuenta atrás de apagado activa!", timerStateTriggered: "Apagado enviado (15s para cancelar)",
    timerDescOff: "Temporizador apagado. Activa el interruptor superior.",
    timerDescWaiting: "Armado — la cuenta atrás empezará cuando termine la transferencia.",
    timerDescTransferring: "Transferencia en curso — el PC seguirá encendido hasta terminar.",
    timerDescCountdown: (act) => `¡Transferencia terminada! El PC pasará a ${act} al llegar a cero.`,
    timerDescTriggered: "Comando enviado a Windows. Pulsa Cancelar para detenerlo.",
    timerWordShutdown: "apagado", timerWordSleep: "suspensión",
    timerConsoleTip: "💡 Sobre PS5 / PS4: Sony no permite apagar la consola desde el PC por red. Activa el modo de reposo automático en los ajustes de energía de tu consola.",
    toastTimerOn: "Temporizador activado", toastTimerOff: "Temporizador cancelado"
  },
  fr: {
    navUpdates: "Mises à jour", navTimer: "Minuteur",
    updTitle: "Gestionnaire intelligent de mises à jour (PS5 / PS4)",
    updSub: "Sélectionnez le nouveau disque pour détecter les mises à jour PPSA/CUSA et les transférer en sécurité avec votre accord",
    updScanBtn: "Scanner et comparer", updScanning: "Comparaison...",
    updSourceLbl: "Disque / dossier source (Lecture seule) :", updSourcePh: "Ou chemin ex. G:\\Updates",
    updTargetsLbl: "Disques d'archive cibles (PC) :",
    updTargetHint: "PS5 remplacé en sécurité partie par partie ; le jeu de base PS4 est protégé.",
    updEmpty: "Sélectionnez un disque source puis cliquez sur « Scanner et comparer ».",
    updNoMatches: "Aucune mise à jour plus récente trouvée pour votre archive.",
    updCancelJob: "Annuler",
    updSummaryPs5: (n) => `${n} PS5 prêtes`, updSummaryPs4: (n) => `${n} PS4 prêtes`,
    updSummaryUpToDate: (n) => `${n} à jour`, updSummaryUnmatched: (n) => `${n} hors archive`,
    updDestFolder: "Destination :", updFreeSpace: "Espace libre :",
    updNewFiles: "Nouveaux fichiers :", updOldFiles: "Anciens fichiers cible :",
    updBaseProtected: (n) => `🔒 ${n} fichier(s) de base protégés`,
    updLowSpaceWarn: "⚠️ Espace libre faible (option de suppression préalable disponible à la confirmation)",
    updBtnPs5Apply: "Approuver et remplacer PS5",
    updBtnPs4Del: (n) => `Étape 1 : Supprimer l'ancienne MÀJ (${n} fich.)`,
    updBtnPs4Copy: (n) => `Étape 2 : Transférer la nouvelle MÀJ (${n} fich.)`,
    updStep1Done: "Ancienne MÀJ supprimée ✓ — Prêt pour l'étape 2", updDoneBadge: "Mis à jour avec succès ✓",
    updPhaseCopy: "Copie sécurisée...", updPhaseVerify: "Vérification taille...", updPhaseDel: "Suppression ancienne version...",
    modalCancel: "Annuler", modalConfirm: "Confirmer", modalDeleteBtn: "Oui, supprimer", modalCopyBtn: "Oui, transférer",
    modalPs5Title: "Confirmer le remplacement sécurisé PS5",
    modalPs5Desc: (it) => `${it.title_id} (${it.old_version} → ${it.new_version}) sera copié avec vérification avant de remplacer l'ancienne version.`,
    modalDeleteFirstLbl: "Espace faible : supprimer d'abord les anciens fichiers de ce jeu",
    modalPs4DelTitle: "Étape 1 : Confirmer la suppression (PS4)",
    modalPs4DelDesc: (it) => `Seuls les anciens fichiers de mise à jour de ${it.title_id} seront supprimés (jeu de base intact). Confirmer ?`,
    modalPs4CopyTitle: "Étape 2 : Confirmer le transfert (PS4)",
    modalPs4CopyDesc: (it) => `La nouvelle mise à jour ${it.title_id} (${it.new_version}) sera copiée avec vérification. Continuer ?`,
    toastUpdScanDone: "Comparaison terminée", toastUpdPs5Started: "Transfert sécurisé PS5 démarré",
    toastUpdPs4Deleted: "Ancienne MÀJ PS4 supprimée — confirmez l'étape 2", toastUpdPs4Started: "Transfert PS4 démarré",
    toastUpdCancelled: "Annulation demandée",
    timerTitle: "Minuteur d'arrêt automatique du PC",
    timerSub: "Éteint ou met en veille le PC automatiquement après la fin du transfert PS5 / PS4",
    timerOn: "Activé", timerOff: "Désactivé", timerCancelBtn: "Annuler l'arrêt",
    timerModeLbl: "Mode :", timerModeAfter: "Après la fin du transfert PS4 / PS5", timerModeCountdown: "Compte à rebours manuel",
    timerActionLbl: "Action :", timerActionShutdown: "Éteindre le PC", timerActionSleep: "Mettre en veille",
    timerGraceLbl: "Délai de sécurité après le dernier fichier (évite l'arrêt entre parties .pkg) :", timerCountdownLbl: "Durée manuelle :",
    timerStateOff: "Désactivé", timerStateWaiting: "En attente du transfert...", timerStateTransferring: "Transfert actif (Armé)",
    timerStateCountdown: "Compte à rebours actif !", timerStateTriggered: "Arrêt lancé (15s pour annuler)",
    timerDescOff: "Minuteur désactivé. Activez l'interrupteur ci-dessus.",
    timerDescWaiting: "Armé — le décompte démarrera dès la fin du transfert console.",
    timerDescTransferring: "Transfert en cours — le PC reste allumé jusqu'à la fin.",
    timerDescCountdown: (act) => `Transfert terminé ! Le PC passera en ${act} à zéro.`,
    timerDescTriggered: "Commande envoyée à Windows. Cliquez sur Annuler pour stopper.",
    timerWordShutdown: "arrêt", timerWordSleep: "veille",
    timerConsoleTip: "💡 Note PS5 / PS4 : Sony n'autorise pas l'extinction de la console depuis le PC. Activez le mode repos automatique dans les paramètres d'alimentation de la console.",
    toastTimerOn: "Minuteur d'arrêt activé", toastTimerOff: "Minuteur annulé"
  }
};
Object.keys(I18N_EXTRA).forEach(code => {
  if (I18N[code]) Object.assign(I18N[code], I18N_EXTRA[code]);
});

let currentLang = "fa";
let langInitialized = false;
let lastStatusData = null;

function T(key) {
  const pack = I18N[currentLang] || I18N.fa;
  return pack[key] !== undefined ? pack[key] : I18N.en[key];
}

function buildLangMenu() {
  const menu = document.getElementById('langMenu');
  menu.innerHTML = Object.entries(I18N).map(([code, pack]) => `
    <button type="button" class="lang-opt ${code === currentLang ? 'active' : ''}" onclick="selectLanguage('${code}')">
      <span>${pack.name}</span>
      <span class="lang-code">${code}</span>
    </button>
  `).join('');
  document.getElementById('currentLangLabel').textContent = (I18N[currentLang] || I18N.fa).name;
}

function toggleLangMenu(ev) {
  if (ev) ev.stopPropagation();
  const menu = document.getElementById('langMenu');
  menu.classList.toggle('open');
}

document.addEventListener('click', (e) => {
  const wrap = document.getElementById('langWrap');
  if (wrap && !wrap.contains(e.target)) {
    document.getElementById('langMenu').classList.remove('open');
  }
});

async function selectLanguage(code) {
  if (!I18N[code]) return;
  currentLang = code;
  langInitialized = true;
  document.getElementById('langMenu').classList.remove('open');
  applyStaticTranslations();
  if (lastStatusData) renderStatus(lastStatusData);
  showToast(T('toastLang'));
  try {
    await fetch('/api/mode', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ language: code })
    });
  } catch (e) {}
}

function applyStaticTranslations() {
  const dir = T('dir');
  document.documentElement.lang = currentLang;
  buildLangMenu();

  document.getElementById('lblNavTransfer').textContent = T('navTransfer');
  document.getElementById('lblNavAlerts').textContent = T('navAlerts');
  document.getElementById('lblNavLog').textContent = T('navLog');
  document.getElementById('lblNavDrives').textContent = T('navDrives');
  document.getElementById('lblNavUpdates').textContent = T('navUpdates');
  document.getElementById('lblNavTimer').textContent = T('navTimer');

  const scanBtn = document.getElementById('scanBtn');
  if (!scanBtn.disabled) scanBtn.textContent = T('rescan');
  document.getElementById('modeSwitchWrap').title = T('modeTip');
  document.getElementById('bypassBanner').textContent = T('bypassBanner');
  document.getElementById('bypassBanner').style.direction = dir;

  document.getElementById('lblAlertsTitle').textContent = T('alertsTitle');
  document.getElementById('btnCopyAllAlerts').textContent = T('copyAllIdm');
  document.getElementById('btnClearAlerts').textContent = T('clear');

  document.getElementById('lblLogTitle').textContent = T('logTitle');
  document.getElementById('lblOnlyData').textContent = T('onlyData');
  document.getElementById('pauseLogBtn').textContent = logPaused ? T('resumeLog') : T('pauseLog');
  document.getElementById('btnCopyLogLinks').textContent = T('copyLogLinks');
  document.getElementById('btnClearLogs').textContent = T('clear');

  document.getElementById('lblPcDrivesTitle').textContent = T('pcDrivesTitle');
  const hBtn = document.getElementById('btnRefreshHealth');
  if (hBtn && !hBtn.disabled) hBtn.textContent = T('refreshHealth');
  document.getElementById('lblDrivesTitle').textContent = T('drivesTitle');
  document.getElementById('newPathInput').placeholder = T('addPathPlaceholder');
  document.getElementById('btnAddPath').textContent = T('addPathBtn');
  document.getElementById('lblOfflineTitle').textContent = T('offlineTitle');
  document.getElementById('lblOfflineDesc').textContent = T('offlineDesc');

  // Updates Tab static translations
  document.getElementById('lblUpdTitle').textContent = T('updTitle');
  document.getElementById('lblUpdSub').textContent = T('updSub');
  const uScanBtn = document.getElementById('btnUpdScan');
  if (uScanBtn && !uScanBtn.disabled) uScanBtn.textContent = T('updScanBtn');
  document.getElementById('lblUpdSource').textContent = T('updSourceLbl');
  document.getElementById('updSourceCustom').placeholder = T('updSourcePh');
  document.getElementById('lblUpdTargets').textContent = T('updTargetsLbl');
  document.getElementById('lblUpdTargetHint').textContent = T('updTargetHint');
  document.getElementById('btnUpdCancelJob').textContent = T('updCancelJob');
  document.getElementById('btnModalCancel').textContent = T('modalCancel');

  // Timer Tab static translations
  document.getElementById('lblTimerTitle').textContent = T('timerTitle');
  document.getElementById('lblTimerSub').textContent = T('timerSub');
  document.getElementById('btnTimerCancel').textContent = T('timerCancelBtn');
  document.getElementById('lblTimerMode').textContent = T('timerModeLbl');
  document.getElementById('btnModeAfterTransfer').textContent = T('timerModeAfter');
  document.getElementById('btnModeCountdown').textContent = T('timerModeCountdown');
  document.getElementById('lblTimerAction').textContent = T('timerActionLbl');
  document.getElementById('btnActionShutdown').textContent = T('timerActionShutdown');
  document.getElementById('btnActionSleep').textContent = T('timerActionSleep');
  document.getElementById('lblTimerGrace').textContent = T('timerGraceLbl');
  document.getElementById('lblTimerCountdown').textContent = T('timerCountdownLbl');
  document.getElementById('lblTimerConsoleTip').textContent = T('timerConsoleTip');

  // Apply directional alignment on localized panels
  const dirTargets = ['panelAlerts', 'panelLog', 'panelDrives', 'panelUpdates', 'panelTimer', 'confirmModalBox', 'pcDrivesList', 'alertsList', 'logsList', 'drivesList', 'updItemsList', 'addForm', 'settingsStrip', 'toast'];
  dirTargets.forEach(id => {
    const el = document.getElementById(id);
    if (el) el.style.direction = dir;
  });
  document.querySelectorAll('.panel-head').forEach(el => el.style.direction = dir);
  document.getElementById('modeLabel').style.direction = dir;
  const sub = document.getElementById('sumAlertSub');
  sub.style.direction = dir;
  sub.style.textAlign = dir === 'rtl' ? 'right' : 'left';
}

/* ================= DASHBOARD STATE & API ================= */
let lastAlerts = [];
let lastLogs = [];
let logPaused = false;
let bypassLocal = false;
let offlineMode = false;

function switchTab(name) {
  document.querySelectorAll('.nav-btn').forEach(b => b.classList.remove('active'));
  document.querySelectorAll('.tab-view').forEach(v => v.classList.remove('active'));
  document.getElementById('nav-' + name).classList.add('active');
  document.getElementById('view-' + name).classList.add('active');
  if (name === 'drives') {
    fetch('/api/disks/refresh', { method: 'POST' }).then(() => refresh()).catch(() => {});
  }
}

async function refreshDiskHealth() {
  const btn = document.getElementById('btnRefreshHealth');
  btn.textContent = T('refreshingHealth');
  btn.disabled = true;
  try {
    await fetch('/api/disks/refresh', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ sync: true }) });
    showToast(T('toastHealthRefreshed'));
  } catch (e) {}
  btn.textContent = T('refreshHealth');
  btn.disabled = false;
  refresh();
}

function fmtCap(bytes) {
  if (!bytes) return '0 GB';
  if (bytes >= 1024 ** 4) return (bytes / (1024 ** 4)).toFixed(2) + ' TB';
  if (bytes >= 1024 ** 3) return (bytes / (1024 ** 3)).toFixed(1) + ' GB';
  return (bytes / (1024 ** 2)).toFixed(0) + ' MB';
}

function showToast(msg) {
  const el = document.getElementById('toast');
  el.textContent = msg;
  el.style.display = 'block';
  clearTimeout(window._toastTimer);
  window._toastTimer = setTimeout(() => el.style.display = 'none', 2100);
}

function copyText(text) {
  if (navigator.clipboard && navigator.clipboard.writeText) {
    navigator.clipboard.writeText(text).then(() => showToast(T('toastCopied')));
  } else {
    const ta = document.createElement('textarea');
    ta.value = text;
    document.body.appendChild(ta);
    ta.select();
    document.execCommand('copy');
    ta.remove();
    showToast(T('toastCopied'));
  }
}

function copyAllAlerts() {
  if (!lastAlerts.length) return showToast(T('toastNoLinks'));
  copyText(lastAlerts.map(a => a.url).join('\n'));
}

function copyLogDataLinks() {
  const dataLogs = lastLogs.filter(l => l.is_data);
  if (!dataLogs.length) return showToast(T('toastNoLinks'));
  copyText(dataLogs.map(l => l.url).join('\n'));
}

function togglePauseLog() {
  logPaused = !logPaused;
  const btn = document.getElementById('pauseLogBtn');
  btn.textContent = logPaused ? T('resumeLog') : T('pauseLog');
  btn.style.borderColor = logPaused ? 'var(--amber)' : '';
  btn.style.color = logPaused ? 'var(--amber)' : '';
}

async function toggleBypass() {
  const next = !bypassLocal;
  await fetch('/api/mode', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ bypass_local: next })
  });
  showToast(next ? T('toastBypassOn') : T('toastBypassOff'));
  refresh();
}

async function toggleOffline() {
  const next = !offlineMode;
  await fetch('/api/mode', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ offline_mode: next })
  });
  showToast(next ? T('toastOfflineOn') : T('toastOfflineOff'));
  refresh();
}

async function triggerScan() {
  const btn = document.getElementById('scanBtn');
  btn.textContent = T('scanning');
  btn.disabled = true;
  await fetch('/api/scan', { method: 'POST' });
  btn.textContent = T('rescan');
  btn.disabled = false;
  showToast(T('toastScanned'));
  refresh();
}

async function addPath() {
  const input = document.getElementById('newPathInput');
  const p = input.value.trim();
  if (!p) return;
  await fetch('/api/paths/add', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ path: p })
  });
  input.value = '';
  showToast(T('toastPathAdded'));
  refresh();
}

async function removePath(p) {
  await fetch('/api/paths/remove', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ path: p })
  });
  refresh();
}

async function clearAlerts() {
  await fetch('/api/alerts/clear', { method: 'POST' });
  refresh();
}

async function clearLogs() {
  await fetch('/api/logs/clear', { method: 'POST' });
  lastLogs = [];
  renderLogs();
}

function escHtml(val) {
  return String(val == null ? '' : val)
    .replace(/&/g, '&amp;')
    .replace(/</g, '&lt;')
    .replace(/>/g, '&gt;')
    .replace(/"/g, '&quot;')
    .replace(/'/g, '&#39;');
}

function fmtSize(bytes) {
  if (!bytes) return '0.0 MB';
  if (bytes >= 1024 ** 3) return (bytes / (1024 ** 3)).toFixed(2) + ' GB';
  return (bytes / (1024 ** 2)).toFixed(1) + ' MB';
}

function driveLetter(path) {
  const m = String(path || '').match(/^([A-Za-z]):/);
  return m ? m[1].toUpperCase() : 'DIR';
}

function formatAlertMessage(a) {
  const m = a.meta || {};
  if (a.kind === 'update_needed' && m.title_id) return T('fmtUpdateMsg')(m);
  if (a.kind === 'incomplete_file' && m.local_size !== undefined && m.remote_size !== undefined) return T('fmtIncompleteMsg')(m);
  if (a.kind === 'missing_file') return T('fmtMissingMsg')(m);
  return a.message;
}

function renderLogs() {
  const onlyData = document.getElementById('onlyDataChk').checked;
  const items = onlyData ? lastLogs.filter(l => l.is_data) : lastLogs;
  const el = document.getElementById('logsList');
  if (!items.length) {
    el.innerHTML = `<div class="muted">${T('noLogs')}</div>`;
    return;
  }
  el.innerHTML = items.map(l => {
    const badge = l.status === 'local'
      ? `<span class="pill-tag t-ok">${T('tagLocal')}</span>`
      : (l.status === 'bypass'
        ? `<span class="pill-tag t-warn">${T('tagBypass')}</span>`
        : (l.status === 'update_needed'
          ? `<span class="pill-tag t-warn">${T('tagUpdate')}</span>`
          : (l.status === 'incomplete'
            ? `<span class="pill-tag t-err">${T('tagIncomplete')}</span>`
            : `<span class="pill-tag t-info">${T('tagOnline')}</span>`)));
    const plat = l.platform ? `<span class="pill-tag t-info">${escHtml(l.platform)}${l.region ? ' • ' + escHtml(l.region) : ''}</span>` : '';
    return `
      <div class="row-item">
        <div style="min-width:0;flex:1;">
          <div style="display:flex;gap:6px;align-items:center;flex-wrap:wrap;">
            ${badge} ${plat}
            <span class="mono" style="font-weight:600;color:#fff;">${escHtml(l.filename)}</span>
            <span class="pill-tag t-cnt">×${Number(l.hits) || 1}</span>
            <span class="muted">${escHtml(l.last_time)}</span>
          </div>
          <div class="mono muted" style="margin-top:4px;overflow:hidden;text-overflow:ellipsis;white-space:nowrap;" title="${escHtml(l.url)}">${escHtml(l.url)}</div>
        </div>
        <button class="btn-outline" style="padding:5px 11px;font-size:12px;" onclick='copyText(${JSON.stringify(l.url)})'>${escHtml(T('copy'))}</button>
      </div>
    `;
  }).join('');
}

function renderStatus(data) {
  if (!langInitialized && data.config && data.config.language && I18N[data.config.language]) {
    currentLang = data.config.language;
    langInitialized = true;
    applyStaticTranslations();
  }

  const ip = (data.ips && data.ips.length) ? data.ips[0] : data.config.preferred_ip;
  document.getElementById('proxyAddr').textContent = `${ip} : ${data.config.proxy_port}`;
  document.getElementById('dnsInfo').textContent = `${T('dnsPrefix')} ${data.config.dns_hint}`;

  // Mode sync
  bypassLocal = !!data.tracker.bypass_local;
  offlineMode = !!data.tracker.offline_mode;
  const sw = document.getElementById('modeSwitch');
  const lbl = document.getElementById('modeLabel');
  const dot = document.getElementById('liveDot');
  const banner = document.getElementById('bypassBanner');
  if (bypassLocal) {
    sw.classList.remove('on');
    lbl.textContent = T('freeMode');
    lbl.style.color = 'var(--amber)';
    dot.classList.add('bypass');
    banner.style.display = 'block';
  } else {
    sw.classList.add('on');
    lbl.textContent = T('hardMode');
    lbl.style.color = 'var(--muted)';
    dot.classList.remove('bypass');
    banner.style.display = 'none';
  }
  const offSw = document.getElementById('offlineSwitch');
  offSw.classList.toggle('on', offlineMode);

  // Hero Transfer Card
  const active = data.tracker.active_transfers || [];
  const recent = data.tracker.recent_transfers || [];
  const totalSpeed = data.tracker.total_speed_mbps || 0;
  liveSpeedFactor = totalSpeed > 1 ? Math.min(2.6, 1.15 + totalSpeed / 70) : 1.0;

  if (active.length) {
    const t = active[0];
    document.getElementById('heroPlatform').textContent = t.platform !== 'Unknown' ? `${t.platform}${t.region && t.region !== 'Unknown' ? ' • ' + t.region : ''}` : 'PSX';
    document.getElementById('heroFile').textContent = t.filename;
    document.getElementById('heroSpeed').textContent = totalSpeed.toFixed(1);
    document.getElementById('heroPct').textContent = `${t.percent}%`;
    document.getElementById('heroBar').style.width = `${t.percent}%`;
    document.getElementById('heroMetaLeft').textContent = `${fmtSize(t.sent_bytes)} / ${fmtSize(t.total_bytes)} • ${T('activeStream')}`;
    document.getElementById('heroPath').textContent = t.path;
  } else if (recent.length) {
    const r = recent[0];
    document.getElementById('heroPlatform').textContent = r.platform !== 'Unknown' ? r.platform : 'READY';
    document.getElementById('heroFile').textContent = r.filename;
    document.getElementById('heroSpeed').textContent = '0';
    document.getElementById('heroPct').textContent = '100%';
    document.getElementById('heroBar').style.width = '100%';
    document.getElementById('heroMetaLeft').textContent = `${fmtSize(r.total_bytes)} • ${T('completed')} • ${data.scanner.total_files.toLocaleString()} ${T('filesIndexed')}`;
    document.getElementById('heroPath').textContent = r.path;
  } else {
    document.getElementById('heroPlatform').textContent = 'PS5 / PS4';
    document.getElementById('heroFile').textContent = T('heroReady');
    document.getElementById('heroSpeed').textContent = '0';
    document.getElementById('heroPct').textContent = '0%';
    document.getElementById('heroBar').style.width = '0%';
    document.getElementById('heroMetaLeft').textContent = `${data.scanner.total_files.toLocaleString()} ${T('filesIndexed')} • ${T('readOnlyPlug')}`;
    document.getElementById('heroPath').textContent = `DNS: ${data.config.dns_hint}`;
  }

  // Bottom Summary Cards
  const drives = data.scanner.drives || [];
  const onlineCount = drives.filter(d => d.online).length;
  document.getElementById('sumDrivesTitle').textContent = T('activeDrives')(onlineCount);
  document.getElementById('sumDriveTiles').innerHTML = drives.length
    ? drives.map(d => `<span class="drive-tile ${d.online ? '' : 'offline'}" title="${escHtml(d.path)} (${Number(d.count) || 0} ${escHtml(T('filesWord'))})">${escHtml(driveLetter(d.path))}</span>`).join('')
    : `<span class="muted">${escHtml(T('noDrives'))}</span>`;

  lastAlerts = data.tracker.alerts || [];
  const alertCount = lastAlerts.length;
  document.getElementById('sumAlertsTitle').textContent = T('updateAlerts')(alertCount);
  document.getElementById('sumAlertOrb').className = 'alert-orb' + (alertCount ? ' warn' : '');
  document.getElementById('alertDot').style.display = alertCount ? 'block' : 'none';
  document.getElementById('sumAlertSub').textContent = T('alertsReadySub')(alertCount);

  // Alerts Tab
  const aList = document.getElementById('alertsList');
  if (lastAlerts.length) {
    aList.innerHTML = lastAlerts.map(a => {
      const cls = a.kind === 'update_needed' ? 'warn' : (a.kind === 'incomplete_file' ? 'err' : '');
      const tag = a.kind === 'update_needed'
        ? `<span class="pill-tag t-warn">${T('tagUpdate')}</span>`
        : (a.kind === 'incomplete_file'
          ? `<span class="pill-tag t-err">${T('tagIncomplete')}</span>`
          : `<span class="pill-tag t-info">${T('tagMissing')}</span>`);
      return `
        <div class="row-item ${cls}">
          <div style="min-width:0;flex:1;">
            <div style="display:flex;gap:6px;align-items:center;flex-wrap:wrap;">
              ${tag}
              <span class="mono" style="font-weight:600;color:#fff;">${escHtml(a.filename)}</span>
              <span class="muted">${escHtml(a.time)}</span>
            </div>
            <div class="muted" style="margin-top:4px;">${escHtml(formatAlertMessage(a))}</div>
          </div>
          <button class="btn-outline" style="padding:5px 11px;font-size:12px;" onclick='copyText(${JSON.stringify(a.url)})'>${escHtml(T('copyIdm'))}</button>
        </div>
      `;
    }).join('');
  } else {
    aList.innerHTML = `<div class="muted">${T('noAlerts')}</div>`;
  }

  // Logs Tab
  if (!logPaused) {
    lastLogs = data.tracker.logs || [];
    renderLogs();
  }

  // Drives Tab: All Connected PC Drives (Health + Total/Used/Free) — ONLY visible in Devices/Drives tab
  const pcDrives = data.pc_drives || [];
  const pcList = document.getElementById('pcDrivesList');
  if (pcDrives.length) {
    pcList.innerHTML = pcDrives.map(d => {
      const hLevel = d.health_level || 'unknown';
      const hCls = hLevel === 'healthy' ? 'h-healthy' : (hLevel === 'warning' ? 'h-warning' : (hLevel === 'critical' ? 'h-critical' : ''));
      const hTagCls = hLevel === 'healthy' ? 't-ok' : (hLevel === 'warning' ? 't-warn' : (hLevel === 'critical' ? 't-err' : 't-cnt'));
      const hWord = hLevel === 'healthy' ? T('healthHealthy') : (hLevel === 'warning' ? T('healthWarning') : (hLevel === 'critical' ? T('healthCritical') : T('healthUnknown')));
      const hPctTxt = (d.health_percent !== null && d.health_percent !== undefined) ? ` ${d.health_percent}%` : '';
      const errCount = (d.read_errors || 0) + (d.write_errors || 0);
      const errHtml = errCount > 0 ? `<span class="pill-tag t-err">${escHtml(T('errorsLabel'))}: ${errCount}</span>` : '';
      const capCls = d.used_percent >= 94 ? 'cap-crit' : (d.used_percent >= 84 ? 'cap-warn' : '');
      const hwMeta = [d.model, d.media_type && d.media_type !== 'Unspecified' ? d.media_type : '', d.bus_type].filter(Boolean).join(' • ');
      const titleTxt = d.label ? `${d.root} (${d.label})` : d.root;
      return `
        <div class="pc-drive-card ${hCls}">
          <div class="pc-drive-top">
            <div class="pc-drive-id">
              <div class="pc-letter">${escHtml(d.letter)}:</div>
              <div style="min-width:0;">
                <div class="mono" style="font-weight:700;color:#fff;font-size:13px;">${escHtml(titleTxt)}</div>
                <div class="pc-model" title="${escHtml(hwMeta)}">${escHtml(hwMeta || d.root)}</div>
              </div>
            </div>
            <div style="display:flex;gap:5px;flex-wrap:wrap;justify-content:flex-end;">
              <span class="pill-tag ${hTagCls}">${escHtml(T('healthLabel'))} ${escHtml(hWord)}${escHtml(hPctTxt)}</span>
              ${errHtml}
            </div>
          </div>
          <div class="cap-track"><div class="cap-fill ${capCls}" style="width:${Number(d.used_percent) || 0}%"></div></div>
          <div class="cap-stats">
            <span>${escHtml(T('capTotal'))}: <strong style="color:#fff;">${escHtml(fmtCap(d.total_bytes))}</strong></span>
            <span>${escHtml(T('capUsed'))}: <strong style="color:#67e8ff;">${escHtml(fmtCap(d.used_bytes))}</strong> (${Number(d.used_percent) || 0}%)</span>
            <span>${escHtml(T('capFree'))}: <strong style="color:#22e58b;">${escHtml(fmtCap(d.free_bytes))}</strong></span>
          </div>
        </div>
      `;
    }).join('');
  } else {
    pcList.innerHTML = `<div class="muted">${T('noDrives')}</div>`;
  }

  // Drives Tab: Scanned Paths
  document.getElementById('scanInfo').textContent = T('lastScan')(data.scanner.total_files.toLocaleString(), data.scanner.last_scan_duration);
  const dList = document.getElementById('drivesList');
  dList.innerHTML = drives.length ? drives.map(d => `
    <div class="row-item ${d.online ? 'ok' : 'err'}">
      <div>
        <div class="mono" style="font-weight:700;color:#fff;">${escHtml(d.path)}</div>
        <div class="muted">${Number(d.count) || 0} ${escHtml(T('filesWord'))} (PS4: ${Number(d.ps4) || 0} | PS5: ${Number(d.ps5) || 0})</div>
      </div>
      <div style="display:flex;gap:8px;align-items:center;">
        <span class="pill-tag ${d.online ? 't-ok' : 't-err'}">${d.online ? escHtml(T('online')) : escHtml(T('offline'))}</span>
        <button class="btn-danger" onclick='removePath(${JSON.stringify(d.path)})'>${escHtml(T('remove'))}</button>
      </div>
    </div>
  `).join('') : `<div class="muted">${escHtml(T('noDrives'))}</div>`;

  // Updates & Timer Tabs
  renderUpdates(data);
  renderTimer(data);
}

/* ================= SMART UPDATE MANAGER (PS5 / PS4) ================= */
let _lastAvailDrivesKey = '';
let _selectedUpdTargets = new Set();
let _lastUpdItemsById = {};
let _pendingModalAction = null;

function getEffectiveUpdSource() {
  const custom = (document.getElementById('updSourceCustom').value || '').trim();
  if (custom) return custom;
  return (document.getElementById('updSourceSelect').value || '').trim();
}

function syncUpdDriveControls(data) {
  const avail = data.available_drives || [];
  const scanPaths = (data.config && data.config.scan_paths) ? data.config.scan_paths : [];
  const allTargets = Array.from(new Set([...scanPaths, ...avail.filter(d => !d.toUpperCase().startsWith('C:'))]));
  const key = avail.join('|') + '||' + allTargets.join('|');
  if (key === _lastAvailDrivesKey) return;
  _lastAvailDrivesKey = key;

  const sel = document.getElementById('updSourceSelect');
  const prevSrc = sel.value;
  const nonC = avail.filter(d => !d.toUpperCase().startsWith('C:'));
  const srcOptions = nonC.length ? nonC : avail;
  sel.innerHTML = srcOptions.length
    ? srcOptions.map(d => `<option value="${escHtml(d)}">${escHtml(d)}</option>`).join('')
    : '<option value="">--</option>';
  if (prevSrc && srcOptions.includes(prevSrc)) {
    sel.value = prevSrc;
  } else if (srcOptions.length) {
    // Default to the last connected non-C drive (typically newly plugged-in USB HDD)
    sel.value = srcOptions[srcOptions.length - 1];
  }

  // Initialize targets to all non-source archive drives
  if (!_selectedUpdTargets.size) {
    allTargets.forEach(p => _selectedUpdTargets.add(p));
  }
  renderUpdTargetChips(allTargets);
}

function renderUpdTargetChips(allTargets) {
  const src = getEffectiveUpdSource().toLowerCase();
  const box = document.getElementById('updTargetChips');
  if (!allTargets || !allTargets.length) {
    box.innerHTML = `<span class="muted">${escHtml(T('noDrives'))}</span>`;
    return;
  }
  box.innerHTML = allTargets.map(p => {
    const isSame = src && (p.toLowerCase() === src || src.startsWith(p.toLowerCase()));
    const sel = !isSame && _selectedUpdTargets.has(p);
    return `<button type="button" class="target-chip ${sel ? 'selected' : ''} ${isSame ? 'disabled' : ''}" onclick='toggleUpdTarget(${JSON.stringify(p)})'>${sel ? '✓ ' : ''}${escHtml(p)}</button>`;
  }).join('');
}

function onUpdSourceChange() {
  if (!lastStatusData) return;
  const avail = lastStatusData.available_drives || [];
  const scanPaths = (lastStatusData.config && lastStatusData.config.scan_paths) ? lastStatusData.config.scan_paths : [];
  const allTargets = Array.from(new Set([...scanPaths, ...avail.filter(d => !d.toUpperCase().startsWith('C:'))]));
  renderUpdTargetChips(allTargets);
}

function toggleUpdTarget(p) {
  if (_selectedUpdTargets.has(p)) _selectedUpdTargets.delete(p);
  else _selectedUpdTargets.add(p);
  onUpdSourceChange();
}

async function runUpdateScan() {
  const src = getEffectiveUpdSource();
  const targets = Array.from(_selectedUpdTargets).filter(t => t.toLowerCase() !== src.toLowerCase());
  const btn = document.getElementById('btnUpdScan');
  btn.disabled = true;
  btn.textContent = T('updScanning');
  try {
    const res = await fetch('/api/updates/scan', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ source_path: src, target_paths: targets })
    });
    const out = await res.json();
    if (!out.ok) {
      showToast(out.error || 'Error');
    } else {
      showToast(T('toastUpdScanDone'));
    }
  } catch (e) {
    showToast(String(e));
  }
  btn.disabled = false;
  btn.textContent = T('updScanBtn');
  refresh();
}

function openConfirmModal(opts) {
  _pendingModalAction = opts.onConfirm;
  document.getElementById('modalTitle').textContent = opts.title;
  document.getElementById('modalDesc').textContent = opts.desc;
  const filesBox = document.getElementById('modalFiles');
  filesBox.innerHTML = (opts.files || []).map(f => `
    <div class="upd-file-row">
      <span class="mono" style="overflow:hidden;text-overflow:ellipsis;white-space:nowrap;">${escHtml(f.filename)}</span>
      <span class="mono muted" style="flex-shrink:0;">${escHtml(fmtSize(f.size))}</span>
    </div>
  `).join('');
  const dfWrap = document.getElementById('modalDeleteFirstWrap');
  const dfChk = document.getElementById('modalDeleteFirstChk');
  if (opts.showDeleteFirst) {
    dfWrap.style.display = 'flex';
    dfChk.checked = false;
    document.getElementById('modalDeleteFirstLbl').textContent = T('modalDeleteFirstLbl');
  } else {
    dfWrap.style.display = 'none';
    dfChk.checked = false;
  }
  const okBtn = document.getElementById('btnModalOk');
  okBtn.textContent = opts.okLabel || T('modalConfirm');
  okBtn.className = opts.danger ? 'btn-danger' : 'btn-primary';
  if (opts.danger) {
    okBtn.style.padding = '9px 18px';
    okBtn.style.fontSize = '13px';
    okBtn.style.fontWeight = '600';
  } else {
    okBtn.style.padding = '';
    okBtn.style.fontSize = '';
    okBtn.style.fontWeight = '';
  }
  document.getElementById('confirmModal').classList.add('open');
}

function closeConfirmModal() {
  _pendingModalAction = null;
  document.getElementById('confirmModal').classList.remove('open');
}

async function confirmModalExecute() {
  const fn = _pendingModalAction;
  const deleteFirst = !!document.getElementById('modalDeleteFirstChk').checked;
  closeConfirmModal();
  if (fn) await fn(deleteFirst);
}

function askPs5Apply(itemId) {
  const it = _lastUpdItemsById[itemId];
  if (!it) return;
  openConfirmModal({
    title: T('modalPs5Title'),
    desc: T('modalPs5Desc')(it),
    files: it.new_files || [],
    showDeleteFirst: !!it.low_space,
    okLabel: T('modalCopyBtn'),
    danger: false,
    onConfirm: async (deleteFirst) => {
      const res = await fetch('/api/updates/ps5/apply', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ item_id: itemId, delete_old_first: deleteFirst })
      });
      const out = await res.json();
      if (!out.ok) showToast(out.error || 'Error');
      else showToast(T('toastUpdPs5Started'));
      refresh();
    }
  });
}

function askPs4Delete(itemId) {
  const it = _lastUpdItemsById[itemId];
  if (!it) return;
  openConfirmModal({
    title: T('modalPs4DelTitle'),
    desc: T('modalPs4DelDesc')(it),
    files: it.old_files || [],
    showDeleteFirst: false,
    okLabel: T('modalDeleteBtn'),
    danger: true,
    onConfirm: async () => {
      const res = await fetch('/api/updates/ps4/delete', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ item_id: itemId })
      });
      const out = await res.json();
      if (!out.ok) showToast(out.error || 'Error');
      else showToast(T('toastUpdPs4Deleted'));
      refresh();
    }
  });
}

function askPs4Transfer(itemId) {
  const it = _lastUpdItemsById[itemId];
  if (!it) return;
  openConfirmModal({
    title: T('modalPs4CopyTitle'),
    desc: T('modalPs4CopyDesc')(it),
    files: it.new_files || [],
    showDeleteFirst: false,
    okLabel: T('modalCopyBtn'),
    danger: false,
    onConfirm: async () => {
      const res = await fetch('/api/updates/ps4/transfer', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ item_id: itemId })
      });
      const out = await res.json();
      if (!out.ok) showToast(out.error || 'Error');
      else showToast(T('toastUpdPs4Started'));
      refresh();
    }
  });
}

async function cancelUpdateJob() {
  await fetch('/api/updates/cancel', { method: 'POST' });
  showToast(T('toastUpdCancelled'));
  refresh();
}

function renderUpdates(data) {
  syncUpdDriveControls(data);
  const upd = data.updates || {};
  const job = upd.job || {};
  const items = upd.items || [];
  _lastUpdItemsById = {};
  items.forEach(it => { _lastUpdItemsById[it.id] = it; });

  // Sidebar live dot
  document.getElementById('updateDot').style.display = job.active ? 'block' : 'none';

  // Live transfer job banner
  const jb = document.getElementById('updJobBanner');
  if (job.active) {
    jb.style.display = 'flex';
    document.getElementById('updJobPlat').textContent = job.platform || 'PS';
    document.getElementById('updJobTitle').textContent = job.title_id || '';
    const phMap = { copying: T('updPhaseCopy'), verifying: T('updPhaseVerify'), deleting: T('updPhaseDel') };
    document.getElementById('updJobPhase').textContent = `${phMap[job.phase] || job.phase} (${job.files_done}/${job.files_total})`;
    document.getElementById('updJobSpeed').textContent = `${Number(job.speed_mbps || 0).toFixed(1)} MB/s`;
    document.getElementById('updJobPct').textContent = `${Number(job.percent || 0).toFixed(1)}%`;
    document.getElementById('updJobBar').style.width = `${Number(job.percent || 0)}%`;
    document.getElementById('updJobFile').textContent = job.current_file || '';
    document.getElementById('updJobBytes').textContent = `${fmtSize(job.copied_bytes)} / ${fmtSize(job.total_bytes)}`;
  } else {
    jb.style.display = 'none';
  }

  // Summary strip
  const sumRow = document.getElementById('updSummaryRow');
  if (upd.source_path) {
    const ps5Cnt = items.filter(i => i.platform === 'PS5').length;
    const ps4Cnt = items.filter(i => i.platform === 'PS4').length;
    sumRow.style.display = 'flex';
    sumRow.innerHTML = `
      <span class="pill-tag t-info">${escHtml(T('updSummaryPs5')(ps5Cnt))}</span>
      <span class="pill-tag t-info">${escHtml(T('updSummaryPs4')(ps4Cnt))}</span>
      <span class="pill-tag t-ok">${escHtml(T('updSummaryUpToDate')(upd.up_to_date_count || 0))}</span>
      <span class="pill-tag t-cnt">${escHtml(T('updSummaryUnmatched')(upd.unmatched_source_count || 0))}</span>
    `;
  } else {
    sumRow.style.display = 'none';
  }

  const listEl = document.getElementById('updItemsList');
  if (!upd.source_path) {
    listEl.innerHTML = `<div class="muted">${escHtml(T('updEmpty'))}</div>`;
    return;
  }
  if (!items.length) {
    listEl.innerHTML = `<div class="muted">${escHtml(T('updNoMatches'))}</div>`;
    return;
  }

  listEl.innerHTML = items.map(it => {
    const isPs5 = it.platform === 'PS5';
    const disabledAttr = job.active ? 'disabled style="opacity:0.5;cursor:not-allowed;"' : '';
    let actionHtml = '';
    if (it.status === 'done') {
      actionHtml = `<span class="pill-tag t-ok" style="padding:6px 12px;font-size:12px;">${escHtml(T('updDoneBadge'))}</span>`;
    } else if (isPs5) {
      actionHtml = `<button class="btn-primary" ${disabledAttr} onclick='askPs5Apply(${JSON.stringify(it.id)})'>${escHtml(T('updBtnPs5Apply'))}</button>`;
    } else if (it.status === 'ps4_needs_delete_confirm') {
      actionHtml = `<button class="btn-danger" style="padding:8px 14px;font-size:12.5px;font-weight:600;" ${disabledAttr} onclick='askPs4Delete(${JSON.stringify(it.id)})'>${escHtml(T('updBtnPs4Del')((it.old_files || []).length))}</button>`;
    } else {
      const step1Badge = it.status === 'ps4_old_deleted'
        ? `<span class="pill-tag t-ok">${escHtml(T('updStep1Done'))}</span>`
        : '';
      actionHtml = `
        <div style="display:flex;align-items:center;gap:8px;flex-wrap:wrap;">
          ${step1Badge}
          <button class="btn-primary" ${disabledAttr} onclick='askPs4Transfer(${JSON.stringify(it.id)})'>${escHtml(T('updBtnPs4Copy')((it.new_files || []).length))}</button>
        </div>
      `;
    }

    const oldFilesHtml = (it.old_files && it.old_files.length) ? `
      <div style="font-size:11.5px;color:var(--amber);font-weight:600;margin-top:2px;">${escHtml(T('updOldFiles'))} (${it.old_files.length} • ${escHtml(fmtSize(it.total_old_bytes))})</div>
      <div class="upd-file-box">
        ${it.old_files.map(f => `<div class="upd-file-row"><span class="mono" style="color:#ffd08a;">${escHtml(f.filename)}</span><span class="mono muted">${escHtml(fmtSize(f.size))}</span></div>`).join('')}
      </div>
    ` : '';

    const newFilesHtml = (it.new_files && it.new_files.length) ? `
      <div style="font-size:11.5px;color:#67e8ff;font-weight:600;margin-top:2px;">${escHtml(T('updNewFiles'))} (${it.new_files.length} • ${escHtml(fmtSize(it.total_copy_bytes))})</div>
      <div class="upd-file-box">
        ${it.new_files.map(f => `<div class="upd-file-row"><span class="mono" style="color:#e6f7ff;">${escHtml(f.filename)}</span><span class="mono muted">${escHtml(fmtSize(f.size))}</span></div>`).join('')}
      </div>
    ` : '';

    const baseBadge = (!isPs5 && it.base_files_protected > 0)
      ? `<span class="pill-tag t-ok">${escHtml(T('updBaseProtected')(it.base_files_protected))}</span>`
      : '';
    const lowSpaceHtml = (it.low_space && it.status !== 'done')
      ? `<div style="font-size:11.5px;color:var(--amber);">${escHtml(T('updLowSpaceWarn'))}</div>`
      : '';
    const errHtml = it.error
      ? `<div style="font-size:11.5px;color:#ff8090;">${escHtml(it.error)}</div>`
      : '';

    return `
      <div class="upd-card ${isPs5 ? 'ps5' : 'ps4'} ${it.status === 'done' ? 'done' : ''}">
        <div class="upd-card-head">
          <div style="display:flex;align-items:center;gap:7px;flex-wrap:wrap;">
            <span class="pill-tag ${isPs5 ? 't-info' : 't-warn'}">${escHtml(it.platform)}</span>
            <span class="mono" style="font-weight:700;color:#fff;font-size:13.5px;">${escHtml(it.title_id)}</span>
            <span class="pill-tag t-cnt">${escHtml(it.region)}</span>
            <span class="pill-tag t-ok mono">${escHtml(it.old_version)} → ${escHtml(it.new_version)}</span>
            ${baseBadge}
          </div>
          ${actionHtml}
        </div>
        <div class="muted" style="display:flex;flex-wrap:wrap;gap:12px;">
          <span>${escHtml(T('updDestFolder'))} <span class="mono" style="color:#d6e7ff;">${escHtml(it.dest_dir)}</span></span>
          <span>${escHtml(T('updFreeSpace'))} <strong style="color:#22e58b;">${escHtml(fmtCap(it.dest_free_bytes))}</strong></span>
        </div>
        ${lowSpaceHtml}
        ${errHtml}
        ${oldFilesHtml}
        ${newFilesHtml}
      </div>
    `;
  }).join('');
}

/* ================= AUTO-SHUTDOWN TIMER ================= */
let _lastTimerState = {};

function fmtClock(sec) {
  sec = Math.max(0, Math.floor(sec || 0));
  const h = Math.floor(sec / 3600);
  const m = Math.floor((sec % 3600) / 60);
  const s = sec % 60;
  const pad = (n) => String(n).padStart(2, '0');
  return h > 0 ? `${pad(h)}:${pad(m)}:${pad(s)}` : `${pad(m)}:${pad(s)}`;
}

async function toggleTimerEnabled() {
  const next = !_lastTimerState.enabled;
  await fetch('/api/timer/config', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ enabled: next })
  });
  showToast(next ? T('toastTimerOn') : T('toastTimerOff'));
  refresh();
}

async function setTimerSetting(patch) {
  await fetch('/api/timer/config', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(patch)
  });
  refresh();
}

async function cancelShutdownTimer() {
  await fetch('/api/timer/cancel', { method: 'POST' });
  showToast(T('toastTimerOff'));
  refresh();
}

function renderTimer(data) {
  const tm = data.shutdown || {};
  _lastTimerState = tm;
  const enabled = !!tm.enabled;
  const state = tm.state || 'off';
  const mode = tm.mode || 'after_transfer';
  const action = tm.action || 'shutdown';

  // Sidebar live dot
  const tDot = document.getElementById('timerDot');
  tDot.style.display = enabled ? 'block' : 'none';
  tDot.style.background = (state === 'countdown' || state === 'triggered') ? 'var(--amber)' : 'var(--cyan)';
  tDot.style.boxShadow = (state === 'countdown' || state === 'triggered') ? '0 0 9px var(--amber)' : '0 0 9px var(--cyan)';

  document.getElementById('timerEnableSwitch').classList.toggle('on', enabled);
  const togLbl = document.getElementById('lblTimerToggleText');
  togLbl.textContent = enabled ? T('timerOn') : T('timerOff');
  togLbl.style.color = enabled ? 'var(--cyan)' : 'var(--muted)';

  const hero = document.getElementById('timerHeroBox');
  hero.className = 'timer-hero' + (state === 'countdown' || state === 'triggered' ? ' counting' : (enabled ? ' armed' : ''));

  const badge = document.getElementById('timerStateBadge');
  const desc = document.getElementById('timerStateDesc');
  const actWord = action === 'sleep' ? T('timerWordSleep') : T('timerWordShutdown');

  if (state === 'triggered') {
    badge.className = 'pill-tag t-err';
    badge.textContent = T('timerStateTriggered');
    desc.textContent = T('timerDescTriggered');
  } else if (state === 'countdown') {
    badge.className = 'pill-tag t-warn';
    badge.textContent = T('timerStateCountdown');
    desc.textContent = T('timerDescCountdown')(actWord);
  } else if (state === 'transferring') {
    badge.className = 'pill-tag t-ok';
    badge.textContent = T('timerStateTransferring');
    desc.textContent = T('timerDescTransferring');
  } else if (state === 'waiting') {
    badge.className = 'pill-tag t-info';
    badge.textContent = T('timerStateWaiting');
    desc.textContent = T('timerDescWaiting');
  } else {
    badge.className = 'pill-tag t-cnt';
    badge.textContent = T('timerStateOff');
    desc.textContent = T('timerDescOff');
  }

  const displaySec = enabled
    ? (tm.remaining_seconds || 0)
    : (mode === 'countdown' ? (tm.countdown_minutes || 60) * 60 : (tm.idle_minutes || 3) * 60);
  document.getElementById('timerClock').textContent = fmtClock(displaySec);
  document.getElementById('btnTimerCancel').style.display = (enabled || state === 'triggered') ? 'inline-block' : 'none';

  document.getElementById('btnModeAfterTransfer').classList.toggle('active', mode === 'after_transfer');
  document.getElementById('btnModeCountdown').classList.toggle('active', mode === 'countdown');
  document.getElementById('btnActionShutdown').classList.toggle('active', action === 'shutdown');
  document.getElementById('btnActionSleep').classList.toggle('active', action === 'sleep');

  document.getElementById('boxIdleDelay').style.display = mode === 'after_transfer' ? 'flex' : 'none';
  document.getElementById('boxCountdownDelay').style.display = mode === 'countdown' ? 'flex' : 'none';

  document.querySelectorAll('#gracePills .choice-pill').forEach(btn => {
    btn.classList.toggle('active', Number(btn.dataset.min) === Number(tm.idle_minutes || 3));
  });
  document.querySelectorAll('#countdownPills .choice-pill').forEach(btn => {
    btn.classList.toggle('active', Number(btn.dataset.cmin) === Number(tm.countdown_minutes || 60));
  });
}

async function refresh() {
  try {
    const res = await fetch('/api/status');
    const data = await res.json();
    lastStatusData = data;
    renderStatus(data);
  } catch (e) {}
}

applyStaticTranslations();
refresh();
setInterval(refresh, 1200);
</script>
</body>
</html>
"""


class WebUIHandler(http.server.BaseHTTPRequestHandler):
    scanner = None
    tracker = None
    cfg = None
    disk_monitor = None
    shutdown_mgr = None
    update_mgr = None

    def log_message(self, format, *args):
        pass

    def _send_json(self, obj, status=200):
        body = json.dumps(obj, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _read_json(self):
        length = int(self.headers.get("Content-Length", "0"))
        if length <= 0:
            return {}
        return json.loads(self.rfile.read(length).decode("utf-8"))

    def do_GET(self):
        path = urllib.parse.urlparse(self.path).path
        if path == "/" or path == "/index.html":
            body = DASHBOARD_HTML.encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
        elif path == "/favicon.ico":
            ico_path = _get_resource_path("ps30.ico")
            if ico_path.exists():
                body = ico_path.read_bytes()
                self.send_response(200)
                self.send_header("Content-Type", "image/x-icon")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)
            else:
                self.send_error(404)
        elif path == "/ps30.png":
            png_path = _get_resource_path("ps30.png")
            if png_path.exists():
                body = png_path.read_bytes()
                self.send_response(200)
                self.send_header("Content-Type", "image/png")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)
            else:
                self.send_error(404)
        elif path == "/api/status":
            pc_drives = self.disk_monitor.get_all_pc_drives() if self.disk_monitor else []
            self._send_json({
                "config": self.cfg,
                "ips": get_local_ips(),
                "available_drives": get_available_windows_drives(),
                "pc_drives": pc_drives,
                "scanner": self.scanner.get_summary(),
                "tracker": self.tracker.get_snapshot(),
                "shutdown": self.shutdown_mgr.get_status() if self.shutdown_mgr else {},
                "updates": self.update_mgr.get_status() if self.update_mgr else {},
            })
        else:
            self.send_error(404)

    def do_POST(self):
        path = urllib.parse.urlparse(self.path).path
        if path == "/api/scan":
            summary = self.scanner.scan_paths(self.cfg["scan_paths"])
            if self.disk_monitor:
                self.disk_monitor.refresh_async(force=True)
            self._send_json({"ok": True, "scanner": summary})
        elif path == "/api/disks/refresh":
            data = self._read_json()
            if self.disk_monitor:
                if data.get("sync"):
                    self.disk_monitor.refresh_sync()
                else:
                    self.disk_monitor.refresh_async(force=False, min_interval=30.0)
            self._send_json({"ok": True})
        elif path == "/api/paths/add":
            data = self._read_json()
            new_path = data.get("path", "").strip()
            if new_path:
                excl = self.cfg.setdefault("excluded_paths", [])
                self.cfg["excluded_paths"] = [
                    p for p in excl if os.path.normpath(p).lower() != os.path.normpath(new_path).lower()
                ]
                if new_path not in self.cfg["scan_paths"]:
                    self.cfg["scan_paths"].append(new_path)
                save_config(self.cfg)
                self.scanner.scan_single_root(new_path)
            self._send_json({"ok": True, "paths": self.cfg["scan_paths"]})
        elif path == "/api/paths/remove":
            data = self._read_json()
            rem_path = data.get("path", "").strip()
            if rem_path in self.cfg["scan_paths"]:
                self.cfg["scan_paths"].remove(rem_path)
                excl = self.cfg.setdefault("excluded_paths", [])
                if rem_path not in excl:
                    excl.append(rem_path)
                save_config(self.cfg)
                self.scanner.scan_paths(self.cfg["scan_paths"])
            self._send_json({"ok": True, "paths": self.cfg["scan_paths"]})
        elif path == "/api/alerts/clear":
            self.tracker.clear_alerts()
            self._send_json({"ok": True})
        elif path == "/api/logs/clear":
            self.tracker.clear_logs()
            self._send_json({"ok": True})
        elif path == "/api/mode":
            data = self._read_json()
            if "bypass_local" in data:
                self.tracker.bypass_local = bool(data["bypass_local"])
            if "offline_mode" in data:
                self.tracker.offline_mode = bool(data["offline_mode"])
                self.cfg["verify_remote_size"] = not self.tracker.offline_mode
                save_config(self.cfg)
            if "language" in data and isinstance(data["language"], str):
                self.cfg["language"] = data["language"].strip()[:10]
                save_config(self.cfg)
            self._send_json({
                "ok": True,
                "bypass_local": self.tracker.bypass_local,
                "offline_mode": self.tracker.offline_mode,
                "language": self.cfg.get("language", "fa"),
            })
        elif path == "/api/timer/config":
            data = self._read_json()
            if self.shutdown_mgr:
                st = self.shutdown_mgr.configure(
                    enabled=data.get("enabled") if "enabled" in data else None,
                    mode=data.get("mode"),
                    action=data.get("action"),
                    idle_minutes=data.get("idle_minutes"),
                    countdown_minutes=data.get("countdown_minutes"),
                )
                self._send_json({"ok": True, "shutdown": st})
            else:
                self._send_json({"ok": False, "error": "Timer unavailable"}, status=500)
        elif path == "/api/timer/cancel":
            if self.shutdown_mgr:
                st = self.shutdown_mgr.cancel()
                self._send_json({"ok": True, "shutdown": st})
            else:
                self._send_json({"ok": False, "error": "Timer unavailable"}, status=500)
        elif path == "/api/updates/scan":
            data = self._read_json()
            if self.update_mgr:
                res = self.update_mgr.scan_compare(
                    data.get("source_path", ""),
                    data.get("target_paths", []),
                )
                self._send_json(res)
            else:
                self._send_json({"ok": False, "error": "Update manager unavailable"}, status=500)
        elif path == "/api/updates/ps5/apply":
            data = self._read_json()
            if self.update_mgr:
                res = self.update_mgr.start_ps5_overwrite(
                    data.get("item_id", ""),
                    delete_old_first=bool(data.get("delete_old_first", False)),
                )
                self._send_json(res)
            else:
                self._send_json({"ok": False, "error": "Update manager unavailable"}, status=500)
        elif path == "/api/updates/ps4/delete":
            data = self._read_json()
            if self.update_mgr:
                res = self.update_mgr.delete_ps4_old_updates(data.get("item_id", ""))
                self._send_json(res)
            else:
                self._send_json({"ok": False, "error": "Update manager unavailable"}, status=500)
        elif path == "/api/updates/ps4/transfer":
            data = self._read_json()
            if self.update_mgr:
                res = self.update_mgr.start_ps4_transfer(data.get("item_id", ""))
                self._send_json(res)
            else:
                self._send_json({"ok": False, "error": "Update manager unavailable"}, status=500)
        elif path == "/api/updates/cancel":
            if self.update_mgr:
                self._send_json(self.update_mgr.cancel_job())
            else:
                self._send_json({"ok": False, "error": "Update manager unavailable"}, status=500)
        else:
            self.send_error(404)


class ThreadedWebServer(socketserver.ThreadingMixIn, http.server.HTTPServer):
    daemon_threads = True
    allow_reuse_address = True


def start_web_ui(
    host: str,
    port: int,
    scanner,
    tracker,
    cfg,
    disk_monitor=None,
    shutdown_mgr=None,
    update_mgr=None,
):
    handler_cls = type(
        "BoundWebUIHandler",
        (WebUIHandler,),
        {
            "scanner": scanner,
            "tracker": tracker,
            "cfg": cfg,
            "disk_monitor": disk_monitor,
            "shutdown_mgr": shutdown_mgr,
            "update_mgr": update_mgr,
        },
    )
    server = ThreadedWebServer((host, port), handler_cls)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    return server
