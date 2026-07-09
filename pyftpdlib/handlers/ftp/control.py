
import asynchat
import errno
import glob
import logging
import os
import socket
import sys
import time
import traceback
from datetime import datetime

try:
    import grp
    import pwd
except ImportError:
    pwd = grp = None

from pyftpdlib import __ver__
from pyftpdlib.authorizers import DummyAuthorizer
from pyftpdlib.exceptions import AuthenticationFailed
from pyftpdlib.exceptions import AuthorizerError
from pyftpdlib.exceptions import FilesystemError
from pyftpdlib.filesystems import AbstractedFS
from pyftpdlib.ioloop import AsyncChat
from pyftpdlib.log import debug
from pyftpdlib.log import logger
from pyftpdlib.utils import has_dualstack_ipv6
from pyftpdlib.utils import is_ssl_sock
from pyftpdlib.utils import strerror

from .data import DTPHandler
from .dispatchers import ActiveDTP
from .dispatchers import PassiveDTP
from .producers import BufferedIteratorProducer
from .producers import FileProducer

__all__ = ["FTPHandler"]

proto_cmds = {
    "ABOR": dict(
        perm=None, auth=True, arg=False, help="Syntax: ABOR (abort transfer)."
    ),
    "ALLO": dict(
        perm=None,
        auth=True,
        arg=True,
        help="Syntax: ALLO <SP> bytes (noop; allocate storage).",
    ),
    "APPE": dict(
        perm="a",
        auth=True,
        arg=True,
        help="Syntax: APPE <SP> file-name (append data to file).",
    ),
    "CDUP": dict(
        perm="e",
        auth=True,
        arg=False,
        help="Syntax: CDUP (go to parent directory).",
    ),
    "CWD": dict(
        perm="e",
        auth=True,
        arg=None,
        help="Syntax: CWD [<SP> dir-name] (change working directory).",
    ),
    "DELE": dict(
        perm="d",
        auth=True,
        arg=True,
        help="Syntax: DELE <SP> file-name (delete file).",
    ),
    "EPRT": dict(
        perm=None,
        auth=True,
        arg=True,
        help="Syntax: EPRT <SP> |proto|ip|port| (extended active mode).",
    ),
    "EPSV": dict(
        perm=None,
        auth=True,
        arg=None,
        help='Syntax: EPSV [<SP> proto/"ALL"] (extended passive mode).',
    ),
    "FEAT": dict(
        perm=None,
        auth=False,
        arg=False,
        help="Syntax: FEAT (list all new features supported).",
    ),
    "HELP": dict(
        perm=None,
        auth=False,
        arg=None,
        help="Syntax: HELP [<SP> cmd] (show help).",
    ),
    "LIST": dict(
        perm="l",
        auth=True,
        arg=None,
        help="Syntax: LIST [<SP> path] (list files).",
    ),
    "MDTM": dict(
        perm="l",
        auth=True,
        arg=True,
        help="Syntax: MDTM [<SP> path] (file last modification time).",
    ),
    "MFMT": dict(
        perm="T",
        auth=True,
        arg=True,
        help=(
            "Syntax: MFMT <SP> timeval <SP> path (file update last "
            "modification time)."
        ),
    ),
    "MLSD": dict(
        perm="l",
        auth=True,
        arg=None,
        help="Syntax: MLSD [<SP> path] (list directory).",
    ),
    "MLST": dict(
        perm="l",
        auth=True,
        arg=None,
        help="Syntax: MLST [<SP> path] (show information about path).",
    ),
    "MODE": dict(
        perm=None,
        auth=True,
        arg=True,
        help="Syntax: MODE <SP> mode (noop; set data transfer mode).",
    ),
    "MKD": dict(
        perm="m",
        auth=True,
        arg=True,
        help="Syntax: MKD <SP> path (create directory).",
    ),
    "NLST": dict(
        perm="l",
        auth=True,
        arg=None,
        help="Syntax: NLST [<SP> path] (list path in a compact form).",
    ),
    "NOOP": dict(
        perm=None,
        auth=False,
        arg=False,
        help="Syntax: NOOP (just do nothing).",
    ),
    "OPTS": dict(
        perm=None,
        auth=True,
        arg=True,
        help="Syntax: OPTS <SP> cmd [<SP> option] (set option for command).",
    ),
    "PASS": dict(
        perm=None,
        auth=False,
        arg=None,
        help="Syntax: PASS [<SP> password] (set user password).",
    ),
    "PASV": dict(
        perm=None,
        auth=True,
        arg=False,
        help="Syntax: PASV (open passive data connection).",
    ),
    "PORT": dict(
        perm=None,
        auth=True,
        arg=True,
        help="Syntax: PORT <sp> h,h,h,h,p,p (open active data connection).",
    ),
    "PWD": dict(
        perm=None,
        auth=True,
        arg=False,
        help="Syntax: PWD (get current working directory).",
    ),
    "QUIT": dict(
        perm=None,
        auth=False,
        arg=False,
        help="Syntax: QUIT (quit current session).",
    ),
    "REIN": dict(
        perm=None, auth=True, arg=False, help="Syntax: REIN (flush account)."
    ),
    "REST": dict(
        perm=None,
        auth=True,
        arg=True,
        help="Syntax: REST <SP> offset (set file offset).",
    ),
    "RETR": dict(
        perm="r",
        auth=True,
        arg=True,
        help="Syntax: RETR <SP> file-name (retrieve a file).",
    ),
    "RMD": dict(
        perm="d",
        auth=True,
        arg=True,
        help="Syntax: RMD <SP> dir-name (remove directory).",
    ),
    "RNFR": dict(
        perm="f",
        auth=True,
        arg=True,
        help="Syntax: RNFR <SP> file-name (rename (source name)).",
    ),
    "RNTO": dict(
        perm="f",
        auth=True,
        arg=True,
        help="Syntax: RNTO <SP> file-name (rename (destination name)).",
    ),
    "SITE": dict(
        perm=None,
        auth=False,
        arg=True,
        help="Syntax: SITE <SP> site-command (execute SITE command).",
    ),
    "SITE HELP": dict(
        perm=None,
        auth=False,
        arg=None,
        help="Syntax: SITE HELP [<SP> cmd] (show SITE command help).",
    ),
    "SITE CHMOD": dict(
        perm="M",
        auth=True,
        arg=True,
        help="Syntax: SITE CHMOD <SP> mode path (change file mode).",
    ),
    "SIZE": dict(
        perm="l",
        auth=True,
        arg=True,
        help="Syntax: SIZE <SP> file-name (get file size).",
    ),
    "STAT": dict(
        perm="l",
        auth=False,
        arg=None,
        help="Syntax: STAT [<SP> path name] (server stats [list files]).",
    ),
    "STOR": dict(
        perm="w",
        auth=True,
        arg=True,
        help="Syntax: STOR <SP> file-name (store a file).",
    ),
    "STOU": dict(
        perm="w",
        auth=True,
        arg=None,
        help="Syntax: STOU [<SP> name] (store a file with a unique name).",
    ),
    "STRU": dict(
        perm=None,
        auth=True,
        arg=True,
        help="Syntax: STRU <SP> type (noop; set file structure).",
    ),
    "SYST": dict(
        perm=None,
        auth=False,
        arg=False,
        help="Syntax: SYST (get operating system type).",
    ),
    "TYPE": dict(
        perm=None,
        auth=True,
        arg=True,
        help="Syntax: TYPE <SP> [A | I] (set transfer type).",
    ),
    "USER": dict(
        perm=None,
        auth=False,
        arg=True,
        help="Syntax: USER <SP> user-name (set username).",
    ),
    "XCUP": dict(
        perm="e",
        auth=True,
        arg=False,
        help="Syntax: XCUP (obsolete; go to parent directory).",
    ),
    "XCWD": dict(
        perm="e",
        auth=True,
        arg=None,
        help="Syntax: XCWD [<SP> dir-name] (obsolete; change directory).",
    ),
    "XMKD": dict(
        perm="m",
        auth=True,
        arg=True,
        help="Syntax: XMKD <SP> dir-name (obsolete; create directory).",
    ),
    "XPWD": dict(
        perm=None,
        auth=True,
        arg=False,
        help="Syntax: XPWD (obsolete; get current dir).",
    ),
    "XRMD": dict(
        perm="d",
        auth=True,
        arg=True,
        help="Syntax: XRMD <SP> dir-name (obsolete; remove directory).",
    ),
}

if not hasattr(os, "chmod"):
    del proto_cmds["SITE CHMOD"]


class FTPHandler(AsyncChat):


    authorizer = DummyAuthorizer()
    active_dtp = ActiveDTP
    passive_dtp = PassiveDTP
    dtp_handler = DTPHandler
    abstracted_fs = AbstractedFS
    proto_cmds = proto_cmds

    timeout = 300
    banner = f"pyftpdlib {__ver__} ready."
    max_login_attempts = 3
    permit_foreign_addresses = False
    permit_privileged_ports = False
    masquerade_address = None
    masquerade_address_map = {}
    passive_ports = None
    use_gmt_times = True
    use_sendfile = hasattr(os, "sendfile")  # added in python 3.3
    tcp_no_delay = hasattr(socket, "TCP_NODELAY")
    encoding = "utf8"
    unicode_errors = "replace"
    log_prefix = "%(remote_ip)s:%(remote_port)s-[%(username)s]"
    auth_failed_timeout = 3

    def __init__(self, conn, server, ioloop=None):
        """Initialize the command channel.

        - (instance) conn: the socket object instance of the newly
           established connection.
        - (instance) server: the ftp server class instance.
        """
        self.server = server
        self.fs = None
        self.authenticated = False
        self.username = ""
        self.password = ""
        self.attempted_logins = 0
        self.data_channel = None
        self.remote_ip = ""
        self.remote_port = ""
        self.started = time.time()

        self._last_response = ""
        self._current_type = "a"
        self._restart_position = 0
        self._quit_pending = False
        self._in_buffer = []
        self._in_buffer_len = 0
        self._epsvall = False
        self._dtp_acceptor = None
        self._dtp_connector = None
        self._in_dtp_queue = None
        self._out_dtp_queue = None
        self._extra_feats = []
        self._current_facts = ["type", "perm", "size", "modify"]
        self._rnfr = None
        self._idler = None
        self._log_debug = (
            logging.getLogger("pyftpdlib").getEffectiveLevel() <= logging.DEBUG
        )

        if os.name == "posix":
            self._current_facts.append("unique")
        self._available_facts = self._current_facts[:]
        if pwd and grp:
            self._available_facts += ["unix.mode", "unix.uid", "unix.gid"]
        if os.name == "nt":
            self._available_facts.append("create")

        try:
            AsyncChat.__init__(self, conn, ioloop=ioloop)
        except OSError as err:
            AsyncChat.__init__(self, socket.socket(), ioloop=ioloop)
            self.close()
            debug(f"call: FTPHandler.__init__, err {err!r}", self)
            if err.errno == errno.EINVAL:
                return
            self.handle_error()
            return
        self.set_terminator(b"\r\n")

        try:
            self.remote_ip, self.remote_port = self.socket.getpeername()[:2]
        except OSError as err:
            debug(
                f"call: FTPHandler.__init__, err on getpeername() {err!r}",
                self,
            )
            self.connected = False
            if err.errno in (errno.ENOTCONN, errno.EINVAL):
                self.close()
            else:
                self.handle_error()
            return
        else:
            self.log("FTP session opened (connect)")

        try:
            self.socket.setsockopt(socket.SOL_SOCKET, socket.SO_OOBINLINE, 1)
        except OSError as err:
            debug(
                f"call: FTPHandler.__init__, err on SO_OOBINLINE {err!r}", self
            )

        if self.tcp_no_delay:
            try:
                self.socket.setsockopt(socket.SOL_TCP, socket.TCP_NODELAY, 1)
            except OSError as err:
                debug(
                    f"call: FTPHandler.__init__, err on TCP_NODELAY {err!r}",
                    self,
                )

        if not self.connected:
            self.close()
            return

        if self.timeout:
            self._idler = self.ioloop.call_later(
                self.timeout, self.handle_timeout, _errback=self.handle_error
            )


    def __repr__(self):
        return f"<{self.__class__.__name__}({self.get_repr_info(True)})>"

    __str__ = __repr__

    def handle(self):
        pass

    def handle_max_cons(self):
        pass

    def handle_max_cons_per_ip(self):
        pass

    def handle_timeout(self):
        pass


    def readable(self):
        return self.connected and AsyncChat.readable(self)

    def writable(self):
        return self.connected and AsyncChat.writable(self)

    def collect_incoming_data(self, data):
        pass


    def found_terminator(self):
        pass


    def process_command(self, cmd, *args, **kwargs):
        pass


    def handle_close(self):
        self.close()

    def close(self):
        """Close the current channel disconnecting the client."""
        debug("call: close()", inst=self)
        if not self._closed:
            AsyncChat.close(self)

            self._shutdown_connecting_dtp()

            if self.data_channel is not None:
                self.data_channel.close()
                del self.data_channel

            if self._out_dtp_queue is not None:
                file = self._out_dtp_queue[2]
                if file is not None:
                    file.close()
            if self._in_dtp_queue is not None:
                file = self._in_dtp_queue[0]
                if file is not None:
                    file.close()

            del self._out_dtp_queue
            del self._in_dtp_queue

            if self._idler is not None and not self._idler.cancelled:
                self._idler.cancel()

            if self.remote_ip in self.server.ip_map:
                self.server.ip_map.remove(self.remote_ip)

            if self.fs is not None:
                self.fs.cmd_channel = None
                self.fs = None
            self.log("FTP session closed (disconnect).")
            if self.remote_ip:
                self.ioloop.call_later(
                    0, self.on_disconnect, _errback=self.handle_error
                )

    def _shutdown_connecting_dtp(self):
        """Close any ActiveDTP or PassiveDTP instance waiting to
        establish a connection (passive or active).
        """
        if self._dtp_acceptor is not None:
            self._dtp_acceptor.close()
            self._dtp_acceptor = None
        if self._dtp_connector is not None:
            self._dtp_connector.close()
            self._dtp_connector = None


    def on_connect(self):
        """Called when client connects, *before* sending the initial
        220 reply.
        """

    def on_disconnect(self):
        """Called when connection is closed."""

    def on_login(self, username):
        """Called on user login."""

    def on_login_failed(self, username, password):
        """Called on failed login attempt.
        At this point client might have already been disconnected if it
        failed too many times.
        """

    def on_logout(self, username):
        """Called when user "cleanly" logs out due to QUIT or USER
        issued twice (re-login). This is not called if the connection
        is simply closed by client.
        """

    def on_file_sent(self, file):
        """Called every time a file has been successfully sent.
        "file" is the absolute name of the file just being sent.
        """

    def on_file_received(self, file):
        """Called every time a file has been successfully received.
        "file" is the absolute name of the file just being received.
        """

    def on_incomplete_file_sent(self, file):
        """Called every time a file has not been entirely sent.
        (e.g. ABOR during transfer or client disconnected).
        "file" is the absolute name of that file.
        """

    def on_incomplete_file_received(self, file):
        """Called every time a file has not been entirely received
        (e.g. ABOR during transfer or client disconnected).
        "file" is the absolute name of that file.
        """


    def _on_dtp_connection(self):
        pass

    def _on_dtp_close(self):
        """Called every time the data channel is closed."""
        self.data_channel = None
        if self._quit_pending:
            self.close()
        elif self.timeout:
            if self._idler is not None and not self._idler.cancelled:
                self._idler.cancel()
            self._idler = self.ioloop.call_later(
                self.timeout, self.handle_timeout, _errback=self.handle_error
            )


    def push(self, data):
        asynchat.async_chat.push(self, data.encode(self.encoding))

    def respond(self, resp, logfun=logger.debug):
        """Send a response to the client using the command channel."""
        self._last_response = resp
        self.push(resp + "\r\n")
        if self._log_debug:
            self.logline(f"-> {resp}", logfun=logfun)
        else:
            self.log(resp[4:], logfun=logfun)


    def push_dtp_data(self, data, isproducer=False, file=None, cmd=None):
        pass

    def flush_account(self):
        pass

    def run_as_current_user(self, function, *args, **kwargs):
        pass



    def log(self, msg, logfun=logger.info):
        """Log a message, including additional identifying session data."""
        prefix = self.log_prefix % self.__dict__
        logfun(f"{prefix} {msg}")

    def logline(self, msg, logfun=logger.debug):
        """Log a line including additional identifying session data.
        By default this is disabled unless logging level == DEBUG.
        """
        if self._log_debug:
            prefix = self.log_prefix % self.__dict__
            logfun(f"{prefix} {msg}")

    def logerror(self, msg):
        pass

    def log_exception(self, instance):
        pass

    log_cmds_list = [
        "DELE",
        "RNFR",
        "RNTO",
        "MKD",
        "RMD",
        "CWD",
        "XMKD",
        "XRMD",
        "XCWD",
        "REIN",
        "SITE CHMOD",
        "MFMT",
    ]

    def log_cmd(self, cmd, arg, respcode, respstr):
        """Log commands and responses in a standardized format.
        This is disabled in case the logging level is set to DEBUG.

         - (str) cmd:
            the command sent by client

         - (str) arg:
            the command argument sent by client.
            For filesystem commands such as DELE, MKD, etc. this is
            already represented as an absolute real filesystem path
            like "/home/user/file.ext".

         - (int) respcode:
            the response code as being sent by server. Response codes
            starting with 4xx or 5xx are returned if the command has
            been rejected for some reason.

         - (str) respstr:
            the response string as being sent by server.

        By default only DELE, RMD, RNTO, MKD, CWD, ABOR, REIN, SITE CHMOD
        commands are logged and the output is redirected to self.log
        method.

        Can be overridden to provide alternate formats or to log
        further commands.
        """
        if not self._log_debug and cmd in self.log_cmds_list:
            line = f"{cmd.strip()} {arg.strip()} {respcode}"
            if str(respcode)[0] in ("4", "5"):
                line += f" {respstr!r}"
            self.log(line)

    def log_transfer(self, cmd, filename, receive, completed, elapsed, bytes):
        """Log all file transfers in a standardized format.

        - (str) cmd:
           the original command who caused the transfer.

        - (str) filename:
           the absolutized name of the file on disk.

        - (bool) receive:
           True if the transfer was used for client uploading (STOR,
           STOU, APPE), False otherwise (RETR).

        - (bool) completed:
           True if the file has been entirely sent, else False.

        - (float) elapsed:
           transfer elapsed time in seconds.

        - (int) bytes:
           number of bytes transmitted.
        """
        line = "%s %s completed=%s bytes=%s seconds=%s" % (
            cmd,
            filename,
            (completed and 1) or 0,
            bytes,
            elapsed,
        )
        self.log(line)

    def _make_eport(self, ip, port):
        pass

    def _make_epasv(self, extmode=False):
        pass

    def ftp_PORT(self, line):
        pass

    def ftp_EPRT(self, line):
        pass

    def ftp_PASV(self, line):
        pass

    def ftp_EPSV(self, line):
        pass

    def ftp_QUIT(self, line):
        pass


    def ftp_LIST(self, path):
        pass

    def ftp_NLST(self, path):
        pass



    def ftp_MLST(self, path):
        pass

    def ftp_MLSD(self, path):
        pass

    def ftp_RETR(self, file):
        pass

    def ftp_STOR(self, file, mode="w"):
        pass

    def ftp_STOU(self, line):
        pass

    def ftp_APPE(self, file):
        pass

    def ftp_REST(self, line):
        pass

    def ftp_ABOR(self, line):
        pass


    def ftp_USER(self, line):
        pass



    def ftp_PASS(self, line):
        pass

    def ftp_REIN(self, line):
        pass


    def ftp_PWD(self, line):
        pass

    def ftp_CWD(self, path):
        pass

    def ftp_CDUP(self, path):
        pass

    def ftp_SIZE(self, path):
        pass

    def ftp_MDTM(self, path):
        pass

    def ftp_MFMT(self, path, timeval):
        pass

    def ftp_MKD(self, path):
        pass

    def ftp_RMD(self, path):
        pass

    def ftp_DELE(self, path):
        pass

    def ftp_RNFR(self, path):
        pass

    def ftp_RNTO(self, path):
        pass


    def ftp_TYPE(self, line):
        pass

    def ftp_STRU(self, line):
        pass

    def ftp_MODE(self, line):
        pass

    def ftp_STAT(self, path):
        pass

    def ftp_FEAT(self, line):
        pass

    def ftp_OPTS(self, line):
        pass

    def ftp_NOOP(self, line):
        pass

    def ftp_SYST(self, line):
        pass

    def ftp_ALLO(self, line):
        pass

    def ftp_HELP(self, line):
        pass



    def ftp_SITE_CHMOD(self, path, mode):
        pass

    def ftp_SITE_HELP(self, line):
        pass



    def ftp_XCUP(self, line):
        pass

    def ftp_XCWD(self, line):
        pass

    def ftp_XMKD(self, line):
        pass

    def ftp_XPWD(self, line):
        pass

    def ftp_XRMD(self, line):
        pass
