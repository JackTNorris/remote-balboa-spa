import asyncio
import logging
from pathlib import Path
from aiohttp import web
from pybalboa import SpaClient
from pybalboa.enums import OffOnState

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("spa-control")

BASE_DIR = Path(__file__).resolve().parent
SPA_IP = "192.168.1.75"  # <-- Replace with your Balboa spa's local IP
POLL_MS = 5000           # 5 seconds between UI refreshes

spa = SpaClient(SPA_IP)
spa_lock = asyncio.Lock()


async def safe_disconnect():
    try:
        if spa.connected:
            await asyncio.wait_for(spa.disconnect(), timeout=5)
    except Exception:
        pass


async def wait_for_initial_state(timeout: float = 5.0):
    """Wait briefly after connect for the first temperature/status packet."""
    deadline = asyncio.get_running_loop().time() + timeout
    while spa.temperature is None and asyncio.get_running_loop().time() < deadline:
        await asyncio.sleep(0.25)


async def ensure_connected():
    """Maintain a single persistent TCP connection under a lock."""
    async with spa_lock:
        if spa.connected and spa.temperature is not None:
            return
        if not spa.connected:
            try:
                logger.info("Connecting to Balboa spa at %s...", SPA_IP)
                await asyncio.wait_for(spa.connect(), timeout=10)
                await asyncio.wait_for(spa.async_configuration_loaded(), timeout=15)
                logger.info("Connected and configuration loaded.")
            except Exception as err:
                logger.warning("Connection failed (%s); closing socket.", err)
                await safe_disconnect()
                raise
        await wait_for_initial_state(timeout=4.0)


def get_spa_fault():
    """Return active Balboa panel fault/error code if pybalboa reports one."""
    fault = getattr(spa, "fault", None)
    if fault:
        code = str(getattr(fault, "message_code", "FAULT"))
        return {"code": code, "detail": str(fault)}
    return None


def pump_info(idx: int):
    if idx < len(spa.pumps):
        p = spa.pumps[idx]
        name = p.state.name.replace("_", " ").title()
        return {"label": name, "on": p.state.value != 0}
    return {"label": "N/A", "on": False}


async def cycle_pump(idx: int):
    if idx >= len(spa.pumps):
        return
    p = spa.pumps[idx]
    opts = list(p.options)
    if not opts:
        return
    cur_pos = opts.index(p.state) if p.state in opts else 0
    next_state = opts[(cur_pos + 1) % len(opts)]
    await p.set_state(next_state)

async def force_spa_refresh():
    """Nudge the Balboa panel to send fresh configuration/status packets."""
    async with spa_lock:
        if not spa.connected:
            return
        await asyncio.wait_for(spa.request_all_configuration(), timeout=5)
    await asyncio.sleep(0.5)


async def status(request):
    force = request.query.get("force") == "1"
    try:
        await ensure_connected()
        if force:
            await force_spa_refresh()
        light_on = bool(spa.lights and spa.lights[0].state)
        circ = getattr(spa, "circulation_pump", None)
        circ_on = bool(circ and circ.state)
        return web.json_response({
            "temp": spa.temperature,
            "target": spa.target_temperature,
            "pumps": [pump_info(0), pump_info(1), pump_info(2)],
            "light": {"label": "On" if light_on else "Off", "on": light_on},
            "circ": {"label": "On" if circ_on else "Off", "on": circ_on},
            "fault": get_spa_fault(),
            "poll_ms": POLL_MS,
        })
    except asyncio.TimeoutError:
        return web.json_response(
            {"error": "Spa timed out waiting for response", "code": "TIMEOUT"},
            status=504,
        )
    except Exception as err:
        return web.json_response(
            {"error": str(err), "code": type(err).__name__},
            status=503,
        )


async def on_startup(app):
    try:
        await ensure_connected()
    except Exception:
        logger.warning("Spa unreachable at startup; will retry on request.")


async def on_cleanup(app):
    logger.info("Shutting down cleanly; closing spa TCP socket.")
    async with spa_lock:
        await safe_disconnect()


async def index(request):
    return web.FileResponse(BASE_DIR / "templates" / "index.html")



async def action(request):
    cmd = request.match_info["cmd"]
    try:
        await ensure_connected()
        async with spa_lock:
            if cmd == "temp_up" and spa.target_temperature is not None:
                await spa.set_temperature(spa.target_temperature + 1)
            elif cmd == "temp_down" and spa.target_temperature is not None:
                await spa.set_temperature(spa.target_temperature - 1)
            elif cmd == "light" and spa.lights:
                await spa.lights[0].set_state(not spa.lights[0].state)
            elif cmd == "pump1":
                await cycle_pump(0)
            elif cmd == "pump2":
                await cycle_pump(1)
            elif cmd == "pump3":
                await cycle_pump(2)
            elif cmd == "circ":
                circ = spa.circulation_pump
                if circ is not None:
                    await circ.set_state(OffOnState.OFF if circ.state else OffOnState.ON)

        return web.json_response({"ok": True})
    except asyncio.TimeoutError:
        async with spa_lock:
            await safe_disconnect()
        return web.json_response(
            {"ok": False, "error": "Command timed out", "code": "TIMEOUT"},
            status=504,
        )
    except Exception as err:
        async with spa_lock:
            await safe_disconnect()
        return web.json_response(
            {"ok": False, "error": str(err), "code": type(err).__name__},
            status=503,
        )


app = web.Application()
app.on_startup.append(on_startup)
app.on_cleanup.append(on_cleanup)
app.router.add_get("/", index)
app.router.add_static("/static", BASE_DIR / "static")
app.router.add_get("/api/status", status)
app.router.add_post("/api/{cmd}", action)

if __name__ == "__main__":
    web.run_app(app, host="0.0.0.0", port=8080)

