"""
Diagnostic - checks the two ways this machine talks to Prefect:
  1. HTTPS API (used for deployments, logs)        -> must PASS
  2. Websocket events (used for task runs / graph)  -> must PASS for the Graph tab to fill

Usage:
    python check_prefect_connection.py
"""

import asyncio
import platform
import sys
import time
import uuid


def write_log(message):
    print(message, flush=True)


async def check_http():
    from prefect.client.orchestration import get_client

    async with get_client() as client:
        flows = await client.read_flows(limit=1)
    return f"OK ({len(flows)} flow(s) readable)"


async def check_websocket(marker):
    from prefect.events import Event
    from prefect.events.clients import get_events_client

    async with get_events_client(reconnection_attempts=1) as client:
        await client.emit(Event(event="diagnostic.ping",
                                resource={"prefect.resource.id": f"diagnostic.{marker}"}))
    return "OK (event sent)"


async def main():
    from prefect.settings import get_current_settings

    settings = get_current_settings()
    write_log(f"Python        : {sys.version.split()[0]} ({platform.system()} {platform.release()})")
    try:
        import prefect
        write_log(f"Prefect       : {prefect.__version__}")
    except Exception:
        pass
    write_log(f"API URL       : {settings.api.url}")
    write_log(f"API key set   : {'yes' if settings.api.key is not None else 'no'}\n")

    marker = uuid.uuid4().hex[:8]
    for name, check in [("1. HTTPS API", check_http()), ("2. Websocket", check_websocket(marker))]:
        started = time.time()
        try:
            result = await asyncio.wait_for(check, timeout=60)
            write_log(f"[PASS] {name:<14} {result}  ({time.time() - started:.1f}s)")
        except Exception as ex:
            write_log(f"[FAIL] {name:<14} {type(ex).__name__}: {str(ex)[:300]}  ({time.time() - started:.1f}s)")

    write_log(f"\nIf websocket passed, Prefect Cloud > Events should show 'diagnostic.ping' "
              f"for resource 'diagnostic.{marker}' within a minute.")


if __name__ == "__main__":
    asyncio.run(main())
