from __future__ import annotations

# The Fake_Printer: a TCP listener that answers PJL INFO_Query commands with
# the bytes stored in a Profile and records every Print_Job (design.md,
# "fakeprinter/server.py: the Fake_Printer").
#
# Each connection runs in its own thread. The STATUS position, the stored
# jobs and the count of closed connections are shared between all
# connections and are protected by one lock.

import socket
import socketserver
import sys
import threading
import traceback
from typing import Callable

from fakeprinter.pjl import StreamClassifier
from fakeprinter.profile import Profile

POLL_INTERVAL = 0.05      # seconds; socketserver's default of 0.5 slows every stop()
RECV_SIZE = 65536
# How long stop() waits for the handlers of the connections it closed.
STOP_WAIT = 5.0


class _Server(socketserver.ThreadingTCPServer):
    daemon_threads = True
    # A port that is already in use must fail to bind (6.5).
    allow_reuse_address = False

    def __init__(self, address: tuple[str, int], fake: FakePrinter) -> None:
        self.fake = fake
        super().__init__(address, _Handler)

    def process_request(self, request, client_address) -> None:
        # Runs in the serving thread, in accept order, so the sequence
        # number follows the order the connections opened (5.1).
        self.fake._accepted(request)
        super().process_request(request, client_address)

    def handle_error(self, request, client_address) -> None:
        # An error in one handler closes that connection only. The
        # traceback is printed only with --debug.
        if self.fake.debug:
            traceback.print_exc(file=sys.stderr)


class _Handler(socketserver.BaseRequestHandler):

    def handle(self) -> None:
        fake: FakePrinter = self.server.fake
        conn: socket.socket = self.request
        classifier = StreamClassifier()
        try:
            while True:
                try:
                    data = conn.recv(RECV_SIZE)
                except OSError:
                    break             # bytes received before a reset still count
                if not data:
                    break
                for key in classifier.feed(data):
                    reply = fake._reply(key)
                    if reply is None:
                        continue      # no stored reply: send nothing (4.3)
                    try:
                        conn.sendall(reply)
                    except OSError:
                        break
            classifier.finish()
        finally:
            fake._closed(conn, classifier)


class FakePrinter:
    """Replay one Profile over PJL and record Print_Jobs.

    ``on_job(job_number, size_in_bytes)`` is called after each job is
    stored. Set ``debug`` to True to print the traceback of an error inside
    a connection handler.
    """

    debug = False

    def __init__(self, profile: Profile, port: int = 9100, host: str = "localhost",
                 on_job: Callable[[int, int], None] | None = None) -> None:
        self._profile = profile
        self._host = host
        self._requested_port = port
        self._on_job = on_job
        self._server: _Server | None = None
        self._thread: threading.Thread | None = None
        self._serving = False

        self._lock = threading.Lock()
        self._changed = threading.Condition(self._lock)
        self._status_position = 0
        self._jobs: dict[int, bytes] = {}
        self._next_sequence = 0
        self._sequence: dict[socket.socket, int] = {}   # open connections
        self._killed: set[socket.socket] = set()        # closed by stop()
        self._closed_count = 0

    # Lifecycle

    def bind(self) -> None:
        """Bind and listen without serving yet.

        The command line uses this to print the real port before serving.
        OSError, for example EADDRINUSE, goes to the caller.
        """
        if self._server is not None:
            raise RuntimeError("the fake printer is already bound")
        # socketserver binds and listens in its constructor.
        self._server = _Server((self._host, self._requested_port), self)

    def _bound(self) -> _Server:
        if self._server is None:
            self.bind()
        if self._serving:
            raise RuntimeError("the fake printer is already serving")
        return self._server

    def start(self) -> None:
        """Bind if needed, listen, and serve in a background thread."""
        server = self._bound()
        self._serving = True
        self._thread = threading.Thread(
            target=server.serve_forever, kwargs={"poll_interval": POLL_INTERVAL},
            name="fake-printer", daemon=True)
        self._thread.start()

    def serve_forever(self) -> None:
        """Bind if needed, listen, and serve in the calling thread until stop()."""
        server = self._bound()
        self._serving = True
        server.serve_forever(poll_interval=POLL_INTERVAL)

    def stop(self) -> None:
        """Close the listener and every open connection.

        Data from a connection closed here is not stored. Calling stop()
        more than once, or before start(), does nothing.
        """
        server = self._server
        if server is None:
            return
        if self._serving:
            # shutdown() waits for serve_forever to return. It must only be
            # called when serve_forever runs or is about to run.
            server.shutdown()
            self._serving = False
        with self._lock:
            open_connections = list(self._sequence)
            self._killed.update(open_connections)
        for conn in open_connections:
            try:
                # shutdown wakes a handler blocked in recv; close alone may not.
                conn.shutdown(socket.SHUT_RDWR)
            except OSError:
                pass
            try:
                conn.close()
            except OSError:
                pass
        server.server_close()
        with self._changed:
            self._changed.wait_for(lambda: not self._sequence, timeout=STOP_WAIT)
        if self._thread is not None:
            self._thread.join(timeout=STOP_WAIT)
            self._thread = None

    def __enter__(self) -> FakePrinter:
        self.start()
        return self

    def __exit__(self, *exc) -> None:
        self.stop()

    @property
    def address(self) -> tuple[str, int]:
        """(host, port) as bound by the OS."""
        if self._server is None:
            raise RuntimeError("the fake printer is not started")
        host, port = self._server.server_address[:2]
        return host, port

    @property
    def port(self) -> int:
        """The real port, also after port=0."""
        return self.address[1]

    # Results for tests

    def jobs(self) -> list[bytes]:
        """Stored Print_Jobs, in the order their connections opened."""
        with self._lock:
            return [self._jobs[number] for number in sorted(self._jobs)]

    def wait_for_closed(self, count: int, timeout: float) -> None:
        """Block until ``count`` connections have been classified and closed.

        Raises TimeoutError if that does not happen within ``timeout`` seconds.
        """
        with self._changed:
            if not self._changed.wait_for(lambda: self._closed_count >= count,
                                          timeout=timeout):
                raise TimeoutError(
                    f"{self._closed_count} of {count} connections closed "
                    f"within {timeout} seconds")

    # Called by the server and the handlers

    def _accepted(self, conn: socket.socket) -> None:
        with self._lock:
            self._sequence[conn] = self._next_sequence
            self._next_sequence += 1

    def _reply(self, key: str) -> bytes | None:
        """The reply for one INFO_Query, or None when none is stored."""
        profile = self._profile
        with self._lock:
            if key == "INFO ID":
                return profile.pjl_id
            if key == "INFO STATUS":
                replies = profile.pjl_status
                if not replies:
                    return None
                reply = replies[min(self._status_position, len(replies) - 1)]
                self._status_position += 1
                return reply
            if key == "INFO PAGECOUNT":
                return profile.pagecount_reply(len(self._jobs))
        return None

    def _closed(self, conn: socket.socket, classifier: StreamClassifier) -> None:
        data = classifier.received
        job_number = None
        with self._lock:
            sequence = self._sequence.get(conn)
            killed = conn in self._killed
            if data and not classifier.query_only and not killed and sequence is not None:
                self._jobs[sequence] = data
                job_number = len(self._jobs)
        try:
            if job_number is not None and self._on_job is not None:
                self._on_job(job_number, len(data))
        finally:
            with self._changed:
                self._sequence.pop(conn, None)
                self._killed.discard(conn)
                self._closed_count += 1
                self._changed.notify_all()
