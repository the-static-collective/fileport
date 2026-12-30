"""Run a local specimen with the Linux seccomp kernel refusing socket/connect.
Not a general sandbox: files, inherited descriptors and other effects are not isolated.
"""
import ctypes as C, errno, os, socket, sys, subprocess
lib=C.CDLL('libseccomp.so.2',use_errno=True)
lib.seccomp_init.argtypes=[C.c_uint32];lib.seccomp_init.restype=C.c_void_p
lib.seccomp_syscall_resolve_name.argtypes=[C.c_char_p];lib.seccomp_syscall_resolve_name.restype=C.c_int
lib.seccomp_rule_add.argtypes=[C.c_void_p,C.c_uint32,C.c_int,C.c_uint];lib.seccomp_rule_add.restype=C.c_int
lib.seccomp_load.argtypes=[C.c_void_p];lib.seccomp_load.restype=C.c_int
lib.seccomp_release.argtypes=[C.c_void_p]
ctx=lib.seccomp_init(0x7fff0000)
if not ctx:raise RuntimeError('no seccomp context')
for n in (b'socket',b'connect'):
 if lib.seccomp_rule_add(ctx,0x00050000|errno.EPERM,lib.seccomp_syscall_resolve_name(n),0)!=0:raise RuntimeError('filter refused')
if lib.seccomp_load(ctx)!=0:raise RuntimeError('filter not loaded')
lib.seccomp_release(ctx)
try:
 socket.socket(socket.AF_INET,socket.SOCK_STREAM)
except PermissionError:print('NETWORK SOCKET NEGATIVE CONTROL: EPERM',flush=True)
else:raise RuntimeError('network socket unexpectedly permitted')
# No inherited network descriptors: subprocess defaults close_fds; no network transport requested.
sys.exit(subprocess.run(sys.argv[1:],close_fds=True).returncode)
