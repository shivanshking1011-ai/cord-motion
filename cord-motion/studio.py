"""Camera graphics and dynamic chrome for Cord Motion."""
import math,time
from functools import lru_cache
from pathlib import Path
import cv2
import numpy as np
from PIL import Image,ImageDraw,ImageFont
from controls import ZONE

BG='#090D17'
TEXT='#F5F7FF'
SOFT='#99ABC6'
CYAN='#53EAFF'
MINT='#65FFBD'
VIOLET='#C09AFF'
PINK='#FF629E'
GOLD='#FFBD56'
LINKS=[(0,5),(5,9),(9,13),(13,17),(17,0)]+[(j,j+1) for j in range(20) if j%4 or not j]
TRIANGLES=((0,1,5),(1,2,5),(0,5,9),(0,9,13),(0,13,17))

def accent(s):
    s=s.lower()
    if 'scroll' in s:return '#FFE569'
    if 'drag' in s or s in ('pinch','drop','released','tracking edge'):return GOLD
    if 'zoom' in s or 'start' in s:return MINT
    if 'track' in s or 'palm' in s or 'minimiz' in s or 'tab' in s:return VIOLET
    if 'pause' in s:return SOFT
    return CYAN

def rgb(c):
    return tuple(bytes.fromhex(c[1:]))

def blend(a,b,p):
    return tuple(round(x+(y-x)*p) for x,y in zip(rgb(a),rgb(b)))

@lru_cache(30)
def font(size,name='segoeuib'):
    return ImageFont.truetype(str(Path('C:/Windows/Fonts')/(name+'.ttf')),size)

@lru_cache(10)
def mask(size,r):
    m=Image.new('L',(size[0]*2,size[1]*2))
    ImageDraw.Draw(m).rounded_rectangle((0,0,m.width-1,m.height-1),2*r,fill=255)
    return m.resize(size,Image.Resampling.LANCZOS)

def decorate(rgb_frame,hands,poses):
    """Draw the actual landmark mesh in camera coordinates before resampling."""
    t=time.perf_counter()
    if hands:
        layer=np.zeros_like(rgb_frame)
        cores=[]
        dual=len(poses)==2 and all(p.palm for p in poses)
        if dual:
            a,b=[(int(p.center[0]*640),int(p.center[1]*360)) for p in poses]
            cv2.line(layer,a,b,rgb(MINT),3,cv2.LINE_AA)
            for i in range(7):
                u=(i+t*1.6)%7/7
                pt=tuple(int(x*(1-u)+y*u) for x,y in zip(a,b))
                cv2.circle(layer,pt,4,(255,255,255),-1,cv2.LINE_AA)
        for hand,p in zip(hands,poses):
            pts=np.array([(round(x*640),round(y*360)) for x,y in hand],np.int32)
            shade=MINT if dual or p.peace else VIOLET if p.palm else '#FFE569' if p.scroll else GOLD if p.gap<.35 or p.estimated else CYAN
            tint=rgb(shade)
            for i,tri in enumerate(TRIANGLES):
                cv2.fillConvexPoly(layer,pts[list(tri)],tuple(int(v*(.12+.04*i)) for v in tint))
            for a,b in LINKS:
                cv2.line(layer,pts[a],pts[b],tint,3,cv2.LINE_AA)
            for a in (5,9,13,17):
                cv2.line(layer,pts[0],pts[a],tint,1,cv2.LINE_AA)
            for i,pt in enumerate(pts):
                cv2.circle(layer,pt,6 if i in (4,8,12,16,20) else 4,tint,-1,cv2.LINE_AA)
            for index in ([4,8] if p.gap<.35 else [8,12] if p.scroll else [8]):
                angle=int(t*95)%360
                for j in range(3):
                    cv2.ellipse(layer,pts[index],(15,15),angle+120*j,0,78,tint,2,cv2.LINE_AA)
            cores.append((pts,tint))
        glow=cv2.resize(layer,(160,90),interpolation=cv2.INTER_AREA)
        glow=cv2.GaussianBlur(glow,(9,9),2.0)
        cv2.addWeighted(rgb_frame,1.,cv2.resize(glow,(640,360)),1.45,0,rgb_frame)
        cv2.addWeighted(rgb_frame,1.,layer,.68,0,rgb_frame)
        for pts,tint in cores:
            for i,j in LINKS:cv2.line(rgb_frame,pts[i],pts[j],tint,2,cv2.LINE_AA)
            for i,pt in enumerate(pts):
                cv2.circle(rgb_frame,pt,3 if i in (4,8,12,16,20) else 2,(255,255,255),-1,cv2.LINE_AA)
    if not poses or (len(poses)==1 and poses[0].pointing):
        tint=rgb(CYAN)
        if poses and poses[0].estimated:
            tint=rgb(GOLD)
            x,y=poses[0].tip
            cv2.circle(rgb_frame,(int(640*x),int(360*y)),14,tint,3,cv2.LINE_AA)
        for x,dx in ((ZONE[0],1),(ZONE[2],-1)):
            for y,dy in ((ZONE[1],1),(ZONE[3],-1)):
                a,b=round(x*640),round(y*360)
                pts=np.array([(a+dx*19,b),(a,b),(a,b+dy*19)],np.int32)
                cv2.polylines(rgb_frame,[pts],False,(15,25,40),5,cv2.LINE_AA)
                cv2.polylines(rgb_frame,[pts],False,tint,3,cv2.LINE_AA)
    return rgb_frame

def top(width,mode):
    # Render the brand twice size for crisp curves.
    pic=Image.new('RGB',(width*2,88),BG)
    d=ImageDraw.Draw(pic)
    for i,c in enumerate((CYAN,'#8697FF',VIOLET)):
        x=24+14*i
        d.polygon([(x,61),(x+12,61),(x+28,27),(x+16,27)],fill=c)
    d.text((90,42),'CORD',font=font(29,'seguibl'),anchor='lm',fill=TEXT)
    d.text((178,42),'MOTION',font=font(29,'seguibl'),anchor='lm',fill=CYAN)
    right=width*2-6
    tint={'LIVE':MINT,'PRACTICE':VIOLET,'PAUSED':SOFT,'OFFLINE':PINK}[mode]
    left=right-(152 if mode=='PRACTICE' else 138)
    d.rounded_rectangle((left,22,right,66),22,fill=blend(BG,tint,.13))
    d.ellipse((left+14,38,left+26,50),fill=tint)
    d.text(((left+right)//2+13,43),mode,font=font(22,'consolab'),anchor='mm',fill=tint)
    return pic.resize((width,44),Image.Resampling.LANCZOS)

top=lru_cache(16)(top)

@lru_cache(48)
def footer(w,text,large,mode):
    h=56 if large else 46
    out=Image.new('RGB',(w,h),BG)
    d=ImageDraw.Draw(out)
    tint=accent(text)
    size=23 if large else 18
    cy=h//2
    for j in range(4):
        extent=(5,11,8,4)[j]
        x=6+j*5
        d.rounded_rectangle((x,cy-extent,x+2,cy+extent),1,fill=tint)
    d.text((35,cy-1),text,font=font(size),anchor='lm',fill=TEXT)
    hint='F9   COMPACT' if large else 'F9   STUDIO'
    if large and mode in ('LIVE','PRACTICE'):
        for j in range(9):
            x=w-75+8*j
            d.polygon([(x,cy+6),(x+4,cy+6),(x+9,cy-6),(x+5,cy-6)],fill=blend(BG,tint,.12+.1*j))
    elif d.textlength(text,font=font(size))<w-125:
        d.text((w-6,cy),hint,font=font(12,'consolab'),anchor='rm',fill=SOFT)
    return out

def viewport(frame,w,progress,status,t):
    h=w*9//16
    image=Image.fromarray(cv2.resize(frame,(w,h),interpolation=cv2.INTER_AREA))
    out=Image.new('RGB',(w,h),BG)
    out.paste(image,(0,0),mask((w,h),14))
    d=ImageDraw.Draw(out)
    tint=accent(status)
    d.rounded_rectangle((0,0,w-1,h-1),14,outline=blend(BG,tint,.46))
    # Small motion cues stay on the camera tile, never in the click target.
    if status in ('Scroll up','Scroll down','Next track','Previous track','Zoom in','Zoom out'):
        phase=(t*2)%1
        dx,dy={'Scroll up':(0,-1),'Scroll down':(0,1),'Next track':(1,0),'Previous track':(-1,0),
               'Zoom in':(1,0),'Zoom out':(-1,0)}[status]
        for side in ((-1,1) if status.startswith('Zoom') else (1,)):
            for i in range(3):
                off=(i-1+phase)*12
                x=(w//2+side*int(w*.34) if status.startswith('Zoom') else w-35)+dx*off*side
                y=h//2+dy*off
                path=[(x-dx*side*6+dy*k*8,y-dy*6+dx*k*8) for k in (-1,1)]
                path.insert(1,(x,y))
                d.line(path,fill=BG,width=6)
                d.line(path,fill=tint,width=3)
    if progress:
        d.rounded_rectangle((15,h-13,w-16,h-7),3,fill=BG)
        d.rounded_rectangle((16,h-12,16+max(4,int((w-33)*progress)),h-8),2,fill=tint)
    return out
