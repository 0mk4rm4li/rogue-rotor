import os
import uuid
import threading

from flask import Flask, jsonify, request, render_template, session

import scenarios

app = Flask(__name__)
app.secret_key = os.environ.get("SECRET_KEY", "drone-range-training-secret")

# session_id -> { scenario_id -> state dict }
STORE = {}
LOCK = threading.Lock()


def get_session_id():
    if "sid" not in session:
        session["sid"] = uuid.uuid4().hex
    return session["sid"]


def get_state(scenario_id, reset=False):
    sid = get_session_id()
    with LOCK:
        bucket = STORE.setdefault(sid, {})
        if reset or scenario_id not in bucket:
            bucket[scenario_id] = scenarios.new_state(scenario_id)
        return bucket[scenario_id]


@app.route("/")
def index():
    return render_template("index.html")


@app.route("/api/scenarios")
def api_scenarios():
    result = []
    for sid, cfg in scenarios.SCENARIOS.items():
        result.append({
            "id": sid,
            "title": cfg["title"],
            "category": cfg["category"],
            "category_label": cfg["category_label"],
            "difficulty": cfg["difficulty"],
            "briefing": cfg["briefing"],
            "objective": cfg["objective"],
            "commands": cfg["commands"],
        })
    return jsonify(result)


@app.route("/api/vulnerabilities")
def api_vulnerabilities():
    sid = get_session_id()
    with LOCK:
        bucket = STORE.get(sid, {})
        found = sorted(k for k, v in bucket.items() if v.get("complete"))
    return jsonify({"found": found, "count": len(found), "total": len(scenarios.SCENARIOS)})


@app.route("/api/state/<scenario_id>")
def api_state(scenario_id):
    if scenario_id not in scenarios.SCENARIOS:
        return jsonify({"error": "unknown scenario"}), 404
    state = get_state(scenario_id)
    scenarios.tick(state)
    return jsonify(_public_state(state))


@app.route("/api/tick/<scenario_id>", methods=["POST"])
def api_tick(scenario_id):
    # Advance the real-time flight physics one step and return fresh state.
    # The browser polls this continuously so the aircraft is always flying,
    # even when the student isn't actively typing a command.
    if scenario_id not in scenarios.SCENARIOS:
        return jsonify({"error": "unknown scenario"}), 404
    state = get_state(scenario_id)
    scenarios.tick(state)
    return jsonify(_public_state(state))


@app.route("/api/reset/<scenario_id>", methods=["POST"])
def api_reset(scenario_id):
    if scenario_id not in scenarios.SCENARIOS:
        return jsonify({"error": "unknown scenario"}), 404
    state = get_state(scenario_id, reset=True)
    return jsonify(_public_state(state))


@app.route("/api/hint/<scenario_id>", methods=["POST"])
def api_hint(scenario_id):
    if scenario_id not in scenarios.SCENARIOS:
        return jsonify({"error": "unknown scenario"}), 404
    state = get_state(scenario_id)
    hint = scenarios.get_hint(state)
    return jsonify({"hint": hint})


@app.route("/api/command/<scenario_id>", methods=["POST"])
def api_command(scenario_id):
    if scenario_id not in scenarios.SCENARIOS:
        return jsonify({"error": "unknown scenario"}), 404
    state = get_state(scenario_id)
    cmd = (request.json or {}).get("cmd", "")
    out_lines, newly_complete = scenarios.handle_command(state, cmd)
    return jsonify({
        "output": out_lines,
        "newly_complete": newly_complete,
        "state": _public_state(state),
    })


def _public_state(state):
    # Strip internal-only bookkeeping fields before sending to the client.
    hide = {"log"}
    return {k: v for k, v in state.items() if k not in hide}


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=5000, debug=False)
