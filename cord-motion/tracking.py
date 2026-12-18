"""Track visible parts of a pointing hand for brief landmark dropouts."""
from dataclasses import replace
import cv2
import numpy as np

class Bridge:
    def __init__(self):
        self.pose=None
        self.last=-1
        self.points=None

    def update(self,rgb,hands,poses,t):
        if poses:
            self.pose=None
            if len(poses)==1 and poses[0].pointing and poses[0].gap>.55:
                self.pose=poses[0]
                self.last=t
                self.gray=cv2.cvtColor(rgb,cv2.COLOR_RGB2GRAY)
                self.points=np.array(hands[0],np.float32)*np.float32([640,360])
            return poses
        if self.pose is None or t-self.last>.145:
            self.pose=None
            return []
        gray=cv2.cvtColor(rgb,cv2.COLOR_RGB2GRAY)
        new,ok,err=cv2.calcOpticalFlowPyrLK(self.gray,gray,self.points,None,winSize=(21,21),maxLevel=2)
        valid=(ok.ravel()==1)&(err.ravel()<24)&(new[:,0]>=0)&(new[:,0]<640)&(new[:,1]>=0)&(new[:,1]<360)
        shift=(new-self.points)[valid]
        if len(shift)<6:
            self.pose=None
            return []
        median=np.median(shift,axis=0)
        if np.sum(np.linalg.norm(shift-median,axis=1)<6)<6 or np.linalg.norm(median)>70:
            self.pose=None
            return []
        x,y=self.pose.tip
        tip=(x+float(median[0])/640,y+float(median[1])/360)
        return [replace(self.pose,tip=tip,estimated=True)]
