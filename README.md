# Age of the Stars — v0.98.6 production picker

On **Choose production**, each column fits up to ten building or ship cards per
page. Click **Queue** once or double-click a card to add one order. Right-click
a card to inspect the building or ship. Ship roles and combat stats appear in
that inspection window.

## Install

Extract this update into your **v0.98.5** repository, in the folder containing
`main.py`. Replace the included files and restart the game.

## Validation

Run the production controls and layout tests from the repository root.

```bash
python -m pytest -q tests/test_production_info.py tests/test_production_queue.py tests/test_surface_construction.py tests/test_designer.py::DesignerUITests
```

## Commit commands

From the repository root after extracting the update, run

```bash
git status
git add README.md orion/__init__.py orion/app.py orion/planet_view.py tests/test_designer.py tests/test_production_info.py
git diff --cached --stat
git commit -m "Compact production cards and add double-click queueing (v0.98.6)"
git push
```
