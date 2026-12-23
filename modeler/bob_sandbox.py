"""Executable helper: restrict native Bob before evaluating an editor recipe."""
import ctypes
import os
import resource
import sys

# Linux x86-64 Landlock syscall numbers; kernel.command checks the platform.
CREATE, ADD, RESTRICT = 444, 445, 446
EXECUTE, WRITE, READ, LIST, CREATE_FILE, TRUNCATE = (1 << n for n in (0,1,2,3,8,14))


class Rules(ctypes.Structure):
    _fields_ = [('filesystem',ctypes.c_uint64),('network',ctypes.c_uint64),
                ('scope',ctypes.c_uint64)]


class PathRule(ctypes.Structure):
    _pack_ = 1
    _fields_ = [('access',ctypes.c_uint64),('parent',ctypes.c_int32)]


def restrict(bob):
    libc = ctypes.CDLL(None,use_errno=True)
    libc.syscall.restype = ctypes.c_long

    def check(value):
        if value < 0:
            raise OSError(ctypes.get_errno(),os.strerror(ctypes.get_errno()))
        return value

    abi = check(libc.syscall(CREATE,None,ctypes.c_size_t(0),1))
    if abi < 6:
        raise RuntimeError('Bob solid editing needs Landlock ABI 6 or later. Set ALAYA_MODELER=sculta on this host.')
    # Handle all filesystem permissions through IOCTL_DEV, deny TCP bind/connect,
    # and scope abstract Unix sockets and signals to the sandbox.
    rules = Rules((1 << 16)-1,3,3)
    rules_fd = check(libc.syscall(CREATE,ctypes.byref(rules),ctypes.c_size_t(ctypes.sizeof(rules)),0))
    try:
        for path,access in [(bob,EXECUTE|READ),('.',WRITE|READ|LIST|CREATE_FILE|TRUNCATE)]:
            fd = os.open(path,os.O_PATH|os.O_CLOEXEC)
            try:
                entry = PathRule(access,fd)
                check(libc.syscall(ADD,rules_fd,1,ctypes.byref(entry),0))
            finally:
                os.close(fd)
        check(libc.prctl(38,1,0,0,0))  # PR_SET_NO_NEW_PRIVS
        check(libc.syscall(RESTRICT,rules_fd,0))
    finally:
        os.close(rules_fd)


if __name__ == '__main__':
    executable = sys.argv[1]
    for kind,cap in [(resource.RLIMIT_AS,512*1024*1024),(resource.RLIMIT_FSIZE,4_000_000),
                     (resource.RLIMIT_CPU,12),(resource.RLIMIT_CORE,0)]:
        resource.setrlimit(kind,(cap,cap))
    try:
        restrict(executable)
        os.execve(executable,[executable,'eval','--strict','--scene','-q','--out',
                             'part.obj','part.pipe'],{})
    except (OSError,RuntimeError) as err:
        sys.exit(f'Bob sandbox: {err}')
