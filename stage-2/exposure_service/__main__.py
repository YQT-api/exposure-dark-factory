import os

from .http import Server
from .store import Store


def main():
    store = Store(os.environ.get("STATE_PATH", "state.json"))
    server = Server(("0.0.0.0", int(os.environ.get("PORT", "8080"))), store)
    try:
        server.serve_forever()
    finally:
        server.server_close()


if __name__ == "__main__":
    main()
