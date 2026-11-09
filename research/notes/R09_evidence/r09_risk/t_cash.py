import sys; sys.path.insert(0,'.')
from risk_sim import *
c=Cash(10.0); c.sale(100.0, 5)
for i in (5,6,7,8): c.roll(i); print("open of session",i,"settled",c.settled,"receivable",c.receivable())
