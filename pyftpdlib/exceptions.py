
__all__ = ["AuthenticationFailed", "AuthorizerError", "FilesystemError"]


class AuthorizerError(Exception):
    pass


class AuthenticationFailed(Exception):
    pass


class FilesystemError(Exception):
    pass


class _RetryError(Exception):
    pass


class _FileReadWriteError(OSError):
    pass


class _GiveUpOnSendfile(Exception):
    pass
