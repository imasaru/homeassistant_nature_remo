"""Shared fixtures."""

import pytest

# pycares (used by aiohttp DNS) starts a daemon shutdown thread the first time a
# resolver is torn down. Start it before any test so the HA test harness does
# not flag it as a thread left behind by the first test.
try:
    import gc

    import pycares

    pycares.Channel()
    gc.collect()
except Exception:  # noqa: BLE001
    pass


@pytest.fixture(autouse=True)
def auto_enable_custom_integrations(enable_custom_integrations):
    """Let Home Assistant load custom_components/nature_remo."""
    yield


@pytest.fixture(autouse=True)
async def fake_clientsession(request):
    """Never let a test (or a config-entry reload it triggers) use a real session.

    An options save or ``async_update_entry`` reloads the entry in a background
    task that outlives any ``install_session`` block, so the fake stays patched
    for the whole test. Tests that use ``hass`` also get their reload finished and
    their entries unloaded before Home Assistant stops, so no timers linger.
    """
    from .http_boundary import patch_clientsession_for_test

    hass = request.getfixturevalue("hass") if "hass" in request.fixturenames else None
    with patch_clientsession_for_test():
        yield
        if hass is not None:
            await hass.async_block_till_done()
            for entry in hass.config_entries.async_entries():
                if entry.state.recoverable or entry.state.value == "loaded":
                    await hass.config_entries.async_unload(entry.entry_id)
            await hass.async_block_till_done()
