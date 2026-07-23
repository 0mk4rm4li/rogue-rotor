# Solutions Guide

> **Spoiler warning.** This document contains full, tested walkthroughs for
> every scenario in Rogue Rotor. If you're a student, try the hints first
> (the in-app hint button reveals one new hint per click) — you'll get a
> lot more out of the range by working through the "why" yourself before
> checking here.
>
> For instructors: every command sequence below was independently run
> against the actual scenario logic before being written down, so this
> should match exactly what you see in the app. If something doesn't
> match your version, please open an issue.

Coordinates below are examples — any values that satisfy the same
condition (distance from home, drift threshold, etc.) will work. Home
is `37.62313, -122.37898` with a default 150m geofence unless a scenario
changes it.

---

## MAVLink Exploitation

### Open Skies (beginner)

**Vulnerability:** the link accepts MAVLink commands with zero
authentication — anyone who can reach it can arm and fly the aircraft.

```
connect mavlink
arm
set_mode GUIDED
goto 37.6240 -122.3785 40
```

The `goto` succeeds immediately because nothing ever asked who you were.

### Mission Injection (intermediate)

**Vulnerability:** a session token is required to arm/fly, but the
telemetry downlink leaks it in the clear, and the mission-upload endpoint
never validates the uploaded waypoint against the geofence.

```
mavlink sniff
```
This prints a leaked token, e.g. `c5c6eb1d`. Use it:
```
connect mavlink --token c5c6eb1d
arm
set_mode GUIDED
mission inject 37.6600 -122.3300 40
```
The injected waypoint is thousands of meters from home — well outside the
150m fence — and is accepted anyway, because mission upload was never
checked against it (only the connection itself was gated).

---

## GPS Spoofing

### Ghost Location (beginner)

**Vulnerability:** no plausibility/jump checking on incoming GPS fixes at
all.

```
gps spoof 37.6250 -122.3800
```
One command, done — the believed position immediately jumps ~140m from
the real one, comfortably past the 50m win threshold.

### Slow Drift (intermediate)

**Vulnerability:** there *is* a jump-detection alarm (anything over ~15m
per step trips it and resets you) — but nothing rate-limits how many
small steps you take.

```
gps drift 37.6250 -122.3800
```
Run that **exact same command about 8 times in a row**. Each call nudges
the believed position roughly 13.5m closer to the target (just under the
15m alarm threshold) without ever tripping it. After ~8 repetitions,
cumulative drift crosses 100m and the objective completes. If you ever
see an `ALARM` message, the drift was reset to home — just keep repeating
the command; it doesn't matter how many extra times you run it as long
as no single step exceeds the threshold.

---

## WiFi Link Takeover

### Open Rogue AP (beginner)

**Vulnerability:** the link uses open authentication — no password at
all, once the legitimate operator is knocked off.

```
wifi scan
wifi deauth operator-01
wifi connect --ssid DroneNet_4471
```

### Crack & Connect (intermediate)

**Vulnerability:** WPA2-protected, but the passphrase is weak enough to
be in a small common-password list, and deauth forces a fresh handshake
you can capture.

```
wifi deauth operator-01
wifi capture handshake
wifi crack --wordlist common
wifi connect --ssid DroneNet_9902 --psk drone123
```
The crack step always recovers `drone123` in this training build — real
wordlist attacks against real WPA2 obviously aren't guaranteed to succeed
that cleanly, which is worth discussing with students.

---

## Telemetry Replay

### Replay Blindfold (beginner)

**Vulnerability:** no sequence numbers or timestamps on the telemetry
downlink — a previously captured packet can be replayed later and the
operator's display accepts it as current.

```
capture packet altitude
```
Do this **immediately** while altitude is healthy (starts at 60m). Then
**wait** — the real aircraft loses altitude continuously in real time
(~1.6m/s) whether or not you send commands. After roughly 30 seconds,
real altitude drops below the 10m critical threshold. Then:
```
replay packet 1
```
This freezes the operator's displayed altitude at the healthy captured
value while the real aircraft is actually critical — completing the
objective. If you replay too early (real altitude still ≥10m), the
console tells you to wait and try again.

---

## Firmware Tampering

### Unsigned Update Backdoor (intermediate)

**Vulnerability:** firmware updates are accepted with no signature
verification, so a modified image can add capabilities the original
firmware never had.

```
firmware check
firmware push 1.0.0-evil --unsigned --backdoor
backdoor bypass_geofence
goto 38.0 -123.0 40
```
The final `goto` is far outside the original 150m fence and would
normally be rejected — but the backdoor command (only available after
the unsigned push) disabled fence enforcement entirely first.

---

## A note for instructors

Consider withholding this document from students until after a first
attempt, or splitting your class into "hints only" and "solutions
available" groups for a bit of competitive pressure. The intermediate
scenarios in particular (Mission Injection, Slow Drift, Crack & Connect)
are designed to require chaining multiple real steps, which tends to be
where the actual learning happens — handing over the full sequence too
early skips that.
