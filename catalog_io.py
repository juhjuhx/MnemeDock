"""唯讀目錄。只接受主機預先指定的 POSIX 根目錄。"""
import os
from pathlib import Path
import stat


def read_bytes(root, relative, limit):
    if (os.name != 'posix' or not isinstance(root, Path) or not root.is_absolute()
            or not isinstance(relative, str) or len(relative) > 512
            or any(c in relative for c in ('\\', ':', '\0'))
            or type(limit) is not int or not 0 < limit <= 524288):
        raise ValueError
    parts = relative.split('/')
    if any(p in ('', '.', '..') for p in parts) or '..' in root.parts:
        raise ValueError
    directory = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW
    fd = None
    try:
        fd = os.open('/', directory)
        for part in (*root.parts[1:], *parts[:-1]):
            child = os.open(part, directory, dir_fd=fd)
            os.close(fd)
            fd = child
        file = os.open(parts[-1], os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=fd)
        with os.fdopen(file, 'rb') as stream:
            info = os.fstat(file)
            if not stat.S_ISREG(info.st_mode) or info.st_size > limit:
                raise ValueError
            data = stream.read(limit+1)
            if len(data) > limit or len(data) != info.st_size:
                raise ValueError
            return data
    except OSError:
        raise ValueError('無法核對技能檔案') from None
    finally:
        if fd is not None:
            os.close(fd)
