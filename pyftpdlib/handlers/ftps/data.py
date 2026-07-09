

from pyftpdlib.handlers.ftp.data import DTPHandler
from pyftpdlib.utils import is_ssl_sock

from .ssl import SSLConnectionMixin

__all__ = ["TLS_DTPHandler"]


class TLS_DTPHandler(SSLConnectionMixin, DTPHandler):

    def __init__(self, sock, cmd_channel):
        super().__init__(sock, cmd_channel)
        if self.cmd_channel._prot:
            self.secure_connection(self.cmd_channel.ssl_context)

    def __repr__(self):
        return DTPHandler.__repr__(self)


