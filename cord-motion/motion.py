"""Cord Motion • floating camera and hands-free Windows controller."""
import time,threading,sys,traceback
import tkinter as tk
from PIL import Image,ImageTk
from controls import Control,classify
from tracking import Bridge
from windows import Windows,held
from overlay import Overlay,round_window
from studio import BG as INK,TEXT as WHITE,MINT as GREEN,SOFT as DIM,top,footer,viewport,decorate
import numpy as np
import cv2
from camera_support.camera import Camera,list_cameras,default_camera
from camera_support.models import model_path

BLUE='#202B41'

class FullFrameCamera(Camera):
    def _fit(self,frame):
        # If a driver substitutes a different aspect ratio, keep all of it.
        h,w=frame.shape[:2]
        if (w,h)==(640,360):return frame
        scale=min(640/w,360/h)
        out=np.zeros((360,640,3),np.uint8)
        nw,nh=round(w*scale),round(h*scale)
        x,y=(640-nw)//2,(360-nh)//2
        out[y:y+nh,x:x+nw]=cv2.resize(frame,(nw,nh))
        return out

def visible_pose(points):
    # Off-frame fingertips may be inferred by MediaPipe. Don't use those
    # inferred pinches, palm holds or finger poses for discrete actions.
    pose=classify(points)
    if any(not (0<=points[i][0]<=1 and 0<=points[i][1]<=1) for i in (4,8,12,16,20)):
        pose.estimated=True
    return pose

class Stream:
    def __init__(self):
        self.done=threading.Event()
        self.frame=None
        self.error=''
        self.name='Opening webcam'
        self.thread=threading.Thread(target=self.run,daemon=True)
        self.thread.start()

    def run(self):
        cam=detector=None
        try:
            import mediapipe as mp
            from mediapipe.tasks.python import vision as v,BaseOptions
            cams=list_cameras()
            idx=default_camera(cams)
            self.name=next((c.name for c in cams if c.index==idx),'Camera '+str(idx))
            detector=v.HandLandmarker.create_from_options(v.HandLandmarkerOptions(
                base_options=BaseOptions(model_asset_path=str(model_path('hands'))),
                running_mode=v.RunningMode.VIDEO,num_hands=2,min_hand_detection_confidence=.45,
                min_hand_presence_confidence=.42,min_tracking_confidence=.4))
            cam=FullFrameCamera(idx,640,360,30)
            bridge=Bridge()
            if not cam.open(): raise RuntimeError(cam.error)
            cam.start()
            seq=ts=-1
            while not self.done.is_set():
                frame,n,stamp=cam.latest()
                if cam.error: raise RuntimeError(cam.error)
                if n==seq or frame is None:
                    self.done.wait(.004)
                    continue
                seq=n
                ts=max(ts+1,int(stamp*1000))
                rgb=cv2.cvtColor(cv2.flip(frame,1),cv2.COLOR_BGR2RGB)
                # Leave space for the landmark model to fit a hand across the frame edge.
                padded=cv2.copyMakeBorder(rgb,36,36,64,64,cv2.BORDER_REPLICATE)
                result=detector.detect_for_video(mp.Image(image_format=mp.ImageFormat.SRGB,data=padded),ts)
                hands=[[(p.x*1.2-.1,p.y*1.2-.1) for p in hand] for hand in result.hand_landmarks]
                poses=bridge.update(rgb,hands,[visible_pose(p) for p in hands],stamp)
                self.frame=(n,stamp,poses,decorate(rgb,hands,poses))
        except Exception as ex:
            self.error=str(ex) or 'Camera unavailable'
            traceback.print_exc()
        finally:
            if cam:cam.stop()
            if detector:detector.close()

class Panel:
    def __init__(self,root,practice):
        self.root=root
        root.title('Cord Motion')
        root.overrideredirect(True)
        root.geometry('+%d+48'%max(0,root.winfo_screenwidth()-412))
        root.configure(bg=INK)
        self.overlay=Overlay(root)
        root.attributes('-topmost',True)
        self.g=Control()
        self.win=Windows(practice)
        self.practice=practice
        self.last=-1
        self.pressed=self.small=self.last_active=False
        self.studio=self.f9=False
        self.mode='PAUSED'
        self.text='Opening webcam'
        self.cache=None
        self.raw=np.zeros((360,640,3),np.uint8)
        self.raw[:]=(15,24,44)
        for x in range(30,640,20):
            for y in range(10,360,20):cv2.circle(self.raw,(x,y),1,(46,67,91),-1)
        for i in range(3):
            cv2.ellipse(self.raw,(320,180),(51,51),120*i,0,84,(83,234,255),5,cv2.LINE_AA)
        cv2.circle(self.raw,(320,180),25,(81,120,255),3,cv2.LINE_AA)
        cv2.circle(self.raw,(320,180),8,(255,255,255),-1,cv2.LINE_AA)
        self.until=0
        self.notice=''
        self.size=None
        def label(parent,text,sz=10,fg=WHITE):
            return tk.Label(parent,text=text,font=('Segoe UI',-round(sz*1.4),'bold'),anchor='w',fg=fg,bg=INK,bd=0)
        self.head=tk.Frame(root,bg=INK)
        self.head.pack(fill='x',padx=8)
        self.title=tk.Label(self.head,bd=0,bg=INK)
        self.title.pack(side='left')
        for icon,cb in [('×',self.close),('⋯',self.resize)]:
            b=label(self.head,icon,13,DIM)
            b.configure(cursor='hand2',padx=5)
            b.pack(side='right')
            b.bind('<Button-1>',lambda e,fn=cb:fn())
            b.bind('<Enter>',lambda e:e.widget.configure(fg=WHITE))
            b.bind('<Leave>',lambda e:e.widget.configure(fg=DIM))
        self.video=tk.Label(root,bd=0,highlightthickness=0,bg=INK)
        self.video.pack(padx=8)
        self.status=tk.Label(root,bd=0,bg=INK)
        self.status.pack(padx=8)
        self.image(self.raw)
        for w in (self.video,self.head,self.title):
            w.configure(cursor='fleur')
            w.bind('<ButtonPress-1>',self.grab)
            w.bind('<B1-Motion>',self.move)
        self.details=tk.Frame(root,bg=INK)
        self.details.pack(fill='x',padx=10,pady=(0,10))
        self.info=label(self.details,'Hold a V sign for 1 second to start',9,DIM)
        self.info.pack(fill='x',pady=(0,8))
        row=tk.Frame(self.details,bg=INK)
        row.pack(fill='x')
        def btn(title,cb):
            return tk.Button(row,text=title,command=cb,font=('Segoe UI',-14,'bold'),bg=BLUE,fg=WHITE,
                        activebackground=GREEN,activeforeground=INK,bd=0,padx=10,pady=6,cursor='hand2')
        self.start=btn('Start   F8',self.toggle)
        self.start.configure(bg=GREEN,fg=INK)
        self.start.pack(side='left',fill='x',expand=True)
        btn('Gestures',self.help).pack(side='left',padx=6)
        self.studio_btn=btn('Studio',self.film)
        self.studio_btn.pack(side='left')
        self.guide=tk.Frame(self.details,bg=INK)
        for key,value in [('F9','Toggle studio size'),('V sign','Start'),('Closed fist','Pause'),('Index finger','Move pointer'),('Pinch and release','Click'),('Hold pinch, move','Drag'),('Two fingers together','Scroll up / down'),('Two palms apart / in','Zoom in / out'),('Wave right / left','Next / previous'),('Hold palm 1.35s','Minimize')]:
            line=tk.Frame(self.guide,bg=INK)
            line.pack(fill='x')
            label(line,key,9,DIM).pack(side='left')
            label(line,value,9).pack(side='right')
        self.tabs=tk.BooleanVar()
        tk.Checkbutton(self.guide,text='Palm closes browser tab instead',variable=self.tabs,bg=INK,fg=WHITE,
                    selectcolor=BLUE,activebackground=INK,activeforeground=GREEN,anchor='w').pack(fill='x',pady=6)
        root.bind('<Configure>',self.shape)
        root.protocol('WM_DELETE_WINDOW',self.close)
        root.bind('<Escape>',lambda e:self.close())
        root.report_callback_exception=self.failure
        self.s=Stream()
        root.after_idle(self.fit)
        root.after(12,self.tick)

    def shape(self,ev):
        if ev.widget==self.root and self.size!=(ev.width,ev.height):
            self.size=(ev.width,ev.height)
            round_window(self.root)

    def resize(self):
        self.small=not self.small
        self.cache=None
        if self.small:self.details.pack_forget()
        else:self.details.pack(fill='x',padx=10,pady=(0,10))
        self.image(self.raw)
        self.root.after_idle(self.fit)

    def grab(self,e):
        self.offset=e.x_root-self.root.winfo_x(),e.y_root-self.root.winfo_y()

    def move(self,e):
        self.position(e.x_root-self.offset[0],e.y_root-self.offset[1])

    def position(self,x,y):
        x=max(0,min(self.root.winfo_screenwidth()-self.root.winfo_width(),x))
        y=max(0,min(self.root.winfo_screenheight()-self.root.winfo_height()-44,y))
        self.root.geometry(f'+{x}+{y}')

    def fit(self):
        self.root.update_idletasks()
        self.position(self.root.winfo_x(),self.root.winfo_y())

    def film(self):
        self.studio=not self.studio
        self.studio_btn.config(text='Compact' if self.studio else 'Studio')
        self.image(self.raw)
        self.root.after_idle(self.fit)

    def chrome(self):
        w=480 if self.studio else (320 if self.small else 368)
        key=w,self.mode,self.text
        if self.cache!=key:
            self.cache=key
            self.header=ImageTk.PhotoImage(top(w-60,self.mode))
            self.title.config(image=self.header)
            self.foot=ImageTk.PhotoImage(footer(w,self.text,self.studio,self.mode))
            self.status.config(image=self.foot)
        return w

    def image(self,rgb):
        self.raw=rgb
        w=self.chrome()
        out=viewport(rgb,w,self.g.progress,self.text,time.perf_counter())
        self.photo=ImageTk.PhotoImage(out)
        self.video.configure(image=self.photo)

    def help(self):
        if self.guide.winfo_ismapped():self.guide.pack_forget()
        else:self.guide.pack(fill='x',pady=(8,0))
        self.root.after_idle(self.fit)

    def toggle(self):
        if not self.s.frame or self.s.error:return
        self.win.release()
        self.g.toggle(time.perf_counter())
        self.g.require_release=not self.g.active
        self.until=0

    def close(self):
        self.win.release()
        self.s.done.set()
        self.root.destroy()

    def restart(self):
        self.s.done.set()
        self.s.thread.join(1)
        self.last=-1
        self.mode='PAUSED'
        self.text='Opening webcam'
        self.chrome()
        self.start.config(text='Start   F8',command=self.toggle)
        self.s=Stream()
        self.root.after(20,self.tick)

    def failure(self,*args):
        traceback.print_exception(*args)
        self.close()

    def consume(self,t,hands):
        was=self.g.palm
        events=self.g.update(hands,t)
        if self.g.palm is not None and was!=self.g.palm:self.win.track_target()
        self.win.tabs=self.tabs.get()
        for event in events:
            msg=self.win.send(event)
            if msg=='Input blocked':
                self.notice=msg
                self.until=t+.45
                continue
            action={'click':'Click','down':'Drag','up':'Drop','zoom':self.g.status,'scroll':self.g.status,
                    'media':self.g.status,'hide':('Minimize' if self.practice else msg or 'Minimize')}.get(event[0])
            if action:
                self.overlay.feedback(action,t)
                self.notice=action
                self.until=t+.55

    def display(self,t):
        active=self.g.active
        if self.last_active!=active:
            self.last_active=active
            if self.small!=active:self.resize()
        self.mode=('PRACTICE' if self.practice else 'LIVE') if active else 'PAUSED'
        status=self.g.status
        if status=='Hold palm':
            status='Hold to minimize'
            if self.tabs.get() and self.win.target and self.win.target[1] in ('chrome.exe','msedge.exe','firefox.exe','brave.exe','opera.exe','vivaldi.exe'):
                status='Hold to close tab'
        self.overlay.draw(t,self.g,status,self.practice)
        text=self.notice if active and t<self.until else status
        self.text=text
        self.chrome()
        self.info.config(text='Fist or F8 to pause' if active else 'Hold a V sign for 1 second to start')
        self.start.config(text='Pause   F8' if active else 'Start   F8')

    def tick(self):
        t=time.perf_counter()
        f9=held(120)
        if f9 and not self.f9:self.film()
        self.f9=f9
        key=held(119)
        if key and not self.pressed:self.toggle()
        self.pressed=key
        data=self.s.frame
        if self.s.error or (data and t-data[1]>.32):
            self.win.release()
            if self.g.active:self.g.toggle(t)
            self.g.wake=None
            self.g.progress=0
            self.display(t)
            self.overlay.clear()
            self.text='Waiting for camera'
            self.chrome()
            if self.s.error:
                if self.small:self.resize()
                self.mode='OFFLINE'
                self.chrome()
                self.start.config(text='Restart',command=self.restart)
                self.info.config(text='Close other camera apps and restart.')
                return
        elif data:
            n,stamp,hands,img=data
            if n!=self.last:
                self.last=n
                self.consume(t,hands)
                self.display(t)
                self.image(img)
            else:self.display(t)
        self.root.after(15,self.tick)

if __name__=='__main__':
    root=tk.Tk()
    panel=Panel(root,'--practice' in sys.argv)
    try:root.mainloop()
    finally:
        panel.win.release()
        panel.s.done.set()
        panel.s.thread.join(2)
