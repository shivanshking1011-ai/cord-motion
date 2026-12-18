"""Click-through Windows desktop feedback. This layer never injects input."""
import ctypes as C
from ctypes import wintypes as W
from collections import deque
from math import hypot, cos, sin, tau
from tkinter import Toplevel, Canvas
from windows import u
from studio import accent,blend

KEY='#030107'
AQUA='#5feaff'
AMBER='#ffb04a'
PURPLE='#c19aff'
GREEN='#63f6c6'
INK='#0b1020'
WHITE='#f2f7ff'

u.GetAncestor.argtypes=[W.HWND,W.UINT]
u.GetAncestor.restype=W.HWND
u.GetWindowLongW.argtypes=[W.HWND,C.c_int]
u.SetWindowLongW.argtypes=[W.HWND,C.c_int,W.LONG]
u.SetWindowPos.argtypes=[W.HWND,W.HWND,C.c_int,C.c_int,C.c_int,C.c_int,W.UINT]
u.SetWindowRgn.argtypes=[W.HWND,W.HANDLE,W.BOOL]
gdi=C.WinDLL('gdi32')
gdi.CreateRoundRectRgn.restype=W.HANDLE
gdi.DeleteObject.argtypes=[W.HANDLE]

def handle(win):
    return u.GetAncestor(win.winfo_id(),2)

def round_window(win):
    w,h=win.winfo_width(),win.winfo_height()
    if w<10 or h<10: return
    region=gdi.CreateRoundRectRgn(0,0,w+1,h+1,26,26)
    if region and not u.SetWindowRgn(handle(win),region,True):
        gdi.DeleteObject(region)

class Overlay:
    def __init__(self,root):
        self.w,self.h=u.GetSystemMetrics(0),u.GetSystemMetrics(1)
        self.win=Toplevel(root,takefocus=False,bg=KEY)
        self.win.withdraw()
        self.win.overrideredirect(True)
        self.win.geometry(f'{self.w}x{self.h}+0+0')
        self.win.attributes('-transparentcolor',KEY)
        self.c=Canvas(self.win,bg=KEY,highlightthickness=0,bd=0,takefocus=False)
        self.c.pack(fill='both',expand=True)
        self.win.update_idletasks()
        self.hwnd=handle(self.win)
        self.set_flags()
        self.win.deiconify()
        self.win.update_idletasks()
        self.hwnd=handle(self.win)
        self.set_flags()
        u.SetWindowPos(self.hwnd,-1,0,0,self.w,self.h,0x0010|0x0040)
        self.points=deque(maxlen=18)
        self.last=0
        self.until=0
        self.pulse=-10
        self.label=''
        self.origin=None
        self.key=None
        self.visible=False

    def set_flags(self):
        # Layered + transparent + no activate + tool window
        flags=u.GetWindowLongW(self.hwnd,-20)|0x080800a0
        u.SetWindowLongW(self.hwnd,-20,flags)
        if u.GetWindowLongW(self.hwnd,-20)&0x080800a0!=0x080800a0:
            self.win.destroy()
            raise RuntimeError('Cannot enable click-through overlay')

    def clear(self):
        self.c.delete('all')
        self.points.clear()
        self.origin=None
        self.key=None
        self.visible=False
        self.until=0
        self.pulse=-10

    def feedback(self,what,t):
        self.until=t+.75
        self.label=what
        if what in ('Click','Drop'):
            self.pulse=t

    def banner(self,text,progress,practice):
        key=(text,round(progress*60),practice)
        if key==self.key:return
        self.key=key
        c=self.c
        c.delete('badge')
        if not text: return
        tint=accent(text)
        caption=('PRACTICE    /    ' if practice else '')+text.upper()
        cx=self.w//2
        tid=c.create_text(cx+14,41,text=caption,font=('Segoe UI',-17,'bold'),fill=WHITE,tags='badge')
        x1,_,x2,_=c.bbox(tid)
        left=x1-50
        right=x2+23
        for width,shade in [(54,tint),(50,INK)]:
            c.create_line(left+24,41,right-24,41,width=width,fill=shade,capstyle='round',tags='badge')
        c.tag_raise(tid)
        # A small segmented action glyph sits beside the label.
        for i in range(3):
            x=left+13+i*6
            c.create_line(x,48,x+7,34,fill=tint,width=3,tags='badge')
        if progress>0:
            c.create_line(left+22,60,left+22+(right-left-44)*progress,60,width=3,fill=tint,tags='badge')

    def draw(self,t,g,status,practice):
        if not g.active and not g.progress:
            if self.visible:self.clear()
            return
        self.visible=True
        note=self.label if t<self.until and not g.progress else status
        if note in ('Pointing','Point to move','Show your hand','Lower palm to reset'):
            note=''
        self.banner(note,g.progress,practice)
        if t-self.last<.016:return
        self.last=t
        c=self.c
        c.delete('pointer')
        phase=(t-self.pulse)/.42
        if 0<=phase<1 and self.origin:
            px,py=self.origin
            ink=AMBER if self.label=='Drop' else AQUA
            for i in range(12):
                a=tau*i/12+.21
                r=19+(1-(1-phase)**2)*(26+10*(i%2))
                end=r+max(1,12*(1-phase))
                c.create_line(px+r*cos(a),py+r*sin(a),px+end*cos(a),py+end*sin(a),
                              fill=ink,width=1+int(3*(1-phase)),tags='pointer')
            rr=15+29*phase
            c.create_oval(px-rr,py-rr,px+rr,py+rr,width=2,outline=ink,tags='pointer')
        if not g.active or not g.xy or (t-g.last_point>.32 and not g.pinch and phase>=1):
            self.points.clear()
            return
        x,y=g.xy[0]*(self.w-1),g.xy[1]*(self.h-1)
        if phase>=1 or self.origin is None:self.origin=(x,y)
        if not self.points or hypot(x-self.points[-1][0],y-self.points[-1][1])>2:
            self.points.append((x,y,t))
        while self.points and t-self.points[0][2]>.26:self.points.popleft()
        tint=AMBER if g.pinch or status=='Tracking edge' else AQUA
        pts=list(self.points)
        # A tapered comet tail has a bright core and a separate orbit of particles.
        for (px,py,ts),(qx,qy,_) in zip(pts,pts[1:]):
            dist=hypot(qx-px,qy-py)
            if dist>self.w*.23 or dist<1:continue
            k=max(0,1-(t-ts)/.26)
            shade='#%02x%02x%02x'%blend('#8061ff',tint,k)
            c.create_line(px,py,qx,qy,fill=shade,width=1+int(k*5),capstyle='round',tags='pointer')
            if k>.4:c.create_line(px,py,qx,qy,fill=WHITE,width=1,tags='pointer')
            off=sin(ts*34)*10
            dx=px+(py-qy)*off/dist
            dy=py+(qx-px)*off/dist
            c.create_oval(dx-2,dy-2,dx+2,dy+2,outline='',fill=shade,tags='pointer')
        radius=19 if g.drag else (11 if g.pinch else 15)
        for width,shade in ((5,INK),(2,tint)):
            c.create_oval(x-radius,y-radius,x+radius,y+radius,outline=shade,width=width,tags='pointer')
        outer=radius+6
        for j in range(3):
            angle=j*120+int(t*(170 if g.drag else 58))
            c.create_arc(x-outer,y-outer,x+outer,y+outer,style='arc',start=angle,
                         extent=42 if not g.pinch else 77,width=3,outline=tint,tags='pointer')
        c.create_oval(x-3,y-3,x+3,y+3,outline=INK,fill=WHITE,tags='pointer')
