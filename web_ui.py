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
    gap: 10px;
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
    gap: 5px;
    padding: 10px 4px;
    cursor: pointer;
    transition: color 0.2s ease, transform 0.15s ease;
    font-family: inherit;
    font-size: 11px;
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
    </main>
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

  // Apply directional alignment on localized panels
  const dirTargets = ['panelAlerts', 'panelLog', 'panelDrives', 'pcDrivesList', 'alertsList', 'logsList', 'drivesList', 'addForm', 'settingsStrip', 'toast'];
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
        else:
            self.send_error(404)


class ThreadedWebServer(socketserver.ThreadingMixIn, http.server.HTTPServer):
    daemon_threads = True
    allow_reuse_address = True


def start_web_ui(host: str, port: int, scanner, tracker, cfg, disk_monitor=None):
    handler_cls = type(
        "BoundWebUIHandler",
        (WebUIHandler,),
        {"scanner": scanner, "tracker": tracker, "cfg": cfg, "disk_monitor": disk_monitor},
    )
    server = ThreadedWebServer((host, port), handler_cls)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    return server
