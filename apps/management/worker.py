"""Bir worker adımının lease kapsamı."""
from concurrent.futures import ThreadPoolExecutor
from threading import Event


def run_once(queue, owner, build, heartbeat_interval=15):
    lease = queue.claim(owner)
    if lease is None:
        return False
    done, cancelled = Event(), Event()

    def keep_lease():
        while not done.wait(heartbeat_interval):
            if not queue.heartbeat(lease):
                cancelled.set()
                break

    with ThreadPoolExecutor(max_workers=1) as pool:
        heartbeat = pool.submit(keep_lease)
        try:
            build(lease, cancelled)
        except Exception:
            done.set()
            heartbeat.result()
            queue.finish(lease, False)
            raise
        else:
            done.set()
            heartbeat.result()
            queue.finish(lease, True)
    return True
