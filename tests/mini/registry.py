HANDLERS, TOOLS = {}, {}


def on(kind):
    def deco(fn):
        HANDLERS[kind] = fn
        return fn
    return deco


def add(name, fn):
    TOOLS[name] = fn


@on("tick")
def ticked(event):
    return event


def unrelated(event):
    return event


add("extra", unrelated)


def push(queue):
    queue.append("tick")


def dispatch(event):
    handler = HANDLERS.get(event)
    return handler(event)


def run_tool(name):
    return TOOLS[name](name)
