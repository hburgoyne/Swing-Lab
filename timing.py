"""Experimental constant-offset scan for two already tracked views of ONE landmark."""
import numpy as np
import cv2 as cv


def scan(face, line, rig, radius_ms=40):
    """Inputs are Nx3 arrays of (seconds, x_px, y_px). Query line at face time + lag."""
    def rays(data, k, d):
        data = np.asarray(data, dtype=float)
        if data.ndim!=2 or data.shape[1]!=3 or len(data)<15 or not np.isfinite(data).all():
            raise ValueError('Need 15+ finite, contiguous samples per camera')
        t = data[:,0]
        steps = np.diff(t)
        if np.any(steps<=0) or steps.max()>2.5*np.median(steps):
            raise ValueError('Split nonmonotone tracks or gaps before scanning')
        xy=cv.undistortPoints(data[:,1:].copy(),rig[k],rig[d]).reshape(-1,2)
        return t, np.c_[xy,np.ones(len(t))]

    a,x=rays(face,'K','D')
    b,y=rays(line,'L','H')
    radius=radius_ms/1000
    use=(a>=b[0]+radius)&(a<=b[-1]-radius)
    if use.sum()<12:
        raise ValueError('Too little common coverage')
    # Each face ray and baseline define a plane. A correct line ray lies in it.
    planes=np.cross(rig['T'].reshape(3),x[use]@rig['R'].T)
    norm=np.linalg.norm(planes[:,:2],axis=1)
    if np.any(norm<1e-9):
        raise ValueError('Degenerate epipolar geometry')
    planes/=norm[:,None]
    lags=np.linspace(-radius_ms,radius_ms,801)
    costs=[]
    for lag in lags:
        q=a[use]+lag/1000
        v=np.column_stack([np.interp(q,b,col) for col in y.T])
        costs.append(np.median(abs((planes*v).sum(axis=1))))
    return lags,np.array(costs)


def estimate(face,line,rig):
    lags,cost=scan(face,line,rig)
    i=cost.argmin()
    alt=cost[abs(lags-lags[i])>=4].min()
    if i in (0,len(cost)-1) or alt<=1.2*cost[i]+1e-6:
        raise ValueError('Weak or boundary minimum. Do not apply an offset.')
    return float(lags[i])


if __name__=='__main__':
    import sys
    rig,face,line=sys.argv[1:]
    tracks=[np.loadtxt(p,delimiter=',',skiprows=1) for p in (face,line)]
    print('Candidate line time minus face time (ms):',round(estimate(*tracks,np.load(rig)),2))
