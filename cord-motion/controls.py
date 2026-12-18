"""Cord Motion gesture state machine. Coordinates are mirrored, normalized camera points."""
from collections import deque
from math import hypot
from dataclasses import dataclass

# The working area is expressed in mirrored, unpadded camera coordinates.
ZONE=(.29,.20,.71,.60)

def destination(tip):
    l,t,r,b=ZONE
    return clip((tip[0]-l)/(r-l)),clip((tip[1]-t)/(b-t))

def clip(x):
    return min(1., max(0., x))

def distance(a,b):
    return hypot((a[0]-b[0])*16/9, a[1]-b[1])

@dataclass
class Pose:
    tip: tuple
    center: tuple
    gap: float
    pointing: bool
    palm: bool
    peace: bool
    fist: bool
    scroll: bool = False
    estimated: bool = False

def classify(p):
    scale = max(.025, distance(p[0],p[9]), distance(p[5],p[17]))
    def straight(i):
        return (distance(p[i], p[0]) > distance(p[i-2], p[0]) + .16*scale and
                distance(p[i],p[i-3]) > .61*scale)
    index,middle,ring,little = [straight(i) for i in (8,12,16,20)]
    gap = distance(p[4],p[8])/scale
    palm = index and middle and ring and little and gap > .65 and p[12][1] < p[0][1]
    peace = (index and middle and not ring and not little and gap > .65
             and distance(p[8],p[12]) > .38*scale and p[8][1]<p[0][1])
    fist = not any((index,middle,ring,little)) and distance(p[8],p[0]) < .95*scale
    center = tuple(sum(p[i][j] for i in (0,5,9,13,17))/5 for j in (0,1))
    scroll = (index and middle and not ring and not little and gap > .45
              and distance(p[8],p[12]) <= .38*scale
              and max(p[8][1],p[12][1]) < p[0][1])
    return Pose(p[8],center,gap,index and not middle,palm,peace,fist,scroll)

class Control:
    def __init__(self):
        self.active = False
        self.status = 'Paused'
        self.progress = 0
        self.wake = None
        self.require_release=False
        self.block_until = 0
        self.reset()

    def reset(self):
        self.xy = self.pinch = self.drag = self.zoom = self.stop = None
        self.palm = self.anchor = None
        self.history = deque()
        self.last_point = self.last_seen = self.last_zoom = -100
        self.locked = False
        self.scroll_origin = None
        self.next_scroll = 0
        self.progress = 0

    def toggle(self,t):
        events = [('up',)] if self.drag else []
        self.active = not self.active
        self.reset()
        self.wake = None
        self.block_until = t+.35
        self.status = 'Point to move' if self.active else 'Paused'
        return events

    def update(self,hands,t):
        self.progress = 0
        if t < self.block_until:
            return []
        if any(h.estimated for h in hands) and (
                not self.active or len(hands)!=1 or not hands[0].pointing):
            hands=[]
        if not self.active:
            if self.require_release:
                if len(hands)==1 and hands[0].peace:
                    self.status='Lower V to reset'
                    return []
                self.require_release=False
            if len(hands)==1 and hands[0].peace:
                if self.wake is None: self.wake=t
                self.progress = clip((t-self.wake)/.9)
                self.status = 'Hold V to start'
                if self.progress >= 1: return self.toggle(t)
            else:
                self.wake=None
                self.status='Paused'
            return []
        if len(hands)==1 and hands[0].estimated:
            # Only bridge pointer motion. Never arm gestures from estimates.
            if (self.status in ('Pointing','Tracking edge') and self.xy is not None
                    and not self.pinch and t-self.last_point<=.16):
                self.status='Tracking edge'
                goal=destination(hands[0].tip)
                self.xy=tuple(x+max(-.065,min(.065,y-x)) for x,y in zip(self.xy,goal))
                return [('move',*self.xy)]
            hands=[]
        if len(hands)!=1 or not hands[0].scroll:
            self.scroll_origin = None
        if not hands:
            # A missed release must not become a click on reacquisition.
            if self.pinch and not self.drag:
                self.pinch=None
                self.last_point=-100
            self.palm=self.stop=None
            self.history.clear()
            self.status='Show your hand'
            if t-self.last_seen > .16:
                events=[('up',)] if self.drag else []
                self.reset()
                return events
            return []
        if self.pinch and t-self.last_seen>.20:
            release=bool(self.drag)
            self.reset()
            self.status='Point to move'
            return [('up',)] if release else []
        self.last_seen=t
        if len(hands)==2 and all(h.palm for h in hands):
            events=[('up',)] if self.drag else []
            self.drag=self.pinch=self.palm=self.stop=self.xy=None
            self.last_point=-100
            self.history.clear()
            self.locked=True
            span=distance(hands[0].center,hands[1].center)
            self.status='Zoom'
            if self.zoom is None: self.zoom=span
            if abs(span-self.zoom)>.09 and t-self.last_zoom>.11:
                step=1 if span>self.zoom else -1
                self.zoom=span
                self.last_zoom=t
                events.append(('zoom',step))
                self.status='Zoom in' if step>0 else 'Zoom out'
            return events
        self.zoom=None
        if len(hands)>1:
            events=[('up',)] if self.drag else []
            self.reset()
            self.status='Open both palms to zoom'
            return events
        h=hands[0]
        if (h.scroll or h.peace) and self.pinch:
            release=bool(self.drag)
            self.drag=self.pinch=None
            self.last_point=-100
            self.status='Released' if release else 'Point to move'
            return [('up',)] if release else []
        if h.scroll and self.pinch is None:
            # Keep the pointer over the user's chosen scroll target.
            self.palm=self.stop=None
            self.history.clear()
            self.last_point=-100
            self.locked=False
            if self.scroll_origin is None:
                self.scroll_origin=h.center[1]
                self.next_scroll=t+.12
            delta=self.scroll_origin-h.center[1]
            self.status='Scroll ready'
            if abs(delta)>.045:
                self.status='Scroll up' if delta>0 else 'Scroll down'
                if t>=self.next_scroll:
                    self.next_scroll=t+max(.07,.235-.9*abs(delta))
                    return [('scroll',1 if delta>0 else -1)]
            return []
        if h.palm:
            events=[('up',)] if self.drag else []
            self.drag=self.pinch=self.stop=self.xy=None
            self.last_point=-100
            if self.locked:
                self.status='Lower palm to reset'
                return events
            self.history.append((t,*h.center))
            while self.history and t-self.history[0][0]>.48: self.history.popleft()
            when,x,y=self.history[0]
            dx=h.center[0]-x
            if abs(dx)>.165 and abs(h.center[1]-y)<.16 and t-when>.06:
                self.locked=True
                self.status='Next track' if dx>0 else 'Previous track'
                self.block_until=t+.45
                return events+[('media',1 if dx>0 else -1)]
            if self.palm is None or distance(self.anchor,h.center)>.115:
                self.palm=t
                self.anchor=h.center
            self.progress=clip((t-self.palm)/1.35)
            self.status='Hold palm'
            if self.progress>=1:
                self.locked=True
                return events+[('hide',)]
            return events
        self.history.clear()
        self.palm=None
        self.locked=False
        if h.fist:
            if self.pinch is not None:
                was_dragging=self.drag
                self.drag=self.pinch=None
                self.last_point=-100
                if was_dragging: return [('up',)]
            if self.stop is None: self.stop=t
            self.progress=clip((t-self.stop)/.65)
            self.status='Hold fist to pause'
            if self.progress>=1: return self.toggle(t)
            return []
        self.stop=None
        if self.pinch is not None:
            start,center,origin=self.pinch
            if h.gap>.49:
                events=[('up',)] if self.drag else ([('click',)] if t-start>=.045 else [])
                self.status='Released' if self.drag else 'Click'
                self.pinch=self.drag=None
                self.block_until=t+.13
                return events
            if t-start>.36 or (t-start>.10 and distance(h.center,center)>.065):
                events=[] if self.drag else [('down',)]
                self.drag=True
                self.xy=tuple(clip(origin[j]+(h.center[j]-center[j])*k) for j,k in enumerate((2.55,2.65)))
                self.status='Dragging'
                return events+[('move',*self.xy)]
            self.status='Pinch'
            self.progress=clip((t-start)/.36)
            return []
        if h.gap<.29 and self.xy and t-self.last_point<.48:
            self.pinch=(t,h.center,self.xy)
            self.status='Pinch'
            return []
        if h.pointing and h.gap>.55:
            dest=destination(h.tip)
            if self.xy is None or t-self.last_point>.45:
                self.xy=dest
            else:
                d=distance(dest,self.xy)
                if d>.003:
                    weight=min(.88,.22+5*d)
                    self.xy=tuple(a+(b-a)*weight for a,b in zip(self.xy,dest))
                # Make the last few pixels reachable despite the smoothing dead zone.
                self.xy=tuple(b if b in (0.,1.) and abs(a-b)<.006 else a for a,b in zip(self.xy,dest))
            self.last_point=t
            self.status='Pointing'
            return [('move',*self.xy)]
        self.status='Point to move'
        return []
