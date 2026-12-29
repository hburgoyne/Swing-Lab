import unittest
from swing import cv,np,reconstruct
def check_geometry():
    k=np.array([[550.,0,640],[0,550,360],[0,0,1]])
    d=np.array([-.12,.03,.001,0.,0.])
    r=cv.Rodrigues(np.array([0.,np.pi/2,0.]))[0]
    t=np.array([[-2.],[0.],[2.]])
    a=np.linspace(-2,2,121)
    x=np.c_[.7*np.sin(a),.7*np.cos(a),2+.1*np.sin(2*a)]
    def project(p):
        return cv.projectPoints(p,np.zeros(3),np.zeros(3),k,d)[0].reshape(-1,2)
    u,v=project(x),project(x@r.T+t.T)
    v[-1,1]+=40
    y,e=reconstruct(u,v,dict(K=k,D=d,L=k,H=d,R=r,T=t))
    assert np.isnan(y[-1]).all()
    np.testing.assert_allclose(x[:-1],y[:-1],atol=1e-5)
    flat,_=reconstruct(u,v,dict(K=k,D=d,L=k,H=d,R=r,T=t.ravel()))
    np.testing.assert_allclose(flat,y,equal_nan=True)


class GeometryTest(unittest.TestCase):
    def test_geometry(self):
        check_geometry()


if __name__=='__main__':
    check_geometry()
    print('120 synthetic matches recovered; mismatched point rejected')
