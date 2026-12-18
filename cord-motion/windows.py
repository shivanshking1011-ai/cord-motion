"""Windows input adapter. Only dispatch while the controller is armed."""
import ctypes as C
from ctypes import wintypes as W
import os

u=C.WinDLL("user32",use_last_error=True)
k=C.WinDLL("kernel32",use_last_error=True)
u.GetForegroundWindow.restype=W.HWND
u.GetWindowThreadProcessId.argtypes=[W.HWND,C.POINTER(W.DWORD)]
u.GetClassNameW.argtypes=[W.HWND,W.LPWSTR,C.c_int]
u.ShowWindowAsync.argtypes=[W.HWND,C.c_int]
k.OpenProcess.restype=W.HANDLE
k.QueryFullProcessImageNameW.argtypes=[W.HANDLE,W.DWORD,W.LPWSTR,C.POINTER(W.DWORD)]
k.CloseHandle.argtypes=[W.HANDLE]
u.GetAsyncKeyState.restype=C.c_short
u.SetProcessDPIAware()

def held(key):
    return bool(u.GetAsyncKeyState(key)&0x8000)

def foreground():
    hwnd=u.GetForegroundWindow()
    pid=W.DWORD()
    u.GetWindowThreadProcessId(hwnd,C.byref(pid))
    name=C.create_unicode_buffer(256)
    u.GetClassNameW(hwnd,name,256)
    if not hwnd or pid.value in (0,os.getpid()) or name.value in ('Progman','WorkerW','Shell_TrayWnd','Shell_SecondaryTrayWnd'):
        return None,''
    handle=k.OpenProcess(0x1000,False,pid)
    if not handle: return None,''
    try:
        path=C.create_unicode_buffer(1024)
        size=W.DWORD(1024)
        if not k.QueryFullProcessImageNameW(handle,0,path,C.byref(size)): return None,''
        return hwnd,os.path.basename(path.value).lower()
    finally:
        k.CloseHandle(handle)

class Windows:
    def __init__(self,practice=False):
        self.practice=practice
        self.pressed=False
        self.tabs=False
        self.target=None

    def track_target(self):
        self.target=foreground()

    def release(self):
        if self.pressed:
            u.mouse_event(4,0,0,0,0)
            self.pressed=False

    def send(self,event):
        op,*args=event
        if self.practice: return 'Practice  /  '+op if op!='move' else None
        if op=='up':
            self.release()
            return
        if any(held(key) for key in (16,17,18,91,92)): return 'Input blocked'
        if op=='move':
            u.SetCursorPos(*(round(z*(u.GetSystemMetrics(i)-1)) for i,z in enumerate(args)))
        elif op in ('click','down') and not held(1):
            u.mouse_event(2,0,0,0,0)
            self.pressed=True
            if op=='click': self.release()
        elif op=='media':
            code=176 if args[0]>0 else 177
            u.keybd_event(code,0,1,0)
            u.keybd_event(code,0,3,0)
        elif op=='scroll':
            u.mouse_event(0x800,0,0,120*args[0],0)
        elif op=='zoom':
            u.keybd_event(17,0,0,0)
            try: u.mouse_event(0x800,0,0,120*args[0],0)
            finally: u.keybd_event(17,0,2,0)
        elif op=='hide':
            hwnd,name=foreground()
            if not hwnd or self.target!=(hwnd,name): return 'Focus a window first'
            if self.tabs and name in {'chrome.exe','msedge.exe','firefox.exe','brave.exe','opera.exe','vivaldi.exe'}:
                u.keybd_event(17,0,0,0)
                try:
                    u.keybd_event(87,0,0,0)
                    u.keybd_event(87,0,2,0)
                finally: u.keybd_event(17,0,2,0)
                return 'Close tab sent'
            u.ShowWindowAsync(hwnd,6)
            return 'Minimized'
