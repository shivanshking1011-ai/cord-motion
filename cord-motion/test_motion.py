from controls import Control,Pose,classify
from windows import Windows
import windows

def pose(kind,x=.5,y=.48):
    return Pose((x,y),(x,y),.12 if kind=='pinch' else 1.,kind=='point',
                kind=='palm',kind=='v',kind=='fist')
def active():
    g=Control()
    g.toggle(0)
    return g

def test_start_and_pause():
    g=Control()
    assert not g.update([pose('point')],1)
    g.update([pose('v')],2)
    g.update([pose('v')],3)
    assert g.active
    g.update([pose('fist')],4)
    g.update([pose('fist')],4.8)
    assert not g.active

def test_point_click():
    g=active()
    assert g.update([pose('point',.12,.86)],1)==[('move',0.,1.)]
    assert not g.update([pose('pinch')],1.1)
    assert g.update([pose('point')],1.2)==[('click',)]

def test_drag_release():
    for end in ('pause','lost','open','zoom'):
        g=active()
        g.update([pose('point')],1)
        g.update([pose('pinch')],1.1)
        events=g.update([pose('pinch',.62)],1.25)
        assert events[0]==('down',) and events[1][0]=='move'
        assert g.update([pose('pinch',.65)],1.32)[0][0]=='move'
        if end=='pause': events=g.toggle(1.6)
        if end=='lost': events=g.update([],1.6)
        if end=='open': events=g.update([pose('point')],1.6)
        if end=='zoom': events=g.update([pose('palm')]*2,1.6)
        assert events==[('up',)]

def test_zoom_does_not_hide():
    g=active()
    def both(x): return [pose('palm',.25),pose('palm',x)]
    assert not g.update(both(.6),1)
    assert g.update(both(.8),1.3)==[('zoom',1)]
    assert g.update(both(.6),1.5)==[('zoom',-1)]
    for i in range(40): assert not g.update([pose('palm')],1.6+i*.05)

def test_wave():
    for sign in (1,-1):
        g=active()
        g.update([pose('palm')],1)
        assert g.update([pose('palm',.5+.28*sign)],1.24)==[('media',sign)]
        assert not g.update([pose('palm')],1.6)

def test_hold_once():
    g=active()
    actions=[]
    for i in range(90):actions.extend(g.update([pose('palm')],1+i*.05))
    assert actions==[('hide',)]

def test_adapter(monkeypatch):
    sent=[]
    class Sink:
        def __getattr__(self,key):
            return lambda *a:sent.append((key,*a))
    monkeypatch.setattr(windows,'u',Sink())
    monkeypatch.setattr(windows,'held',lambda key:False)
    monkeypatch.setattr(windows,'foreground',lambda:(123,'chrome.exe'))
    w=Windows()
    w.track_target()
    w.send(('hide',))
    assert sent.pop()==('ShowWindowAsync',123,6)
    w.tabs=True
    w.send(('hide',))
    assert [v[1] for v in sent]==[17,87,87,17]
    sent.clear()
    w.target=(124,'chrome.exe')
    w.send(('hide',))
    assert not sent
    w.send(('click',))
    assert [v[1] for v in sent]==[2,4]
    w.practice=True
    sent.clear()
    for ev in [('click',),('down',),('zoom',1),('media',1),('hide',)]: w.send(ev)
    assert not sent


def test_scroll_direction_stop_and_recenter():
    def fingers(y):
        h=pose('scroll',y=y)
        h.scroll=True
        return [h]
    g=active()
    assert not g.update(fingers(.5),1)
    assert not g.update(fingers(.48),1.15)
    assert g.update(fingers(.65),1.2)==[('scroll',-1)]
    assert not g.update(fingers(.65),1.22)
    assert g.update(fingers(.65),1.4)==[('scroll',-1)]
    assert g.update(fingers(.35),1.6)==[('scroll',1)]
    assert not g.update([],1.65)
    assert not g.update(fingers(.7),1.7)
    assert not g.update(fingers(.7),2)
    assert g.update([pose('point')],2.1)[0][0]=='move'


def test_two_fingers_separate_from_v():
    p=[(.5,.6)]*21
    p[0]=(.5,.8)
    p[5]=(.45,.6)
    p[17]=(.55,.6)
    p[8]=(.48,.4)
    p[12]=(.51,.39)
    assert classify(p).scroll and not classify(p).peace
    p[12]=(.58,.39)
    assert classify(p).peace and not classify(p).scroll


def test_small_reach_and_edges():
    from controls import destination
    assert destination((.29,.20))==(0.,0.)
    assert destination((.71,.60))==(1.,1.)
    assert destination((1.1,-.12))==(1.,0.)
    g=active()
    for i in range(30):
        g.update([pose('point',.72,.65)],1+i*.033)
    assert g.xy==(1.,1.)


def test_flow_bridge_expires_and_cannot_click():
    from tracking import Bridge
    import numpy as np
    from dataclasses import replace
    import cv2
    image=np.random.default_rng(5).integers(0,255,(360,640,3),dtype=np.uint8)
    moved=cv2.warpAffine(image,np.float32([[1,0,8],[0,1,3]]),(640,360))
    points=[(.40+.03*(i%5),.4+.035*(i//5)) for i in range(21)]
    p=pose('point')
    b=Bridge()
    b.update(image,[points],[p],1)
    tracked=b.update(moved,[],[],1.05)
    assert tracked[0].estimated and abs(tracked[0].tip[0]-.5125)<.002
    g=active()
    g.update([p],1)
    events=g.update([replace(tracked[0],gap=.05)],1.05)
    assert events[0][0]=='move' and not g.pinch
    assert not b.update(moved,[],[],1.17)
    assert not g.update(tracked,1.18)
    assert g.xy is None


def test_camera_keeps_entire_four_three_image():
    import numpy as np
    from motion import FullFrameCamera
    raw=np.zeros((480,640,3),np.uint8)
    raw[:10]=255
    raw[-10:]=125
    fitted=FullFrameCamera()._fit(raw)
    assert fitted.shape==(360,640,3)
    assert fitted[0,320,0]==255 and fitted[-1,320,0]==125


def test_partial_hands_do_not_arm_or_fire():
    from dataclasses import replace
    g=Control()
    for t in (1,2.1):
        g.update([replace(pose('v'),estimated=True)],t)
    assert not g.active
    g=active()
    for t in (1,2,3):
        assert not g.update([replace(pose('palm'),estimated=True)],t)
    assert not g.update([replace(pose('palm'),estimated=True),pose('palm')],4)
    assert g.zoom is None


def test_no_phantom_click_after_loss_or_gesture_change():
    for interruption in ([],[pose('v')],[pose('scroll')]):
        if interruption and not interruption[0].peace: interruption[0].scroll=True
        g=active()
        g.update([pose('point')],1)
        g.update([pose('pinch')],1.06)
        assert not g.update(interruption,1.13)
        assert ('click',) not in g.update([pose('point')],1.17)
        assert not g.pinch


def test_stale_drag_is_released_even_without_empty_frame():
    g=active()
    g.update([pose('point')],1)
    g.update([pose('pinch')],1.1)
    g.update([pose('pinch',.64)],1.22)
    assert g.drag
    assert g.update([pose('pinch')],1.52)==[('up',)]
    assert g.drag is None


def test_pause_requires_lowering_v():
    g=Control()
    g.require_release=True
    for t in (1,2,3):g.update([pose('v')],t)
    assert not g.active
    g.update([],3.1)
    g.update([pose('v')],3.2)
    g.update([pose('v')],4.2)
    assert g.active


def test_studio_effects_render_at_all_sizes():
    from studio import top,footer,viewport
    import numpy as np
    frame=np.zeros((360,640,3),np.uint8)
    for width in (320,368,480):
        for label in ('Zoom out','Zoom in','Scroll up','Scroll down','Next track','Previous track','Click','Drag','Hold to minimize'):
            assert top(width-60,'PRACTICE').size==(width-60,44)
            assert footer(width,label,width==480,'LIVE').width==width
            assert viewport(frame,width,.7,label,1.5).size==(width,width*9//16)
