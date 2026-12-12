"""Yerel kullanıcı yapılandırmasının erişim sınırı."""
import os
import re
import stat


def is_reparse(stat_result):
    return bool(getattr(stat_result, "st_file_attributes", 0) & 0x400)


def verify_private(path, *, directory=False):
    info = path.lstat()
    expected = stat.S_ISDIR if directory else stat.S_ISREG
    if not expected(info.st_mode) or is_reparse(info) or not directory and info.st_nlink != 1:
        raise ValueError("LOCAL_SETTINGS_PERMISSIONS")
    if os.name == "nt":
        _verify_windows_acl(path)
    elif info.st_uid != os.geteuid() or stat.S_IMODE(info.st_mode) & 0o077:
        raise ValueError("LOCAL_SETTINGS_PERMISSIONS")


def _verify_windows_acl(path):
    import ctypes as c
    from ctypes import wintypes as w

    security = c.WinDLL("advapi32", use_last_error=True)
    kernel = c.WinDLL("kernel32", use_last_error=True)
    pointer = c.c_void_p

    def function(library, name, arguments, result=w.BOOL):
        api = getattr(library, name)
        api.argtypes, api.restype = arguments, result
        return api

    get_process = function(kernel, "GetCurrentProcess", [], w.HANDLE)
    close_handle = function(kernel, "CloseHandle", [w.HANDLE])
    free = function(kernel, "LocalFree", [pointer], pointer)
    open_token = function(security, "OpenProcessToken", [w.HANDLE, w.DWORD, c.POINTER(w.HANDLE)])
    token_info = function(security, "GetTokenInformation", [w.HANDLE, c.c_int, pointer, w.DWORD, c.POINTER(w.DWORD)])
    get_acl = function(security, "GetNamedSecurityInfoW", [w.LPWSTR, c.c_int, w.DWORD, c.POINTER(pointer),
        pointer, c.POINTER(pointer), pointer, c.POINTER(pointer)], w.DWORD)
    sid_to_text = function(security, "ConvertSidToStringSidW", [pointer, c.POINTER(w.LPWSTR)])
    equal_sid = function(security, "EqualSid", [pointer, pointer])
    descriptor_to_text = function(security, "ConvertSecurityDescriptorToStringSecurityDescriptorW",
                                  [pointer, w.DWORD, w.DWORD, c.POINTER(w.LPWSTR), pointer])

    token, needed = w.HANDLE(), w.DWORD()
    owner, dacl, descriptor = pointer(), pointer(), pointer()
    sid_text, acl_text = w.LPWSTR(), w.LPWSTR()
    error = ValueError("LOCAL_SETTINGS_PERMISSIONS")
    if not open_token(get_process(), 0x0008, c.byref(token)):
        raise error
    try:
        token_info(token, 1, None, 0, c.byref(needed))
        if not 1 <= needed.value <= 4096:
            raise error
        user = c.create_string_buffer(needed.value)
        if not token_info(token, 1, user, needed, c.byref(needed)):
            raise error
        user_sid = c.cast(user, c.POINTER(pointer))[0]
        if get_acl(str(path), 1, 5, c.byref(owner), None, c.byref(dacl), None, c.byref(descriptor)) != 0:
            raise error
        if not (owner and dacl and equal_sid(user_sid, owner) and sid_to_text(user_sid, c.byref(sid_text))
                and descriptor_to_text(descriptor, 1, 4, c.byref(acl_text), None)):
            raise error
        # DACL içinde yalnız kullanıcı, SYSTEM ve yerel yöneticiler erişim alabilir.
        if not re.fullmatch(r"D:[A-Z]*(?:\([^()]+\))+", acl_text.value):
            raise error
        trusted = {sid_text.value, "OW", "SY", "BA"}
        for ace in re.findall(r"\(([^()]+)\)", acl_text.value):
            kind, flags, _rights, _guid, _inherited, sid = ace.split(";")
            if kind != "D" and (kind != "A" or not (sid in trusted or sid == "CO" and "IO" in flags)):
                raise error
    finally:
        for allocation in (sid_text, acl_text, descriptor):
            if allocation:
                free(c.cast(allocation, pointer))
        close_handle(token)
