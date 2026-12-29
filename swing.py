"""Calibrate from stationary paired images. Reconstruct matched, time-aligned points."""
from pathlib import Path
import numpy as np
import cv2 as cv

board = cv.aruco.CharucoBoard((9,6), .026, .019, cv.aruco.getPredefinedDictionary(cv.aruco.DICT_4X4_50))

def corners(image):
    xy, ids, _, _ = cv.aruco.CharucoDetector(board).detectBoard(image)
    return {} if ids is None else dict(zip(ids.ravel(),xy.reshape(-1,2)))

def calibrate(folder, output=None):
    samples = []
    size = None
    for f in sorted((folder/'face').glob('*.png')):
        pair = [cv.imread(str(folder/d/f.name),0) for d in ('face','line')]
        if any(im is None for im in pair):
            raise ValueError('Missing pair '+f.name)
        size = size or pair[0].shape[::-1]
        if any(im.shape[::-1]!=size for im in pair):
            raise ValueError('Mixed resolutions')
        a,b = map(corners,pair)
        ids = sorted(a.keys() & b.keys())
        if len(ids)>=10:
            samples.append((board.getChessboardCorners()[ids],
                            np.array([a[i] for i in ids]),np.array([b[i] for i in ids])))
    if len(samples)<12:
        raise ValueError(f'Only {len(samples)} usable pairs. Need 12+, with varied tilt and position.')
    obj,u,v = map(list,zip(*samples))
    e1,k,d,*_ = cv.calibrateCamera(obj,u,size,None,None)
    e2,l,h,*_ = cv.calibrateCamera(obj,v,size,None,None)
    err,_,_,_,_,r,t,*_ = cv.stereoCalibrate(obj,u,v,k,d,l,h,size,flags=cv.CALIB_FIX_INTRINSIC)
    print('Pairs',len(obj),'RMS px face/line/stereo',e1,e2,err,'baseline m',np.linalg.norm(t))
    np.savez(output or folder/'rig.npz',K=k,D=d,L=l,H=h,R=r,T=t,size=size,rms=[e1,e2,err])

def reconstruct(face,line,rig,max_error=2.0):
    """Nx2 pixels, one physical point at matched times. Returns metres and max residual px."""
    k,d,l,h,r,t = (rig[key] for key in 'KDLHRT')
    t = np.asarray(t, dtype=float).reshape(3, 1)
    a,b = [np.asarray(x,float).reshape(-1,2) for x in (face,line)]
    if not len(a) or a.shape!=b.shape or not np.isfinite([a,b]).all():
        raise ValueError('Expected finite matched pixels')
    u,v = [cv.undistortPoints(x,m,c).reshape(-1,2).T for x,m,c in ((a,k,d),(b,l,h))]
    q = cv.triangulatePoints(np.eye(3,4),np.hstack((r,t)),u,v)
    xyz = (q[:3]/q[3]).T
    other = xyz@r.T+t.reshape(3)
    def residual(x,m,c,observed):
        p = cv.projectPoints(np.ascontiguousarray(x),np.zeros(3),np.zeros(3),m,c)[0]
        return np.linalg.norm(p.reshape(-1,2)-observed,axis=1)
    error = np.maximum(residual(xyz,k,d,a),residual(other,l,h,b))
    xyz[(xyz[:,2]<=0)|(other[:,2]<=0)|~np.isfinite(error)|(error>max_error)] = np.nan
    return xyz,error

if __name__=='__main__':
    import sys
    path=Path(sys.argv[1])
    if len(sys.argv)==2:
        calibrate(path)
    else:
        rows=np.loadtxt(sys.argv[2],delimiter=',',skiprows=1,ndmin=2)
        xyz,err=reconstruct(rows[:,1:3],rows[:,3:5],np.load(path/'rig.npz'))
        np.savetxt(path/'track.csv',np.c_[rows[:,0],xyz,err],delimiter=',',
                   header='seconds,x_m,y_m,z_m,max_error_px',comments='')
