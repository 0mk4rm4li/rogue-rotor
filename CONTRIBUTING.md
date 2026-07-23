# Contributing to Rogue Rotor

Thanks for considering a contribution! This project is a training range, not
production security software, so the bar is "does it teach the concept
clearly and safely" rather than "is it production-hardened."

## Ways to contribute

- **New scenarios** — the most valuable contribution. See "Adding a
  scenario" below.
- **Bug fixes** — physics glitches, UI issues, incorrect scenario logic.
- **Documentation** — clearer briefings/hints, classroom-use notes,
  translations.
- **New attack categories** — e.g. a scenario category we don't cover yet.

## Adding a scenario

All scenario logic lives in `scenarios.py`:

1. Add an entry to the `SCENARIOS` dict with `title`, `category`,
   `category_label`, `difficulty`, `briefing`, `objective`, `hints`, and
   `commands`.
2. Extend `new_state()` with any scenario-specific fields it needs.
3. Add a `_handle_<scenario_id>()` function implementing the command logic
   and setting `state["complete"] = True` when the objective is met.
4. Add it to the `dispatch` dict inside `handle_command()`.

Keep new scenarios in the same spirit as the existing ones: they simulate
the *logic* of a real attack (auth bypass, spoofing, replay, etc.) without
requiring real hardware, real RF, or anything that could cause real harm
if misused.

## Development setup

```bash
git clone https://github.com/<your-username>/rogue-rotor.git
cd rogue-rotor
pip install -r requirements.txt
python app.py
```

Then open http://localhost:5000. No Docker required for day-to-day
scenario development.

## Before opening a PR

- Run `python -m py_compile app.py scenarios.py` and make sure your
  browser JS has no console errors.
- Test the full flow for any scenario you touched: menu → briefing →
  attack console → objective completion → reset.
- Keep PRs focused — one scenario or one fix per PR is easiest to review.

## Code of conduct

Be respectful, assume good faith, and keep discussion focused on the
project. This is an educational security tool; contributions that add
real-world attack capability against non-simulated targets (real exploit
code, real credential lists, etc.) will not be accepted.
