import queue


class Bus:
    def __init__(self):
        self.inbound = queue.Queue()

    def publish(self, m):
        self.inbound.put(m)

    def consume(self):
        return self.inbound.get()


class Agent:
    def __init__(self, bus):
        self.bus = bus

    def run(self):
        while True:
            m = self.bus.consume()
            self.stage(self.build)
            self.answer(m)

    def stage(self, fn):
        return fn()

    def build(self):
        return "context"

    def answer(self, m):
        if m:
            print(m)

    def unused(self):
        return self.build()

    def shadow(self, items):
        from .other import Agent as lazy_import  # an import is not a use
        for helper in items:
            print([helper])
        return lazy_import


def helper():
    return 1
