import asyncio


class Hub:
    """Fans a message out to every connected client; one queue per client."""

    def __init__(self):
        self.clients = set()

    def subscribe(self):
        q = asyncio.Queue(maxsize=1000)
        self.clients.add(q)
        return q

    def unsubscribe(self, q):
        self.clients.discard(q)

    def publish(self, message):
        for q in list(self.clients):
            try:
                q.put_nowait(message)
            except asyncio.QueueFull:  # slow client: drop it instead of blocking everyone
                self.clients.discard(q)
                while not q.empty():
                    q.get_nowait()
                q.put_nowait(None)  # signal: close this connection


balls_hub = Hub()
chat_hub = Hub()

# module-level aliases keep the existing ball code working unchanged
subscribe = balls_hub.subscribe
unsubscribe = balls_hub.unsubscribe
publish = balls_hub.publish
commentary_hub = Hub()