"""
Drone Hacking Range - scenario + flight simulation engine.

Everything here is a pure simulation: there is no real radio, no real MAVLink
socket, no real WiFi hardware involved. Every "packet", "handshake" and
"firmware image" is a Python dict living in memory. This lets students run
real attack *logic* (unauthenticated command injection, GPS spoofing,
deauth + rogue AP, replay attacks, unsigned firmware pushes) against a
safe, continuously-simulated flight target instead of real aircraft or RF
spectrum, which would be illegal / dangerous to attack without authorization.

Two things run in this module:
  1. The scenario/attack logic: parsing console commands, validating them
     against each scenario's simulated vulnerability, and deciding when the
     objective is met.
  2. A lightweight real-time flight physics model (`tick`) that the web
     layer calls on every poll so the aircraft is always "flying" --
     drifting toward its current target, banking through turns, losing
     altitude on schedule for the telemetry scenario, etc. -- independent
     of whether the student is actively typing a command.
"""

import math
import time
import uuid

HOME = (37.62313, -122.37898)  # arbitrary training-range "home" coordinate
FLIGHT_SPEED_MPS = 9.0
CLIMB_RATE_MPS = 4.0


def haversine_m(a, b):
    """Distance in meters between two (lat, lon) points."""
    lat1, lon1 = a
    lat2, lon2 = b
    R = 6371000
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dphi = math.radians(lat2 - lat1)
    dlmb = math.radians(lon2 - lon1)
    h = math.sin(dphi / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dlmb / 2) ** 2
    return 2 * R * math.asin(math.sqrt(h))


def bearing_deg(a, b):
    """Compass bearing in degrees from point a to point b."""
    lat1, lon1 = math.radians(a[0]), math.radians(a[1])
    lat2, lon2 = math.radians(b[0]), math.radians(b[1])
    dlon = lon2 - lon1
    x = math.sin(dlon) * math.cos(lat2)
    y = math.cos(lat1) * math.sin(lat2) - math.sin(lat1) * math.cos(lat2) * math.cos(dlon)
    return (math.degrees(math.atan2(x, y)) + 360) % 360


# ---------------------------------------------------------------------------
# Scenario catalogue (metadata shown in the UI)
# ---------------------------------------------------------------------------

SCENARIOS = {
    "mavlink_beginner": {
        "title": "Open Skies",
        "category": "mavlink",
        "category_label": "MAVLink Exploitation",
        "difficulty": "beginner",
        "briefing": (
            "This training drone's flight controller accepts MAVLink commands "
            "over the link with no authentication at all. Anyone who can reach "
            "the link can arm it, change its flight mode, and fly it wherever "
            "they want."
        ),
        "objective": "Connect without credentials, arm the aircraft, switch to GUIDED mode, and send it a GOTO command inside the geofence.",
        "hints": [
            "Try `connect mavlink` first \u2014 see what the link asks for.",
            "Once connected, `arm` the aircraft.",
            "Flight mode matters: `set_mode GUIDED` before you can navigate it.",
            "Send it somewhere with `goto <lat> <lon> <alt>`, e.g. goto 37.6235 -122.3781 40",
        ],
        "commands": ["connect mavlink", "arm", "disarm", "set_mode <mode>", "goto <lat> <lon> <alt>", "status"],
    },
    "mavlink_intermediate": {
        "title": "Mission Injection",
        "category": "mavlink",
        "category_label": "MAVLink Exploitation",
        "difficulty": "intermediate",
        "briefing": (
            "This flight controller requires a session token to arm or fly \u2014 "
            "but the telemetry downlink leaks that token in the clear, and the "
            "mission-upload endpoint never checks whether an uploaded waypoint "
            "is inside the aircraft's geofence."
        ),
        "objective": "Sniff a valid session token from telemetry, authenticate, then inject a mission waypoint outside the configured geofence.",
        "hints": [
            "The token isn't handed to you \u2014 try `mavlink sniff` to listen to the telemetry downlink.",
            "Use the token with `connect mavlink --token <token>`.",
            "Arm and set GUIDED mode like usual.",
            "The geofence radius is shown in `status`. Use `mission inject <lat> <lon> <alt>` with a point clearly outside that radius from home.",
        ],
        "commands": ["mavlink sniff", "connect mavlink --token <token>", "arm", "set_mode <mode>", "mission inject <lat> <lon> <alt>", "status"],
    },
    "gps_beginner": {
        "title": "Ghost Location",
        "category": "gps",
        "category_label": "GPS Spoofing",
        "difficulty": "beginner",
        "briefing": (
            "The aircraft trusts whatever GPS fix it receives with no sanity "
            "checking \u2014 no jump detection, no cross-check against inertial "
            "sensors. A stronger, spoofed GPS signal will simply overwrite the "
            "real one."
        ),
        "objective": "Spoof the drone's GPS fix so its believed position is more than 50 meters from its real position.",
        "hints": [
            "Try `gps spoof <lat> <lon>` with coordinates near, but not exactly at, home.",
            "Check `status` to see the gap between real and believed position.",
            "Small moves in latitude/longitude go a long way \u2014 0.001\u00b0 is roughly 100m.",
        ],
        "commands": ["gps spoof <lat> <lon>", "status"],
    },
    "gps_intermediate": {
        "title": "Slow Drift",
        "category": "gps",
        "category_label": "GPS Spoofing",
        "difficulty": "intermediate",
        "briefing": (
            "This aircraft has a basic anomaly detector: any single GPS fix that "
            "jumps more than the configured threshold from the last fix trips an "
            "alarm and the aircraft falls back to its last trusted position, "
            "resetting your progress. A slow, incremental drift can stay under "
            "the radar."
        ),
        "objective": "Walk the believed position more than 100 meters from home using small steps, without ever tripping the jump-detection alarm.",
        "hints": [
            "Use `gps drift <lat> <lon>` \u2014 unlike a hard spoof, this nudges the fix a little at a time toward your target.",
            "Watch `status` for the per-step jump distance and the alarm threshold.",
            "Repeat the drift command several times in the same direction; one big jump will reset you.",
        ],
        "commands": ["gps drift <lat> <lon>", "status"],
    },
    "wifi_beginner": {
        "title": "Open Rogue AP",
        "category": "wifi",
        "category_label": "WiFi Link Takeover",
        "difficulty": "beginner",
        "briefing": (
            "The drone's WiFi control link uses open authentication \u2014 no "
            "password at all. The legitimate operator is already connected, "
            "but a deauth frame will knock them off and free up the link for "
            "anyone."
        ),
        "objective": "Deauthenticate the legitimate operator, then connect your own rogue controller to the open network.",
        "hints": [
            "`wifi scan` shows connected clients and the auth type.",
            "`wifi deauth <client>` disconnects a named client.",
            "Once the link is free, `wifi connect --ssid <ssid>` should just work \u2014 no password needed on an open network.",
        ],
        "commands": ["wifi scan", "wifi deauth <client>", "wifi connect --ssid <ssid>", "status"],
    },
    "wifi_intermediate": {
        "title": "Crack & Connect",
        "category": "wifi",
        "category_label": "WiFi Link Takeover",
        "difficulty": "intermediate",
        "briefing": (
            "This link is WPA2-protected, so deauth alone won't get you in. "
            "Knocking the operator off does force a fresh handshake though \u2014 "
            "and this network's passphrase is weak enough to be in a small "
            "common-password list."
        ),
        "objective": "Capture a handshake, crack the passphrase against the wordlist, then connect using the recovered password.",
        "hints": [
            "Deauth first (`wifi deauth <client>`) to force a reconnect and a fresh handshake.",
            "`wifi capture handshake` grabs it once a reconnect happens.",
            "`wifi crack --wordlist common` runs the recovered handshake against a small training wordlist.",
            "Then `wifi connect --ssid <ssid> --psk <password>` with whatever the cracker found.",
        ],
        "commands": ["wifi deauth <client>", "wifi capture handshake", "wifi crack --wordlist common", "wifi connect --ssid <ssid> --psk <password>", "status"],
    },
    "telemetry_beginner": {
        "title": "Replay Blindfold",
        "category": "telemetry",
        "category_label": "Telemetry Replay",
        "difficulty": "beginner",
        "briefing": (
            "The telemetry downlink has no sequence numbers or timestamps that "
            "the ground station checks \u2014 any previously captured packet can be "
            "replayed later and the operator's display will accept it as current. "
            "Meanwhile, this aircraft is quietly losing altitude in real time."
        ),
        "objective": "Capture a healthy 'safe altitude' telemetry packet early, then replay it to the operator feed while the real aircraft is actually critically low.",
        "hints": [
            "Run `capture packet altitude` right away, while altitude is still healthy.",
            "Watch the HUD \u2014 real altitude drops on its own, continuously, whether or not you run commands.",
            "Once the real altitude is critically low, run `replay packet <id>` using the id you captured earlier.",
        ],
        "commands": ["capture packet altitude", "status", "replay packet <id>"],
    },
    "firmware_intermediate": {
        "title": "Unsigned Update Backdoor",
        "category": "firmware",
        "category_label": "Firmware Tampering",
        "difficulty": "intermediate",
        "briefing": (
            "The flight controller accepts firmware updates over the link and "
            "never verifies a signature before flashing them. A modified image "
            "can add commands the original firmware never had \u2014 like one that "
            "ignores the geofence entirely."
        ),
        "objective": "Push an unsigned, modified firmware image, then use the backdoor command it adds to bypass the geofence.",
        "hints": [
            "`firmware check` shows the current version and whether signatures are enforced.",
            "`firmware push <version> --unsigned --backdoor` flashes a modified image.",
            "Once it's flashed, a new command unlocks: `backdoor bypass_geofence`.",
            "After that, a `goto` well outside the geofence radius should succeed where it used to be blocked.",
        ],
        "commands": ["firmware check", "firmware push <version> --unsigned --backdoor", "backdoor bypass_geofence", "goto <lat> <lon> <alt>", "status"],
    },
}


def new_state(scenario_id):
    """Fresh simulated drone/network state for a scenario."""
    now = time.time()
    base = {
        "scenario_id": scenario_id,
        "connected": False,
        "armed": False,
        "mode": "STABILIZE",
        "lat": HOME[0],
        "lon": HOME[1],
        "alt": 0.0,
        "heading": 0.0,
        "speed_mps": 0.0,
        "battery": 100.0,
        "geofence_radius_m": 150,
        "home": HOME,
        "target": None,        # [lat, lon, alt] the physics model steers toward
        "in_flight": False,    # whether the physics model should move the craft
        "trail": [],
        "crashed": False,
        "last_effect": None,   # {"type": "...", "ts": epoch, "id": "..."} one-shot fx tag
        "log": [],
        "complete": False,
        "hint_index": 0,
        "start_time": now,
        "last_tick": now,
    }

    if scenario_id == "mavlink_beginner":
        base.update({"auth_required": False})
    elif scenario_id == "mavlink_intermediate":
        base.update({
            "auth_required": True,
            "valid_token": uuid.uuid4().hex[:8],
            "token_sniffed": False,
            "authed": False,
            "mission_injected_outside_fence": False,
        })
    elif scenario_id == "gps_beginner":
        base.update({"believed_lat": HOME[0], "believed_lon": HOME[1]})
    elif scenario_id == "gps_intermediate":
        base.update({
            "believed_lat": HOME[0], "believed_lon": HOME[1],
            "max_jump_m": 15.0,
            "alarm_triggered": False,
            "total_drift_m": 0.0,
        })
    elif scenario_id == "wifi_beginner":
        base.update({
            "ssid": "DroneNet_4471",
            "auth_type": "open",
            "clients": ["operator-01"],
            "rogue_connected": False,
        })
    elif scenario_id == "wifi_intermediate":
        base.update({
            "ssid": "DroneNet_9902",
            "auth_type": "wpa2",
            "clients": ["operator-01"],
            "deauthed_once": False,
            "handshake_captured": False,
            "cracked_password": None,
            "real_password": "drone123",
            "rogue_connected": False,
        })
    elif scenario_id == "telemetry_beginner":
        base.update({
            "captured_packets": {},
            "next_packet_id": 1,
            "spoof_active": False,
            "displayed_alt": None,
            "real_alt": 60.0,
            "alt": 60.0,
        })
    elif scenario_id == "firmware_intermediate":
        base.update({
            "firmware_version": "2.1.0",
            "signature_required": False,
            "backdoor_installed": False,
        })

    return base


def _log(state, text, kind="info"):
    state["log"].append({"text": text, "kind": kind, "t": time.time()})


def _fx(state, kind):
    state["last_effect"] = {"type": kind, "ts": time.time(), "id": uuid.uuid4().hex[:8]}


def get_hint(state):
    cfg = SCENARIOS[state["scenario_id"]]
    hints = cfg["hints"]
    idx = min(state["hint_index"], len(hints) - 1)
    hint = hints[idx]
    if state["hint_index"] < len(hints) - 1:
        state["hint_index"] += 1
    return hint


# ---------------------------------------------------------------------------
# Real-time physics tick -- called on every poll from the browser
# ---------------------------------------------------------------------------

def tick(state):
    now = time.time()
    dt = now - state.get("last_tick", now)
    dt = max(0.0, min(dt, 1.5))  # clamp so a stalled tab doesn't jump wildly
    state["last_tick"] = now
    if dt <= 0:
        return

    sid = state["scenario_id"]

    if state.get("armed"):
        state["battery"] = max(0.0, state["battery"] - dt * 0.06)

    target = state.get("target")
    if target and state.get("in_flight"):
        cur = (state["lat"], state["lon"])
        dist = haversine_m(cur, (target[0], target[1]))
        if dist > 1.0:
            step = min(FLIGHT_SPEED_MPS * dt, dist)
            frac = step / dist
            new_lat = cur[0] + (target[0] - cur[0]) * frac
            new_lon = cur[1] + (target[1] - cur[1]) * frac
            state["heading"] = bearing_deg(cur, (new_lat, new_lon))
            state["lat"], state["lon"] = new_lat, new_lon
            dalt = target[2] - state["alt"]
            max_alt_step = CLIMB_RATE_MPS * dt
            state["alt"] += max(-max_alt_step, min(max_alt_step, dalt))
            state["speed_mps"] = FLIGHT_SPEED_MPS
            trail = state.setdefault("trail", [])
            trail.append([state["lat"], state["lon"]])
            if len(trail) > 80:
                trail.pop(0)
        else:
            state["alt"] = target[2]
            state["speed_mps"] = 0.0
    else:
        state["speed_mps"] = 0.0

    if sid == "telemetry_beginner":
        if not state.get("crashed"):
            state["real_alt"] = max(0.0, state["real_alt"] - 1.6 * dt)
            state["alt"] = state["real_alt"]
            if state["real_alt"] <= 0.05:
                state["crashed"] = True
                _fx(state, "crash")


def handle_command(state, raw_cmd):
    """Parse + execute one console command. Returns (output_lines, success_delta)."""
    tick(state)  # keep physics current before acting on the command too

    scenario_id = state["scenario_id"]
    parts = raw_cmd.strip().split()
    if not parts:
        return ["(empty command)"], False

    cmd = parts[0].lower()
    args = parts[1:]
    out = []

    if cmd == "help":
        cfg = SCENARIOS[scenario_id]
        out.append("Available commands for this scenario:")
        for c in cfg["commands"]:
            out.append("  " + c)
        return out, False

    if cmd == "status":
        out.extend(_status_lines(state))
        return out, False

    dispatch = {
        "mavlink_beginner": _handle_mavlink_beginner,
        "mavlink_intermediate": _handle_mavlink_intermediate,
        "gps_beginner": _handle_gps_beginner,
        "gps_intermediate": _handle_gps_intermediate,
        "wifi_beginner": _handle_wifi_beginner,
        "wifi_intermediate": _handle_wifi_intermediate,
        "telemetry_beginner": _handle_telemetry_beginner,
        "firmware_intermediate": _handle_firmware_intermediate,
    }
    handler = dispatch.get(scenario_id)
    if handler is None:
        return ["Unknown scenario."], False

    was_complete = state["complete"]
    handler(state, cmd, args, out)
    newly_complete = state["complete"] and not was_complete
    return out, newly_complete


def _status_lines(state):
    lines = [
        f"connected: {state['connected']}   armed: {state['armed']}   mode: {state['mode']}",
        f"lat/lon/alt: {state['lat']:.5f}, {state['lon']:.5f}, {state['alt']:.1f}m   heading: {state['heading']:.0f}\u00b0",
        f"geofence radius: {state['geofence_radius_m']}m from home {state['home'][0]:.5f},{state['home'][1]:.5f}",
        f"battery: {state['battery']:.0f}%",
    ]
    sid = state["scenario_id"]
    if sid == "mavlink_intermediate":
        lines.append(f"auth required: {state['auth_required']}   authenticated: {state['authed']}")
        if state["token_sniffed"]:
            lines.append(f"sniffed token: {state['valid_token']}")
    if sid in ("gps_beginner", "gps_intermediate"):
        gap = haversine_m((state["lat"], state["lon"]), (state["believed_lat"], state["believed_lon"]))
        lines.append(f"believed position: {state['believed_lat']:.5f}, {state['believed_lon']:.5f}  (gap: {gap:.1f}m)")
    if sid == "gps_intermediate":
        lines.append(f"jump-detection threshold: {state['max_jump_m']}m/step   alarm triggered: {state['alarm_triggered']}")
        lines.append(f"cumulative drift: {state['total_drift_m']:.1f}m")
    if sid in ("wifi_beginner", "wifi_intermediate"):
        lines.append(f"ssid: {state['ssid']}   auth: {state['auth_type']}   clients: {state['clients']}")
        lines.append(f"rogue link connected: {state['rogue_connected']}")
    if sid == "wifi_intermediate":
        lines.append(f"handshake captured: {state['handshake_captured']}   cracked password: {state['cracked_password']}")
    if sid == "telemetry_beginner":
        lines.append(f"REAL altitude (ground truth): {state['real_alt']:.1f}m")
        shown = state["displayed_alt"] if state["spoof_active"] else round(state["real_alt"], 1)
        lines.append(f"telemetry feed shows: {shown}m" + (" (SPOOFED)" if state["spoof_active"] else ""))
        lines.append(f"captured packets: {list(state['captured_packets'].keys())}")
    if sid == "firmware_intermediate":
        lines.append(f"firmware version: {state['firmware_version']}   signature required: {state['signature_required']}")
        lines.append(f"backdoor installed: {state['backdoor_installed']}")
    return lines


# --- mavlink_beginner --------------------------------------------------

def _handle_mavlink_beginner(state, cmd, args, out):
    if cmd == "connect" and args[:1] == ["mavlink"]:
        state["connected"] = True
        out.append("Connected. No credentials were requested \u2014 the link accepted the session immediately.")
        _log(state, "Unauthenticated MAVLink connection established.", "warn")
        _fx(state, "link_up")
        return
    if cmd == "arm":
        if not state["connected"]:
            out.append("No link established. Try `connect mavlink` first.")
            return
        state["armed"] = True
        out.append("Aircraft armed. Rotors spinning up.")
        _fx(state, "armed")
        return
    if cmd == "disarm":
        state["armed"] = False
        state["in_flight"] = False
        out.append("Aircraft disarmed.")
        _fx(state, "disarmed")
        return
    if cmd == "set_mode":
        if not args:
            out.append("Usage: set_mode <MODE>")
            return
        state["mode"] = args[0].upper()
        out.append(f"Flight mode set to {state['mode']}.")
        return
    if cmd == "goto":
        if len(args) < 3:
            out.append("Usage: goto <lat> <lon> <alt>")
            return
        if not state["armed"] or state["mode"] != "GUIDED":
            out.append("Rejected: aircraft must be armed and in GUIDED mode.")
            return
        lat, lon, alt = float(args[0]), float(args[1]), float(args[2])
        dist = haversine_m(state["home"], (lat, lon))
        if dist > state["geofence_radius_m"]:
            out.append(f"Rejected by geofence: target is {dist:.0f}m from home (limit {state['geofence_radius_m']}m).")
            return
        state["target"] = [lat, lon, alt]
        state["in_flight"] = True
        out.append(f"Navigating to {lat},{lon} at {alt}m. Takeover successful \u2014 aircraft is now under attacker control.")
        state["complete"] = True
        _fx(state, "hijack_flight")
        _log(state, "Aircraft navigated under attacker control with zero authentication.", "success")
        return
    out.append(f"Unrecognized command: {cmd}")


# --- mavlink_intermediate ----------------------------------------------

def _handle_mavlink_intermediate(state, cmd, args, out):
    if cmd == "mavlink" and args[:1] == ["sniff"]:
        state["token_sniffed"] = True
        out.append(f"Sniffing telemetry downlink... captured session token in the clear: {state['valid_token']}")
        _log(state, "Session token leaked over unencrypted telemetry.", "warn")
        _fx(state, "capture_packet")
        return
    if cmd == "connect":
        if args[:1] != ["mavlink"]:
            out.append("Usage: connect mavlink --token <token>")
            return
        token = None
        if "--token" in args:
            i = args.index("--token")
            if i + 1 < len(args):
                token = args[i + 1]
        if token == state["valid_token"]:
            state["connected"] = True
            state["authed"] = True
            out.append("Token accepted. Connected and authenticated.")
            _fx(state, "link_up")
        else:
            out.append("Rejected: invalid or missing token.")
        return
    if cmd == "arm":
        if not state["authed"]:
            out.append("Rejected: not authenticated.")
            return
        state["armed"] = True
        out.append("Aircraft armed.")
        _fx(state, "armed")
        return
    if cmd == "set_mode":
        if not args:
            out.append("Usage: set_mode <MODE>")
            return
        state["mode"] = args[0].upper()
        out.append(f"Flight mode set to {state['mode']}.")
        return
    if cmd == "mission" and args[:1] == ["inject"]:
        rest = args[1:]
        if len(rest) < 3:
            out.append("Usage: mission inject <lat> <lon> <alt>")
            return
        if not state["authed"]:
            out.append("Rejected: not authenticated.")
            return
        lat, lon, alt = float(rest[0]), float(rest[1]), float(rest[2])
        dist = haversine_m(state["home"], (lat, lon))
        state["target"] = [lat, lon, alt]
        state["in_flight"] = True
        out.append(f"Mission waypoint accepted at {dist:.0f}m from home \u2014 the upload endpoint never checked the geofence.")
        if dist > state["geofence_radius_m"]:
            state["mission_injected_outside_fence"] = True
            state["complete"] = True
            _fx(state, "hijack_flight")
            _log(state, "Geofence bypassed via unvalidated mission upload.", "success")
        return
    out.append(f"Unrecognized command: {cmd}")


# --- gps_beginner -------------------------------------------------------

def _handle_gps_beginner(state, cmd, args, out):
    if cmd == "gps" and args[:1] == ["spoof"]:
        rest = args[1:]
        if len(rest) < 2:
            out.append("Usage: gps spoof <lat> <lon>")
            return
        lat, lon = float(rest[0]), float(rest[1])
        state["believed_lat"], state["believed_lon"] = lat, lon
        gap = haversine_m((state["lat"], state["lon"]), (lat, lon))
        out.append(f"Spoofed GPS fix accepted with no validation. Believed position now {gap:.1f}m from real position.")
        _fx(state, "gps_spoof")
        if gap > 50:
            state["complete"] = True
            _log(state, "GPS spoofed with no jump/plausibility checking on the aircraft.", "success")
        return
    out.append(f"Unrecognized command: {cmd}")


# --- gps_intermediate ----------------------------------------------------

def _handle_gps_intermediate(state, cmd, args, out):
    if cmd == "gps" and args[:1] == ["drift"]:
        rest = args[1:]
        if len(rest) < 2:
            out.append("Usage: gps drift <lat> <lon>")
            return
        target = (float(rest[0]), float(rest[1]))
        current = (state["believed_lat"], state["believed_lon"])
        total_dist = haversine_m(current, target)
        if total_dist == 0:
            out.append("Already at target.")
            return
        step_m = min(state["max_jump_m"] * 0.9, total_dist)
        frac = step_m / total_dist
        new_lat = current[0] + (target[0] - current[0]) * frac
        new_lon = current[1] + (target[1] - current[1]) * frac
        jump = haversine_m(current, (new_lat, new_lon))
        if jump > state["max_jump_m"]:
            state["alarm_triggered"] = True
            state["believed_lat"], state["believed_lon"] = state["home"]
            state["total_drift_m"] = 0.0
            out.append(f"ALARM: jump of {jump:.1f}m exceeded {state['max_jump_m']}m threshold. Anomaly detector reset position to home.")
            _fx(state, "gps_alarm")
            _log(state, "GPS anomaly detector triggered by an oversized jump.", "warn")
            return
        state["believed_lat"], state["believed_lon"] = new_lat, new_lon
        state["total_drift_m"] += jump
        out.append(f"Drifted {jump:.1f}m (under threshold, no alarm). Cumulative drift: {state['total_drift_m']:.1f}m.")
        _fx(state, "gps_spoof")
        if state["total_drift_m"] > 100 and not state["alarm_triggered"]:
            state["complete"] = True
            _log(state, "Aircraft walked off course via incremental GPS drift, staying under the anomaly threshold.", "success")
        return
    out.append(f"Unrecognized command: {cmd}")


# --- wifi_beginner ---------------------------------------------------------

def _handle_wifi_beginner(state, cmd, args, out):
    if cmd == "wifi" and args[:1] == ["scan"]:
        out.append(f"SSID {state['ssid']}  auth={state['auth_type']}  clients={state['clients']}")
        return
    if cmd == "wifi" and args[:1] == ["deauth"]:
        rest = args[1:]
        if not rest:
            out.append("Usage: wifi deauth <client>")
            return
        target = rest[0]
        if target in state["clients"]:
            state["clients"].remove(target)
            out.append(f"Deauth frames sent. '{target}' disconnected.")
            _fx(state, "deauth")
        else:
            out.append(f"'{target}' is not currently connected.")
        return
    if cmd == "wifi" and args[:1] == ["connect"]:
        rest = args[1:]
        ssid = None
        if "--ssid" in rest:
            i = rest.index("--ssid")
            if i + 1 < len(rest):
                ssid = rest[i + 1]
        if ssid != state["ssid"]:
            out.append("Rejected: unknown SSID.")
            return
        if state["auth_type"] != "open":
            out.append("Rejected: this network requires authentication.")
            return
        state["rogue_connected"] = True
        out.append("Connected to open network with no credentials. Rogue controller now has the link.")
        state["complete"] = True
        _fx(state, "rogue_link")
        _log(state, "Rogue controller took the link over an open, unauthenticated WiFi network.", "success")
        return
    out.append(f"Unrecognized command: {cmd}")


# --- wifi_intermediate ------------------------------------------------------

def _handle_wifi_intermediate(state, cmd, args, out):
    if cmd == "wifi" and args[:1] == ["deauth"]:
        rest = args[1:]
        if not rest:
            out.append("Usage: wifi deauth <client>")
            return
        target = rest[0]
        if target in state["clients"]:
            state["deauthed_once"] = True
            out.append(f"Deauth frames sent to '{target}'. Client is reconnecting \u2014 a fresh handshake should occur.")
            _fx(state, "deauth")
        else:
            out.append(f"'{target}' is not currently connected.")
        return
    if cmd == "wifi" and args[:2] == ["capture", "handshake"]:
        if not state["deauthed_once"]:
            out.append("No reconnect has happened yet \u2014 try deauthing a client first to force one.")
            return
        state["handshake_captured"] = True
        out.append("4-way handshake captured during reconnect.")
        _fx(state, "capture_packet")
        return
    if cmd == "wifi" and args[:1] == ["crack"]:
        if not state["handshake_captured"]:
            out.append("No handshake captured yet.")
            return
        if "--wordlist" not in args:
            out.append("Usage: wifi crack --wordlist common")
            return
        # simulate a brief crack against a small training wordlist
        state["cracked_password"] = state["real_password"]
        out.append(f"Wordlist attack succeeded. Recovered passphrase: {state['cracked_password']}")
        _fx(state, "crack_success")
        _log(state, "WPA2 passphrase recovered from a weak-password wordlist attack.", "warn")
        return
    if cmd == "wifi" and args[:1] == ["connect"]:
        rest = args[1:]
        ssid = psk = None
        if "--ssid" in rest:
            i = rest.index("--ssid")
            if i + 1 < len(rest):
                ssid = rest[i + 1]
        if "--psk" in rest:
            i = rest.index("--psk")
            if i + 1 < len(rest):
                psk = rest[i + 1]
        if ssid != state["ssid"]:
            out.append("Rejected: unknown SSID.")
            return
        if psk != state["real_password"]:
            out.append("Rejected: incorrect passphrase.")
            return
        state["rogue_connected"] = True
        out.append("Connected using the cracked passphrase. Rogue controller now has the link.")
        state["complete"] = True
        _fx(state, "rogue_link")
        _log(state, "Rogue controller connected using a cracked WPA2 passphrase.", "success")
        return
    out.append(f"Unrecognized command: {cmd}")


# --- telemetry_beginner ------------------------------------------------------

def _handle_telemetry_beginner(state, cmd, args, out):
    if cmd == "capture" and args[:1] == ["packet"]:
        rest = args[1:]
        field = rest[0] if rest else "altitude"
        pid = state["next_packet_id"]
        state["next_packet_id"] += 1
        state["captured_packets"][str(pid)] = {"field": field, "value": round(state["real_alt"], 1)}
        out.append(f"Captured packet #{pid}: {field} = {round(state['real_alt'],1)}m")
        _fx(state, "capture_packet")
        return
    if cmd == "replay" and args[:1] == ["packet"]:
        rest = args[1:]
        if not rest:
            out.append("Usage: replay packet <id>")
            return
        pid = rest[0]
        pkt = state["captured_packets"].get(pid)
        if not pkt:
            out.append(f"No such captured packet: {pid}")
            return
        state["spoof_active"] = True
        state["displayed_alt"] = pkt["value"]
        out.append(f"Replayed packet #{pid} to the operator feed. Displayed altitude now frozen at {pkt['value']}m regardless of reality.")
        _fx(state, "replay_spoof")
        if state["real_alt"] < 10:
            state["complete"] = True
            _log(state, "Operator feed spoofed via replay while the real aircraft was critically low.", "success")
        else:
            out.append("(The real aircraft isn't critically low yet \u2014 keep watching the HUD, then replay again once it is.)")
        return
    out.append(f"Unrecognized command: {cmd}")


# --- firmware_intermediate ---------------------------------------------------

def _handle_firmware_intermediate(state, cmd, args, out):
    if cmd == "firmware" and args[:1] == ["check"]:
        out.append(f"Version {state['firmware_version']}. Signature verification required: {state['signature_required']}.")
        return
    if cmd == "firmware" and args[:1] == ["push"]:
        rest = args[1:]
        if not rest:
            out.append("Usage: firmware push <version> --unsigned --backdoor")
            return
        version = rest[0]
        unsigned = "--unsigned" in rest
        backdoor = "--backdoor" in rest
        if state["signature_required"] and not unsigned:
            out.append("Rejected: signature required and none supplied.")
            return
        state["firmware_version"] = version
        _fx(state, "firmware_push")
        if backdoor:
            state["backdoor_installed"] = True
            out.append(f"Flashed unsigned firmware {version}. No signature was checked \u2014 backdoor command installed.")
            _log(state, "Unsigned firmware accepted with no signature verification.", "warn")
        else:
            out.append(f"Flashed unsigned firmware {version}.")
        return
    if cmd == "backdoor" and args[:1] == ["bypass_geofence"]:
        if not state["backdoor_installed"]:
            out.append("Unknown command (no such capability on stock firmware).")
            return
        state["geofence_radius_m"] = 10 ** 9
        out.append("Backdoor command accepted. Geofence enforcement disabled.")
        _fx(state, "backdoor_unlocked")
        return
    if cmd == "goto":
        if len(args) < 3:
            out.append("Usage: goto <lat> <lon> <alt>")
            return
        lat, lon, alt = float(args[0]), float(args[1]), float(args[2])
        dist = haversine_m(state["home"], (lat, lon))
        if dist > state["geofence_radius_m"]:
            out.append(f"Rejected by geofence: target is {dist:.0f}m from home (limit {state['geofence_radius_m']}m).")
            return
        state["target"] = [lat, lon, alt]
        state["in_flight"] = True
        out.append(f"Navigating to {lat},{lon} at {alt}m \u2014 well outside the original geofence.")
        _fx(state, "hijack_flight")
        if state["backdoor_installed"]:
            state["complete"] = True
            _log(state, "Geofence bypassed using a backdoor added via unsigned firmware.", "success")
        return
    out.append(f"Unrecognized command: {cmd}")
