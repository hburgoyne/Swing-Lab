from swing import board,cv,corners
from reportlab.pdfgen.canvas import Canvas
from reportlab.lib.units import mm
from reportlab.lib.utils import ImageReader
from io import BytesIO
im=board.generateImage((2340,1560))
assert len(corners(cv.copyMakeBorder(im,80,80,80,80,cv.BORDER_CONSTANT,value=255)))==40
p=Canvas('SwingTarget.pdf',pagesize=(792,612))
p.drawImage(ImageReader(BytesIO(cv.imencode('.png',im)[1].tobytes())),396-117*mm,306-78*mm,234*mm,156*mm)
p.setFont('Helvetica-Bold',12)
p.drawCentredString(396,561,'SWING LAB    /    ChArUco   9 x 6     +     26 mm squares')
p.setFont('Helvetica',11)
p.drawCentredString(396,44,'US Letter   /   Print at actual size   /   Confirm the checkerboard is 234 mm wide and 156 mm tall.')
p.save()
