
import os

from OpenSSL import SSL

from pyftpdlib.handlers.ftp.control import FTPHandler
from pyftpdlib.log import logger

from .data import TLS_DTPHandler
from .ssl import SSLConnectionMixin

__all__ = ["TLS_FTPHandler"]


class TLS_FTPHandler(SSLConnectionMixin, FTPHandler):

    tls_control_required = False
    tls_data_required = False
    certfile = None
    keyfile = None
    ssl_protocol = SSL.TLS_SERVER_METHOD
    ssl_options = SSL.OP_NO_SSLv2 | SSL.OP_NO_SSLv3
    if hasattr(SSL, "OP_NO_COMPRESSION"):
        ssl_options |= SSL.OP_NO_COMPRESSION
    ssl_context = None

    dtp_handler = TLS_DTPHandler
    proto_cmds = FTPHandler.proto_cmds.copy()
    proto_cmds.update({
        "AUTH": dict(
            perm=None,
            auth=False,
            arg=True,
            help="Syntax: AUTH <SP> TLS|SSL (set up secure control channel).",
        ),
        "PBSZ": dict(
            perm=None,
            auth=False,
            arg=True,
            help="Syntax: PBSZ <SP> 0 (negotiate TLS buffer).",
        ),
        "PROT": dict(
            perm=None,
            auth=False,
            arg=True,
            help="Syntax: PROT <SP> [C|P] (set up un/secure data channel).",
        ),
    })

    def __init__(self, conn, server, ioloop=None):
        super().__init__(conn, server, ioloop)
        if not self.connected:
            return
        self._extra_feats = ["AUTH TLS", "AUTH SSL", "PBSZ", "PROT"]
        self._pbsz = False
        self._prot = False
        self.ssl_context = self.get_ssl_context()

    def __repr__(self):
        return FTPHandler.__repr__(self)





    def handle_timeout(self):
        pass

    def close(self):
        SSLConnectionMixin.close(self)
        FTPHandler.close(self)



    def ftp_AUTH(self, line):
        pass

    def ftp_PBSZ(self, line):
        pass

    def ftp_PROT(self, line):
        pass
