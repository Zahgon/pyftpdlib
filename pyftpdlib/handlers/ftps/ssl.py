
import contextlib
import errno
import os
import traceback

from OpenSSL import SSL

from pyftpdlib.exceptions import _RetryError
from pyftpdlib.ioloop import _ERRNOS_DISCONNECTED
from pyftpdlib.log import debug
from pyftpdlib.log import logger

__all__ = ["SSLConnectionMixin"]


class SSLConnectionMixin:

    _ssl_accepting = False
    _ssl_established = False
    _ssl_closing = False
    _ssl_requested = False

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self._error = False
        self._ssl_want_read = False
        self._ssl_want_write = False

    def readable(self):
        return self._ssl_accepting or self._ssl_want_read or super().readable()

    def writable(self):
        return self._ssl_want_write or super().writable()

    def secure_connection(self, ssl_context):
        pass



    def handle_ssl_established(self):
        """Called when SSL handshake has completed."""

    def handle_ssl_shutdown(self):
        """Called when SSL shutdown() has completed."""
        super().close()

    def handle_failed_ssl_handshake(self):
        raise NotImplementedError("must be implemented in subclass")






    def _do_ssl_shutdown(self):
        """Executes a SSL_shutdown() call to revert the connection
        back to clear-text.
        twisted/internet/tcp.py code has been used as an example.
        """
        self._ssl_closing = True
        if os.name == "posix":
            try:
                os.write(self.socket.fileno(), b"")
            except OSError as err:
                debug(
                    f"call: _do_ssl_shutdown() -> os.write, err: {err!r}",
                    inst=self,
                )
                if err.errno in {
                    errno.EINTR,
                    errno.EWOULDBLOCK,
                    errno.ENOBUFS,
                }:
                    return
                elif err.errno in _ERRNOS_DISCONNECTED:
                    return super().close()
                else:
                    raise
        try:
            laststate = self.socket.get_shutdown()
            self.socket.set_shutdown(laststate | SSL.RECEIVED_SHUTDOWN)
            done = self.socket.shutdown()
            if not laststate & SSL.RECEIVED_SHUTDOWN:
                self.socket.set_shutdown(SSL.SENT_SHUTDOWN)
        except SSL.WantReadError:
            self._ssl_want_read = True
            debug("call: _do_ssl_shutdown, err: ssl-want-read", inst=self)
        except SSL.WantWriteError:
            self._ssl_want_write = True
            debug("call: _do_ssl_shutdown, err: ssl-want-write", inst=self)
        except SSL.ZeroReturnError:
            debug(
                "call: _do_ssl_shutdown() -> shutdown(), err: zero-return",
                inst=self,
            )
            super().close()
        except SSL.SysCallError as err:
            debug(
                f"call: _do_ssl_shutdown() -> shutdown(), err: {err!r}",
                inst=self,
            )
            errnum, errstr = err.args
            if errnum in _ERRNOS_DISCONNECTED or errstr == "Unexpected EOF":
                super().close()
            else:
                raise
        except SSL.Error as err:
            debug(
                f"call: _do_ssl_shutdown() -> shutdown(), err: {err!r}",
                inst=self,
            )
            if err.args and not getattr(err, "errno", None):
                pass
            else:
                raise
        except OSError as err:
            debug(
                f"call: _do_ssl_shutdown() -> shutdown(), err: {err!r}",
                inst=self,
            )
            if err.errno in _ERRNOS_DISCONNECTED:
                super().close()
            else:
                raise
        else:
            if done:
                debug(
                    "call: _do_ssl_shutdown(), shutdown completed",
                    inst=self,
                )
                self._ssl_established = False
                self._ssl_closing = False
                self.handle_ssl_shutdown()
            else:
                debug(
                    "call: _do_ssl_shutdown(), shutdown not completed yet",
                    inst=self,
                )

    def close(self):
        if self._ssl_established and not self._error:
            self._do_ssl_shutdown()
        else:
            self._ssl_accepting = False
            self._ssl_established = False
            self._ssl_closing = False
            super().close()
