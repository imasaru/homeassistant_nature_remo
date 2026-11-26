# Nature Remo custom integration (this fork)

## Layout
- `custom_components/nature_remo/` — Home Assistant integration
  - `api.py` cloud client (`NatureRemoAPI`, `async_get_user`)
  - `local_api.py` LAN IR client
  - `coordinator.py` cloud poller
  - `entity.py` shared `device_info` + coordinator availability
  - `climate.py`, `light.py`, `sensor.py`, `remote.py`, `switch.py` platforms
  - `ir/fujitsu_arrff2j.py` local Fujitsu encoder
  - `quality_scale.yaml` and `docs/QUALITY_SCALE.md` — rule status
- `tests/` — pytest with `pytest-homeassistant-custom-component`

## Tests
From the repo root, with the project venv:

```
python -m pytest
python -m pytest tests/test_climate.py tests/test_api.py tests/test_local_api.py
python -m pytest --cov=custom_components.nature_remo --cov-report=term-missing
mypy custom_components/nature_remo
```

No network, no live IR, no install on a running Home Assistant.

## Conventions
- Do not set `_attr_has_entity_name` or change friendly names / entity unique ids without an explicit OK.
- Do not merge to main, push to GitHub, or install on live Home Assistant from this work.
- Commits are authored as `ai-agent <ai-agent@muir.jp>`.
