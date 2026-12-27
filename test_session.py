import json
import tempfile
import unittest
from unittest.mock import patch
import numpy as np
from session import cv, record, index, save, Path, VIEWS


class Camera:
    def __init__(self,*args):
        self.frame = np.zeros((72,128),np.uint8)
    def set(self,*args): pass
    def get(self,*args): return 120
    def isOpened(self): return True
    def release(self): pass
    def read(self):
        import time
        time.sleep(.008)
        return True,self.frame


class Check(unittest.TestCase):
    def test_round_trip(self):
        with tempfile.TemporaryDirectory() as d:
            folder=Path(d)/'session'
            with patch.object(cv,'VideoCapture',Camera):
                record(folder,[1,2],.25)
                with self.assertRaises(FileExistsError):
                    record(folder,[1,2],.1)
            for v in VIEWS:
                rows=index(folder,v)
                with (folder/(v+'.mjpg')).open('rb') as f:
                    for _,offset,n in rows:
                        f.seek(offset)
                        self.assertEqual(cv.imdecode(np.frombuffer(f.read(n),np.uint8),0).shape,(72,128))
            path=folder/'labels.json'
            labels=[[.03,.1,'practice']]
            save(path,labels,0,.25)
            for bad in [[.09,.2,'shot'],[.15,.14,'other'],[.15,.2,'oops']]:
                with self.assertRaises(ValueError):
                    save(path,labels+[bad],0,.25)
            self.assertEqual(json.loads(path.read_text()),labels)


if __name__=='__main__':
    unittest.main()
