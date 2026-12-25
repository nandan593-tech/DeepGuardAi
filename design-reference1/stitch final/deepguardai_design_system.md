---
name: "DeepGuardAI — Sentinel Pro Design System"
description: "Minimalist, light-first enterprise cybersecurity design system for real-time deepfake detection and digital impersonation defense."
---

## Overview

DeepGuardAI — Sentinel Pro is a trustworthy commercial cybersecurity platform for real-time voice cloning, deepfake video, and digital impersonation defense. Designed with **light mode as the default** (`#F6F8FC` canvas, `#FFFFFF` cards, `#2563EB` royal blue primary accent, `#0891B2` cyan-teal secondary accent), it pairs generous whitespace, `12–16px` rounded corners, and subtle elevation with a sophisticated dark mode.

Every screen prioritizes **usability, accessibility, clarity, and evidence-first presentation**, clearly distinguishing live backend inference from planned capabilities and preview telemetry.

## Colors

The palette uses a clean, trustworthy light-mode foundation (`#F6F8FC` background, `#FFFFFF` cards, `#E2E8F0` borders) with Royal Blue (`#2563EB`) for primary actions and Analytical Cyan (`#0891B2`) for live telemetry, paired with a sophisticated dark mode and four-tier semantic risk colors (`0–30` Low Risk, `31–60` Suspicious, `61–80` High Risk, `81–100` Critical Risk).

```yaml
colors:
  risk-low: "#22C55E"
  on-risk-low: "#052E16"
  risk-suspicious: "#F59E0B"
  on-risk-suspicious: "#451A03"
  risk-high: "#F97316"
  on-risk-high: "#431407"
  risk-critical: "#EF4444"
  on-risk-critical: "#1C1C1C"
  primary-action: "#2563EB"
  on-primary-action: "#FFFFFF"
  light:
    background: "#F6F8FC"
    on-background: "#0F172A"
    sidebar: "#FFFFFF"
    surface: "#FFFFFF"
    on-surface: "#0F172A"
    surface-elevated: "#F8FAFC"
    on-surface-muted: "#475569"
    primary: "#2563EB"
    on-primary: "#FFFFFF"
    primary-container: "#EFF6FF"
    on-primary-container: "#1E3A8A"
    secondary: "#0E7490"
    on-secondary: "#ECECEC"
    secondary-container: "#ECFEFF"
    on-secondary-container: "#164E63"
    outline: "#E2E8F0"
    outline-variant: "#CBD5E1"
    risk-low-bg: "#DCFCE7"
    risk-low-text: "#166534"
    risk-suspicious-bg: "#FEF3C7"
    risk-suspicious-text: "#92400E"
    risk-high-bg: "#FFEDD5"
    risk-high-text: "#9A3412"
    risk-critical-bg: "#FEE2E2"
    risk-critical-text: "#991B1B"
  dark:
    background: "#080C14"
    on-background: "#F8FAFC"
    sidebar: "#0D1420"
    surface: "#111B2B"
    on-surface: "#F8FAFC"
    surface-elevated: "#172337"
    on-surface-muted: "#94A3B8"
    primary: "#60A5FA"
    on-primary: "#05070E"
    primary-container: "#1E3A8A"
    on-primary-container: "#DBEAFE"
    secondary: "#22D3EE"
    on-secondary: "#082F49"
    secondary-container: "#083344"
    on-secondary-container: "#CFFAFE"
    outline: "#1E293B"
    outline-variant: "#334155"
    risk-low-bg: "#052E16"
    risk-low-text: "#4ADE80"
    risk-suspicious-bg: "#451A03"
    risk-suspicious-text: "#FBBF24"
    risk-high-bg: "#431407"
    risk-high-text: "#FB923C"
    risk-critical-bg: "#450A0A"
    risk-critical-text: "#F87171"
```

## Typography

**Inter** anchors both display headlines and dense operational UI with crisp vertical proportions and open apertures. **Source Code Pro** handles all inference latencies, timestamps, risk scores, SHA-256 checksums, and API telemetry with `tabular-nums` alignment.

```yaml
typography:
  display-lg:
    fontFamily: "Inter"
    fontSize: 40px
    fontWeight: 700
    lineHeight: 48px
    letterSpacing: -0.8px
  display-lg-mobile:
    fontFamily: "Inter"
    fontSize: 28px
    fontWeight: 700
    lineHeight: 34px
    letterSpacing: -0.5px
  headline-lg:
    fontFamily: "Inter"
    fontSize: 24px
    fontWeight: 600
    lineHeight: 32px
    letterSpacing: -0.4px
  headline-lg-mobile:
    fontFamily: "Inter"
    fontSize: 20px
    fontWeight: 600
    lineHeight: 28px
    letterSpacing: -0.3px
  headline-md:
    fontFamily: "Inter"
    fontSize: 18px
    fontWeight: 600
    lineHeight: 26px
    letterSpacing: -0.2px
  headline-sm:
    fontFamily: "Inter"
    fontSize: 15px
    fontWeight: 600
    lineHeight: 22px
    letterSpacing: -0.1px
  body-md:
    fontFamily: "Inter"
    fontSize: 14px
    fontWeight: 400
    lineHeight: 20px
    letterSpacing: 0px
  body-sm:
    fontFamily: "Inter"
    fontSize: 13px
    fontWeight: 400
    lineHeight: 18px
    letterSpacing: 0px
  label-lg:
    fontFamily: "Inter"
    fontSize: 13px
    fontWeight: 600
    lineHeight: 18px
    letterSpacing: 0.1px
  label-md:
    fontFamily: "Inter"
    fontSize: 12px
    fontWeight: 500
    lineHeight: 16px
    letterSpacing: 0.2px
  label-sm:
    fontFamily: "Inter"
    fontSize: 12px
    fontWeight: 600
    lineHeight: 14px
    letterSpacing: 0.4px
  mono-md:
    fontFamily: "Source Code Pro"
    fontSize: 13px
    fontWeight: 500
    lineHeight: 18px
    letterSpacing: 0px
  mono-sm:
    fontFamily: "Source Code Pro"
    fontSize: 12px
    fontWeight: 500
    lineHeight: 16px
    letterSpacing: 0px
```

## Layout & Spacing

A strict **8px spacing system** (with a `4px` micro-step for compact badge padding and icon gaps) governs every surface. Desktop layouts (`1280px–1440px`) pair a collapsible `240px` left navigation rail (`64px` collapsed) with a fluid 12-column analytical grid (`16px` / `24px` gutters). On tablet (`768px`) and mobile (`390px`), multi-column grids collapse cleanly to single-column stacks and the sidebar moves behind a top-bar drawer toggle. The Chrome extension popup operates at a compact `380px` width with `16px` outer padding.

```yaml
spacing:
  gutter-xs: 4px
  gutter-sm: 8px
  gutter-md: 16px
  gutter-lg: 24px
  gutter-xl: 32px
  section: 48px
  page-margin: 24px
```

## Elevation & Depth

Hierarchy is established primarily through **tonal layering and crisp 1px borders** (`light-outline` / `dark-outline`), avoiding heavy drop shadows. Subtle frosted glass (`backdrop-blur-md`) is reserved for sticky top navigation bars and slide-over threat detail drawers so scrolling telemetry remains legible beneath.

## Shapes

Technical, precise geometry: `8px` (`DEFAULT`) for cards, buttons, and inputs; `12px` (`md`) for primary telemetry panels and modals; `4px` (`sm`) for compact badges and spectrogram cells; and `9999px` (`full`) for status pills and live capture indicators.

```yaml
rounded:
  sm: 6px
  DEFAULT: 12px
  md: 12px
  lg: 16px
  full: 9999px
```

## Motion & Micro-interaction

Motion communicates live system state without distraction. Interactive hover and toggle states resolve in `100ms`, drawers and panels enter in `220ms` with smooth deceleration, and risk gauge sweeps animate over `400ms`. All animations honor `prefers-reduced-motion: reduce`, disabling waveform pulses and panel slides when reduced motion is active.

```yaml
motion:
  state-change:
    duration: 100ms
    delay: 0ms
    timingFunction: ease-out
  surface-enter:
    duration: 220ms
    delay: 0ms
    timingFunction: cubic-bezier(0.2, 0, 0, 1)
  surface-exit:
    duration: 150ms
    delay: 0ms
    timingFunction: cubic-bezier(0.3, 0, 1, 1)
  gauge-sweep:
    duration: 400ms
    delay: 0ms
    timingFunction: cubic-bezier(0.22, 1, 0.36, 1)
```

## Voice & Content Strategy

- **Tone:** Clinical, transparent, and actionable. State what the model observed, what it could not verify, and what the operator should do next.
- **Capitalisation:** Sentence case for all headings, navigation items, buttons, and table headers (`Live monitoring`, `Start monitoring`, `Risk score`).
- **Terminology:** Use *Bona fide* / *Synthetic*, *Risk score (0–100)*, *Model confidence*, *Planned / Unavailable* for deferred modules (never pretend unbuilt features are live).
- **Privacy & Consent:** Always state explicitly that media is processed locally and raw recordings are not retained by default.

## Components

Component implementations live as individual HTML sticker sheet files in
`components/`. Each file contains the canonical, styled HTML components with
`<!-- COMPONENT: name -->` comment markers. Read each file before use.

- **Badge** → `@components/badge.html` — `badge-numeric`, `badge-dot`
- **Button** → `@components/button.html` — `button-primary`, `button-icon`, `button-with-icon`
- **Card** → `@components/card.html` — `card-elevated`, `card-action`, `card-interactive`, `card-interactive-2`
- **Table** → `@components/table.html` — `table-standard`, `table-interactive`, `table-selectable`
- **Typography** → `@components/typography.html` — `typography-display`, `typography-body`, `typography-label`
