import unittest
import numpy as np
from timing import estimate


class TimingTest(unittest.TestCase):
    def test_constant_bias(self):
        k=np.array([[550.,0,640],[0,550,360],[0,0,1]])
        r=np.array([[0.,0,1],[0,1,0],[-1,0,0]])
        t=np.array([-2.,0.,2.])
        rig=dict(K=k,L=k,D=np.zeros(5),H=np.zeros(5),R=r,T=t)
        def project(x):
            p=x@k.T
            return p[:,:2]/p[:,2:]
        def track(u):
            return np.c_[.6*np.cos(8*u),.5*np.sin(9*u),2+.2*np.sin(6*u)]
        a=np.arange(100)/120
        b=a+.002
        rng=np.random.default_rng(33)
        for bias in (.0063,-.0115):
            face=np.c_[a,project(track(a))+rng.normal(0,.25,(100,2))]
            line=np.c_[b+bias,project(track(b)@r.T+t)+rng.normal(0,.25,(100,2))]
            self.assertAlmostEqual(estimate(face,line,rig),bias*1000,delta=.6)
        face[:,2]=line[:,2]=360
        with self.assertRaises(ValueError):
            estimate(face,line,rig)


if __name__=='__main__':
    unittest.main()
