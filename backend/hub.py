import asyncio

clients = set()  # one queue per connected fan


def subscribe():
    q = asyncio.Queue(maxsize=1000)
    clients.add(q)
    return q


def unsubscribe(q):
    clients.discard(q)


def publish(ball):
    for q in list(clients):
        try:
            q.put_nowait(ball)
        except asyncio.QueueFull:  # slow client, drop it instead of blocking everyone
            clients.discard(q)
            while not q.empty():
                q.get_nowait()
            q.put_nowait(None)  # signal: close this connection