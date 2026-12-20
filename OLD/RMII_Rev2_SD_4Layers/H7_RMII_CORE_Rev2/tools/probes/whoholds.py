"""Name the process that is holding a file open, and whether it has let go yet.

    py whoholds.py FILE [--wait SECONDS] [--quiet]

A sharing violation on Windows tells you that something has a file, and nothing about what.
That is the wrong amount of detail when the file is a published artifact: "close the program
that has it open" is only useful once you know the program.  The Restart Manager (rstrtmgr.dll,
Vista and later) is the API installers use to answer exactly this, and it needs no admin rights
and no driver.

Exit 0 when no process holds the file, 1 when something does, 2 when the API itself could not
say.  --wait polls for that many seconds and exits 0 as soon as the file is free, which is how
you use it in front of a delivery that must not start while a note is open in a viewer.

Read-only: it registers the file, reads the process list, and ends the session.  It never asks
anything to close or restart.
"""
import argparse
import ctypes
import sys
import time

CCH_RM_SESSION_KEY = 66


class ProcessInfo(ctypes.Structure):
    """RM_PROCESS_INFO, laid out as RestartManager.h declares it.

    The leading session key is 67 WCHARs - one more than CCH_RM_SESSION_KEY - which is 134 bytes
    and forces the PID that follows to a 4-byte boundary.  Letting ctypes insert that padding is
    what keeps sizeof() equal to the C struct; getting it wrong reads app names out of the middle
    of a string.
    """
    _fields_ = [("Process", ctypes.c_wchar * (CCH_RM_SESSION_KEY + 1)),
                ("ProcessId", ctypes.c_ulong),
                ("AppName", ctypes.c_wchar * 256),
                ("ServiceShortName", ctypes.c_wchar * 64),
                ("ApplicationType", ctypes.c_int),
                ("AppStatus", ctypes.c_ulong),
                ("TSSessionId", ctypes.c_ulong),
                ("Restartable", ctypes.c_int)]


APP_TYPES = {0: "unknown", 1: "default", 2: "Windows app", 3: "NT service",
             4: "explorer", 5: "critical", 6: "Windows app (modern)"}
ERROR_MORE_DATA = 234


def restart_manager():
    """The rstrtmgr.dll handles, or None on a platform without a Restart Manager."""
    if not sys.platform.startswith("win"):
        return None
    try:
        rm = ctypes.WinDLL("rstrtmgr.dll")
    except OSError:
        return None
    rm.RmStartSession.argtypes = [ctypes.POINTER(ctypes.c_ulong), ctypes.c_ulong,
                                  ctypes.c_wchar_p]
    rm.RmRegisterResources.argtypes = [ctypes.c_ulong, ctypes.c_uint,
                                       ctypes.POINTER(ctypes.c_wchar_p), ctypes.c_uint,
                                       ctypes.c_void_p, ctypes.c_uint, ctypes.c_void_p]
    rm.RmGetList.argtypes = [ctypes.c_ulong, ctypes.POINTER(ctypes.c_uint),
                             ctypes.POINTER(ctypes.c_uint), ctypes.POINTER(ProcessInfo),
                             ctypes.POINTER(ctypes.c_bool)]
    rm.RmEndSession.argtypes = [ctypes.c_ulong]
    return rm


def holders(path):
    """[(pid, name, kind)] of processes holding `path`; raises RuntimeError if the API failed."""
    rm = restart_manager()
    if rm is None:
        raise RuntimeError("no Windows Restart Manager on this platform")
    session = ctypes.c_ulong()
    key = ctypes.create_unicode_buffer(CCH_RM_SESSION_KEY + 1)
    rc = rm.RmStartSession(ctypes.byref(session), 0, key)
    if rc:
        raise RuntimeError("RmStartSession failed with win32 error %d" % rc)
    try:
        files = (ctypes.c_wchar_p * 1)(path)
        rc = rm.RmRegisterResources(session, 1, files, 0, None, 0, None)
        if rc:
            raise RuntimeError("RmRegisterResources failed with win32 error %d" % rc)

        need = ctypes.c_uint()
        got = ctypes.c_uint()
        reboot = ctypes.c_bool()
        rc = rm.RmGetList(session, ctypes.byref(need), ctypes.byref(got), None,
                          ctypes.byref(reboot))
        if rc not in (0, ERROR_MORE_DATA):
            raise RuntimeError("RmGetList failed with win32 error %d" % rc)
        if not need.value:
            return []
        buf = (ProcessInfo * need.value)()
        got = ctypes.c_uint(need.value)
        rc = rm.RmGetList(session, ctypes.byref(need), ctypes.byref(got), buf,
                          ctypes.byref(reboot))
        if rc:
            raise RuntimeError("RmGetList (second call) failed with win32 error %d" % rc)
        return [(info.ProcessId, info.AppName or "(unnamed)",
                 APP_TYPES.get(info.ApplicationType, "type %d" % info.ApplicationType))
                for info in buf[:got.value]]
    finally:
        rm.RmEndSession(session)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("path", help="the file you want named a holder of")
    ap.add_argument("--wait", type=float, default=0.0,
                    help="poll this many seconds for the file to be released")
    ap.add_argument("--quiet", action="store_true", help="only the verdict line")
    a = ap.parse_args()

    deadline = time.monotonic() + a.wait
    while True:
        try:
            found = holders(a.path)
        except RuntimeError as exc:
            print("cannot ask: %s" % exc)
            return 2
        if not found:
            if not a.quiet:
                print("no process holds %s" % a.path)
            return 0
        if time.monotonic() >= deadline:
            if not a.quiet:
                print("%d process(es) hold %s:" % (len(found), a.path))
                for pid, name, kind in found:
                    print("   pid %-7d %-30s %s" % (pid, name, kind))
            else:
                print("held by: %s" % ", ".join("pid %d %s" % (p, n) for p, n, _ in found))
            return 1
        time.sleep(0.5)


if __name__ == "__main__":
    sys.exit(main())
