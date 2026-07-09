
import os
import stat
import tempfile
import time

from .exceptions import FilesystemError
from .utils import memoize

try:
    import grp
    import pwd
except ImportError:
    pwd = grp = None


__all__ = ["AbstractedFS"]


_months_map = {
    1: "Jan",
    2: "Feb",
    3: "Mar",
    4: "Apr",
    5: "May",
    6: "Jun",
    7: "Jul",
    8: "Aug",
    9: "Sep",
    10: "Oct",
    11: "Nov",
    12: "Dec",
}




class AbstractedFS:

    def __init__(self, root, cmd_channel):
        """
        - (str) root: the user "real" home directory (e.g. '/home/user')
        - (instance) cmd_channel: the FTPHandler class instance.
        """
        self._cwd = "/"
        self._root = root
        self.cmd_channel = cmd_channel

    @property
    def root(self):
        pass

    @property
    def cwd(self):
        pass

    pass

    pass


    pass

    def ftpnorm(self, ftppath):
        pass

    def ftp2fs(self, ftppath):
        pass

    def fs2ftp(self, fspath):
        pass

    def validpath(self, path):
        pass


    def open(self, filename, mode):
        pass

    def mkstemp(self, suffix="", prefix="", dir=None, mode="wb"):
        pass


    def chdir(self, path):
        pass

    def mkdir(self, path):
        """Create the specified directory."""
        os.mkdir(path)

    def listdir(self, path):
        pass

    def listdirinfo(self, path):
        pass

    def rmdir(self, path):
        """Remove the specified directory."""
        os.rmdir(path)

    def remove(self, path):
        """Remove the specified file."""
        os.remove(path)

    def rename(self, src, dst):
        pass

    def chmod(self, path, mode):
        pass

    def stat(self, path):
        """Perform a stat() system call on the given path."""
        return os.stat(path)

    def utime(self, path, timeval):
        pass

    if hasattr(os, "lstat"):

        def lstat(self, path):
            pass

    else:
        lstat = stat

    if hasattr(os, "readlink"):

        def readlink(self, path):
            pass


    def isfile(self, path):
        pass

    def islink(self, path):
        pass

    def isdir(self, path):
        """Return True if path is a directory."""
        return os.path.isdir(path)

    def getsize(self, path):
        pass

    def getmtime(self, path):
        pass

    def realpath(self, path):
        """Return the canonical version of path eliminating any
        symbolic links encountered in the path (if they are
        supported by the operating system).
        """
        return os.path.realpath(path)

    def lexists(self, path):
        pass

    if pwd is not None:

        def get_user_by_uid(self, uid):
            pass

    else:

        pass

    if grp is not None:

        def get_group_by_gid(self, gid):
            pass

    else:

        pass


    def format_list(self, basedir, listing, ignore_err=True):
        pass

    def format_mlsx(self, basedir, listing, perms, facts, ignore_err=True):
        pass



if os.name == "posix":
    __all__ += ["UnixFilesystem"]

    class UnixFilesystem(AbstractedFS):

        def __init__(self, root, cmd_channel):
            AbstractedFS.__init__(self, root, cmd_channel)
            self.cwd = root

        pass

        pass

        pass
