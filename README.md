<p align="center">
  <img src="docs/banner.svg" alt="Rogue Rotor" width="100%">
</p>

<p align="center">
  <a href="https://github.com/&lt;your-username&gt;/rogue-rotor/actions"><img alt="CI" src="https://github.com/&lt;your-username&gt;/rogue-rotor/actions/workflows/ci.yml/badge.svg"></a>
  <a href="LICENSE"><img alt="License: MIT" src="https://img.shields.io/badge/license-MIT-blue.svg"></a>
  <img alt="Python" src="https://img.shields.io/badge/python-3.12-blue.svg">
  <img alt="Docker" src="https://img.shields.io/badge/docker-ready-2496ED.svg">
  <img alt="Status" src="https://img.shields.io/badge/status-v1.0.0-success.svg">
</p>

<p align="center">
  <b>A local, sandboxed drone-hacking training range.</b><br>
  Practice MAVLink exploitation, GPS spoofing, WiFi link takeover, telemetry replay, and
  firmware tampering — against a live, real-time flight simulation, not a slideshow.
</p>

---

## Contents

- [Why this exists](#why-this-exists)
- [Screenshots](#screenshots)
- [Features](#features)
- [Quick start](#quick-start)
- [Scenarios](#scenarios)
- [How it works](#how-it-works)
- [Classroom use](#classroom-use)
- [Roadmap](#roadmap)
- [Contributing](#contributing)
- [Ethics & safety](#ethics--safety)
- [License](#license)

## Why this exists

Most "drone hacking" learning material is either a dry paper explaining a
CVE, or a real attack against real hardware that most people can't legally
or safely run. Rogue Rotor is neither — it's a live, real-time simulated
target you can actually attack, learn from, and reset, entirely on your
own machine, with nothing that transmits, jams, or touches real drone
hardware or airspace.

## Screenshots

**The range dashboard** — pick a scenario, see the vulnerabilities-found
scoreboard tick up as you clear them:

<p align="center">
  <img src="docs/screenshots/dashboard-menu.png" alt="Rogue Rotor scenario menu" width="100%">
</p>

**Inside a scenario** — live FPV flight view, tactical radar, and the
attack console side by side:

<p align="center">
  <img src="docs/screenshots/cyber-range-console.png" alt="Rogue Rotor live scenario console" width="100%">
</p>

## Features

- **8 scenarios, 4 attack categories, 2 difficulty tracks each:**
  MAVLink exploitation, GPS spoofing, WiFi link takeover, telemetry
  replay, and firmware tampering.
- **A real-time flight simulation, not a static diagram.** The aircraft
  flies continuously — heading, speed, altitude, and battery all evolve
  live — independent of whether you're actively typing a command.
- **An FPV-style chase-camera flight view** with a scrolling pseudo-3D
  ground plane, spinning rotors, banking turns, and a live geofence
  boundary line you can watch yourself cross.
- **Attacks land visually, in real time**: arming spins up the rotors, a
  hijacked command banks the aircraft onto a new heading, GPS spoofing
  peels a translucent "ghost" aircraft away from the real one, a cracked
  WPA2 passphrase flashes a banner, a tripped anomaly alarm shakes the
  screen red.
- **A tactical top-down radar map** with a flight trail and the same
  real-vs-believed position markers, for precise geofence/position
  reading.
- **A "Vulnerabilities Found" scoreboard** tracked across all 8 scenarios.
- **Progressive hints**, not full solutions — and a one-click reset per
  scenario.
- **One container, one command.** No accounts, no cloud dependency, fully
  offline-capable once built.

## Quick start

```bash
git clone https://github.com/<your-username>/rogue-rotor.git
cd rogue-rotor
docker compose up --build
```

Open **http://localhost:5000**. That's it.

To stop: `docker compose down`.

<details>
<summary>Running without Docker</summary>

```bash
pip install -r requirements.txt
python app.py
```

Then open http://localhost:5000 the same way.
</details>

## Scenarios

| Category | Beginner | Intermediate |
|---|---|---|
| **MAVLink Exploitation** | Open Skies — unauthenticated arm & takeover | Mission Injection — leaked session token + geofence-blind mission upload |
| **GPS Spoofing** | Ghost Location — unchecked GPS fix overwrite | Slow Drift — incremental spoofing under a jump-detection threshold |
| **WiFi Link Takeover** | Open Rogue AP — deauth + connect to an open network | Crack & Connect — deauth, handshake capture, dictionary crack |
| **Telemetry Replay** | Replay Blindfold — mask a real, ongoing altitude loss | *(reserved for a future intermediate scenario — PRs welcome)* |
| **Firmware Tampering** | *(reserved)* | Unsigned Update Backdoor — flash unsigned firmware, bypass the geofence |

Each scenario ships with a briefing, an explicit objective, progressive
hints, and its own win condition — no guessing what "success" means.

## How it works

Everything is a self-contained simulation running in a single Python
process:

- `scenarios.py` — the scenario catalogue, the real-time flight-physics
  tick, and the command-handling/win-condition logic for each scenario.
- `app.py` — a small Flask app: serves the dashboard, tracks per-browser-
  session state, and exposes the scenario API the frontend polls.
- `static/app.js` + `static/style.css` + `templates/index.html` — the
  dashboard: scenario menu, FPV flight canvas, tactical radar, attack
  console.

State lives in memory per browser session (a signed cookie, no database)
— nothing persists to disk, and restarting the container wipes all
progress, so every learner gets an isolated, resettable sandbox.

## Classroom use

1. Start with the beginner track (no-auth targets) to build intuition for
   *why* authentication, input validation, and signed updates matter.
2. Move to the intermediate track, which chains 2–4 real steps (sniff →
   authenticate → exploit; deauth → capture → crack → connect) — closer
   to how a real assessment plays out.
3. Use the hint button sparingly — one new hint per click, never the full
   solution.
4. Pair each scenario with a short discussion of the real-world
   mitigation (MAVLink signing, GPS cross-checks/RAIM, WPA2/3 with strong
   passphrases, signed firmware). The range shows the vulnerability; the
   learning goal is the fix.

A full, verified [Solutions Guide](docs/SOLUTIONS.md) is included for
instructors and for students who get stuck — it contains spoilers for
every scenario, so consider how/when you share it with your class.

## Roadmap

- [ ] Real-protocol mode: a real ArduPilot SITL target behind a custom
      vulnerability proxy, attacked with real tools (MAVProxy, pymavlink)
      instead of the built-in console — prototyped, not yet merged, due
      to the added multi-container/networking complexity.
      Reachable over SSH from your own machine or a bundled attacker box.
- [ ] Additional scenarios per category (see the reserved slots in the
      table above — contributions welcome).
- [ ] Optional persistent leaderboard for classroom/CTF-style use.
- [ ] Localization for scenario briefings/hints.

Have an idea or want to tackle one of these? Open an issue before
starting a big PR so we can align on approach.

## Contributing

Contributions are welcome — see [CONTRIBUTING.md](CONTRIBUTING.md) for
how to add a new scenario, the dev setup, and PR expectations.

## Ethics & safety

Rogue Rotor is a simulation. It does not transmit RF, does not control
real drone hardware, and is not a substitute for authorized penetration
testing tools. The attack *logic* mirrors real vulnerability classes (no
auth, replay, spoofing, unsigned updates) so the concepts transfer to
real assessments — but nothing in this repo should be pointed at
equipment or networks you don't own or have explicit authorization to
test. Contributions that add real-world attack capability against
non-simulated targets will not be accepted.

## License

[MIT](LICENSE) — see the LICENSE file for details.
