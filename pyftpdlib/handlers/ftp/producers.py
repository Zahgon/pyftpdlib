
import os

from pyftpdlib.exceptions import _FileReadWriteError

CR_BYTE = ord("\r")

__all__ = ["BufferedIteratorProducer", "FileProducer"]


class FileProducer:

    buffer_size = 65536

    def __init__(self, file, type):
        """Initialize the producer with a data_wrapper appropriate to TYPE.

        - (file) file: the file[-like] object.
        - (str) type: the current TYPE, 'a' (ASCII) or 'i' (binary).
        """
        self.file = file
        self.type = type
        self._prev_chunk_endswith_cr = False
        if type == "a" and os.linesep != "\r\n":
            self._data_wrapper = self._posix_ascii_data_wrapper
        else:
            self._data_wrapper = None

    def _posix_ascii_data_wrapper(self, chunk):
        pass

    def more(self):
        pass


class BufferedIteratorProducer:

    loops = 20

    def __init__(self, iterator):
        self.iterator = iterator

    def more(self):
        pass
