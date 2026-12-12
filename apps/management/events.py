import asyncio
import time

from fastapi import HTTPException
from starlette.responses import StreamingResponse

from apps.management.queue import event_frames


def job_events(queue, request, job, project_codes, reauthorize):
    header = request.headers.get("last-event-id", "0")
    if not header.isascii() or not header.isdecimal() or len(header) > 19:
        raise HTTPException(400, "EVENT_CURSOR_INVALID")
    cursor = int(header)
    try:
        first = queue.replay(job, project_codes, cursor)
    except PermissionError:
        raise HTTPException(403, "JOB_SCOPE_MISMATCH") from None
    except ValueError:
        raise HTTPException(400, "EVENT_CURSOR_INVALID") from None

    async def stream():
        nonlocal cursor
        batch = first
        terminal = False
        heartbeat_at = time.monotonic() + 15
        while not await request.is_disconnected():
            try:
                reauthorize()
            except HTTPException:
                break
            for frame in event_frames(batch):
                yield frame
            if batch:
                cursor = batch[-1]["id"]
                terminal = batch[-1]["event_type"] in {"completed", "failed", "cancelled", "interrupted"}
            else:
                if terminal:
                    break
                if time.monotonic() >= heartbeat_at:
                    yield ": heartbeat\n\n"
                    heartbeat_at = time.monotonic() + 15
                await asyncio.sleep(0.75)
            batch = await asyncio.to_thread(queue.replay, job, project_codes, cursor)

    return StreamingResponse(stream(), media_type="text/event-stream", headers={"Cache-Control": "no-store"})
