"""Tests for Client event dispatching."""

import asyncio
import gc

import twitchio


def test_dispatch_keeps_listener_tasks_alive() -> None:
    async def main() -> None:
        client = twitchio.Client(client_id="x", client_secret="y")
        started = asyncio.Event()
        release = asyncio.Event()
        finished: list[str] = []

        async def event_custom(payload: str) -> None:
            started.set()
            await release.wait()
            finished.append(payload)

        client.add_listener(event_custom)
        client.dispatch("custom", payload="done")
        await started.wait()

        assert len(client._dispatch_tasks) == 1
        gc.collect()

        release.set()
        await asyncio.sleep(0)
        await asyncio.sleep(0)

        assert finished == ["done"]
        assert not client._dispatch_tasks

    asyncio.run(main())


def test_wait_for_receives_dispatched_payload() -> None:
    async def main() -> None:
        client = twitchio.Client(client_id="x", client_secret="y")
        waiter = asyncio.create_task(client.wait_for("custom", timeout=1))
        await asyncio.sleep(0)

        client.dispatch("custom", payload="hello")
        assert await waiter == "hello"

    asyncio.run(main())
