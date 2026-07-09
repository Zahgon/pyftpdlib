

import errno
import os
import select
import signal
import sys
import threading
import time
import traceback

from .ioloop import Acceptor
from .log import PREFIX
from .log import PREFIX_MPROC
from .log import config_logging
from .log import debug
from .log import is_logging_configured
from .log import logger
from .prefork import fork_processes

__all__ = ["FTPServer", "ThreadedFTPServer"]
_BSD = "bsd" in sys.platform




class FTPServer(Acceptor):

    max_cons = 512
    max_cons_per_ip = 0

    def __init__(self, address_or_socket, handler, ioloop=None, backlog=100):
        """Creates a socket listening on 'address' dispatching
        connections to a 'handler'.

         - (tuple) address_or_socket: the (host, port) pair on which
           the command channel will listen for incoming connections or
           an existent socket object.

         - (instance) handler: the handler class to use.

         - (instance) ioloop: a pyftpdlib.ioloop.IOLoop instance

         - (int) backlog: the maximum number of queued connections
           passed to listen(). If a connection request arrives when
           the queue is full the client may raise ECONNRESET.
           Defaults to 5.
        """
        Acceptor.__init__(self, ioloop=ioloop)
        self.handler = handler
        self.backlog = backlog
        self.ip_map = []
        if hasattr(handler, "get_ssl_context"):
            handler.get_ssl_context()
        if callable(getattr(address_or_socket, "listen", None)):
            sock = address_or_socket
            sock.setblocking(0)
            self.set_socket(sock)
        else:
            self.bind_af_unspecified(address_or_socket)
        self.listen(backlog)

    def __enter__(self):
        return self

    def __exit__(self, *args):
        self.close_all()

    @property
    def address(self):
        pass

    def _map_len(self):
        return len(self.ioloop.socket_map)

    def _accept_new_cons(self):
        pass

    def _log_start(self, prefork=False):
        def get_fqname(obj):
            try:
                return obj.__module__ + "." + obj.__class__.__name__
            except AttributeError:
                try:
                    return obj.__module__ + "." + obj.__name__
                except AttributeError:
                    return str(obj)

        if not is_logging_configured():
            config_logging(prefix=PREFIX_MPROC if prefork else PREFIX)

        if self.handler.passive_ports:
            pasv_ports = "%s->%s" % (
                self.handler.passive_ports[0],
                self.handler.passive_ports[-1],
            )
        else:
            pasv_ports = None
        model = "prefork + " if prefork else ""
        if "ThreadedFTPServer" in __all__ and issubclass(
            self.__class__, ThreadedFTPServer
        ):
            model += "multi-thread"
        elif "MultiprocessFTPServer" in __all__ and issubclass(
            self.__class__, MultiprocessFTPServer
        ):
            model += "multi-process"
        elif issubclass(self.__class__, FTPServer):
            model += "async"
        else:
            model += "unknown (custom class)"
        logger.info("concurrency model: " + model)
        logger.info(
            "masquerade (NAT) address: %s", self.handler.masquerade_address
        )
        logger.info("passive ports: %s", pasv_ports)
        logger.debug("poller: %r", get_fqname(self.ioloop))
        logger.debug("authorizer: %r", get_fqname(self.handler.authorizer))
        if os.name == "posix":
            logger.debug("use sendfile(): %s", self.handler.use_sendfile)
        logger.debug("handler: %r", get_fqname(self.handler))
        logger.debug("max connections: %s", self.max_cons or "unlimited")
        logger.debug(
            "max connections per ip: %s", self.max_cons_per_ip or "unlimited"
        )
        logger.debug("timeout: %s", self.handler.timeout or "unlimited")
        logger.debug("banner: %r", self.handler.banner)
        logger.debug("max login attempts: %r", self.handler.max_login_attempts)
        if getattr(self.handler, "certfile", None):
            logger.debug("SSL certfile: %r", self.handler.certfile)
        if getattr(self.handler, "keyfile", None):
            logger.debug("SSL keyfile: %r", self.handler.keyfile)

    def serve_forever(
        self, timeout=None, blocking=True, handle_exit=True, worker_processes=1
    ):
        """Start serving.

        - (float) timeout: the timeout passed to the underlying IO
          loop expressed in seconds.

        - (bool) blocking: if False loop once and then return the
          timeout of the next scheduled call next to expire soonest
          (if any).

        - (bool) handle_exit: when True catches KeyboardInterrupt and
          SystemExit exceptions (generally caused by SIGTERM / SIGINT
          signals) and gracefully exits after cleaning up resources.
          Also, logs server start and stop.

        - (int) worker_processes: pre-fork a certain number of child
          processes before starting.
          Each child process will keep using a 1-thread, async
          concurrency model, handling multiple concurrent connections.
          If the number is None or <= 0 the number of usable cores
          available on this machine is detected and used.
          It is a good idea to use this option in case the app risks
          blocking for too long on a single function call (e.g.
          hard-disk is slow, long DB query on auth etc.).
          By splitting the work load over multiple processes the delay
          introduced by a blocking function call is amortized and divided
          by the number of worker processes.
        """
        log = handle_exit and blocking

        if worker_processes != 1 and os.name == "posix":
            if not blocking:
                raise ValueError(
                    "'worker_processes' and 'blocking' are mutually exclusive"
                )
            if log:
                self._log_start(prefork=True)
            fork_processes(worker_processes)
        elif log:
            self._log_start()

        proto = (
            "FTPS (FTP over SSL)"
            if hasattr(self.handler, "ssl_protocol")
            else "FTP"
        )
        logger.info(
            ">>> starting %s server on %s:%s, pid=%i <<<"
            % (proto, self.address[0], self.address[1], os.getpid())
        )

        if handle_exit:
            try:
                self.ioloop.loop(timeout, blocking)
            except (KeyboardInterrupt, SystemExit):
                logger.info("received interrupt signal")
            if blocking:
                if log:
                    logger.info(
                        ">>> shutting down FTP server, pid=%i, %s open"
                        " socket(s) <<<",
                        os.getpid(),
                        self._map_len(),
                    )
                self.close_all()
        else:
            self.ioloop.loop(timeout, blocking)

    def handle_accepted(self, sock, addr):
        pass

    def handle_error(self):
        pass

    def close_all(self):
        """Stop serving and also disconnects all currently connected
        clients.
        """
        return self.ioloop.close()




class _SpawnerBase(FTPServer):

    join_timeout = 5
    refresh_interval = 5
    _lock = None
    _exit = None

    def __init__(self, address_or_socket, handler, ioloop=None, backlog=100):
        FTPServer.__init__(
            self, address_or_socket, handler, ioloop=ioloop, backlog=backlog
        )
        self._active_tasks = []
        self._active_tasks_idler = self.ioloop.call_every(
            self.refresh_interval,
            self._refresh_tasks,
            _errback=self.handle_error,
        )

    def _start_task(self, *args, **kwargs):
        raise NotImplementedError("must be implemented in subclass")

    def _map_len(self):
        if len(self._active_tasks) >= self.max_cons:
            self._refresh_tasks()
        return len(self._active_tasks)

    def _refresh_tasks(self):
        """join() terminated tasks and update internal _tasks list.
        This gets called every X secs.
        """
        if self._active_tasks:
            logger.debug(
                f"refreshing tasks ({len(self._active_tasks)} join()"
                " potentials)"
            )
            with self._lock:
                new = []
                for t in self._active_tasks:
                    if not t.is_alive():
                        self._join_task(t)
                    else:
                        new.append(t)

                self._active_tasks = new

    def _loop(self, handler):
        pass


    def _log_start(self):
        FTPServer._log_start(self)

    def serve_forever(self, timeout=1.0, blocking=True, handle_exit=True):
        self._exit.clear()
        if handle_exit:
            log = handle_exit and blocking
            if log:
                self._log_start()
            try:
                self.ioloop.loop(timeout, blocking)
            except (KeyboardInterrupt, SystemExit):
                pass
            if blocking:
                if log:
                    logger.info(
                        ">>> shutting down FTP server (%s active workers) <<<",
                        self._map_len(),
                    )
                self.close_all()
        else:
            self.ioloop.loop(timeout, blocking)

    def _terminate_task(self, t):
        if hasattr(t, "terminate"):
            logger.debug(f"terminate()ing task {t!r}")
            try:
                if not _BSD:
                    t.terminate()
                else:
                    os.kill(t.pid, signal.SIGKILL)
            except ProcessLookupError:
                pass

    def _join_task(self, t):
        logger.debug(f"join()ing task {t!r}")
        t.join(self.join_timeout)
        if t.is_alive():
            logger.warning(
                "task %r remained alive after %r secs", t, self.join_timeout
            )

    def close_all(self):
        self._active_tasks_idler.cancel()
        self._exit.set()

        with self._lock:
            for t in self._active_tasks:
                self._terminate_task(t)
            for t in self._active_tasks:
                self._join_task(t)
            del self._active_tasks[:]

        FTPServer.close_all(self)


class ThreadedFTPServer(_SpawnerBase):

    poll_timeout = 1.0
    _lock = threading.Lock()
    _exit = threading.Event()



if os.name == "posix":
    try:
        import multiprocessing

        multiprocessing.Lock()
    except Exception:
        pass
    else:
        __all__ += ["MultiprocessFTPServer"]

        class MultiprocessFTPServer(_SpawnerBase):

            _lock = multiprocessing.Lock()
            _exit = multiprocessing.Event()
            if multiprocessing.get_start_method() == "forkserver":
                _mp_context = multiprocessing.get_context(method="fork")
            else:
                _mp_context = multiprocessing.get_context()

