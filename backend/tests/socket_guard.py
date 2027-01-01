"""Socket guard for tests: records every connection attempt and blocks it before anything reaches the network."""
import socket


# Raised when a guarded network call is attempted.
class NetworkBlocked(OSError):
    pass


# Context manager that replaces the socket calls with blockers and records every attempt.
class SocketGuard:
    NAMES = ("create_connection", "getaddrinfo", "gethostbyname", "gethostbyname_ex")
    METHODS = ("connect", "connect_ex", "sendto")

    def __init__(self):
        self.attempts = []
        self._saved = []

    # Make a replacement function that records its label and arguments, then raises.
    def _blocker(self, label):
        def blocked(*args, **kwargs):
            self.attempts.append((label, tuple(repr(a) for a in args[:3])))
            raise NetworkBlocked(f"blocked by SocketGuard: {label}")
        return blocked

    def __enter__(self):
        for name in self.NAMES:
            self._saved.append((socket, name, getattr(socket, name)))
            setattr(socket, name, self._blocker(f"socket.{name}"))
        for name in self.METHODS:
            self._saved.append((socket.socket, name, getattr(socket.socket, name)))
            setattr(socket.socket, name, self._blocker(f"socket.socket.{name}"))
        return self

    def __exit__(self, *exc):
        for obj, name, original in reversed(self._saved):
            setattr(obj, name, original)
        self._saved.clear()
        return False
