import sqlite3


def handle(m):
    if not m:
        return None
    try:
        reply = ask(m)
    except ValueError:
        reply = "sorry"
    size = 1 if m else 2
    if reply:
        send(reply)
    for part in m:
        send(part)
    return size


def ask(m):
    if len(m) > 3:
        m = trim(m)
    return m


def trim(m):
    return m[:3]


def send(m):
    con = sqlite3.connect("x")
    con.execute("insert into sent values (?)", m)
