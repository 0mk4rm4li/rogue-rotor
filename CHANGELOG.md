# Changelog

All notable changes to this project are documented here.
Format loosely follows [Keep a Changelog](https://keepachangelog.com/).

## [1.0.0] — 2026-07-23

Initial public release.

### Added
- 8 training scenarios across 4 attack categories, each with a beginner
  and intermediate track:
  - MAVLink Exploitation — unauthenticated command injection; leaked
    session tokens + geofence-blind mission injection.
  - GPS Spoofing — unchecked GPS overwrite; incremental drift under a
    jump-detection threshold.
  - WiFi Link Takeover — deauth + open rogue AP; deauth + handshake
    capture + dictionary crack on WPA2.
  - Telemetry Replay — capture-and-replay attack masking a real,
    continuous altitude loss.
  - Firmware Tampering — unsigned firmware push adding a geofence-bypass
    backdoor command.
- Real-time flight physics: the aircraft flies continuously (heading,
  speed, altitude, battery drain) independent of command input, polled
  live by the browser.
- FPV-style chase-camera flight view (HTML canvas, pseudo-3D scrolling
  ground/horizon), with live attack effects: link-up flashes, rotor
  spin-up, hijack banking, GPS "ghost" divergence marker, static/alarm/
  freeze overlays tied to specific attacks.
- Tactical top-down radar map (SVG) with flight trail and real-vs-
  believed position markers.
- Text-based attack console with progressive hints (not full solutions)
  and one-click scenario reset.
- Range-wide "Vulnerabilities Found" counter across all 8 scenarios.
- Single-container Docker deployment (`docker compose up --build`).

### Notes
- This release is intentionally simulation-only: every scenario runs
  against an in-memory Python state machine, not real hardware, real RF,
  or a real flight controller. See the Roadmap section in the README for
  a real-protocol (ArduPilot SITL + real MAVLink) direction under
  consideration for a future release.
