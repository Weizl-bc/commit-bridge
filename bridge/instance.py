"""Hold an OS lock so one data directory has one active scheduler."""
import os


class InstanceLock:
    def __init__(self, root):
        self.path = root / "service.lock"
        self.stream = None

    def acquire(self):
        self.stream = self.path.open("a+b")
        self.stream.write(b"0")
        self.stream.flush()
        self.stream.seek(0)
        try:
            if os.name == "nt":
                import msvcrt
                msvcrt.locking(self.stream.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl
                fcntl.flock(self.stream.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError as error:
            self.stream.close()
            self.stream = None
            raise RuntimeError("该数据目录已有服务运行") from error

    def release(self):
        if self.stream:
            self.stream.close()
            self.stream = None
