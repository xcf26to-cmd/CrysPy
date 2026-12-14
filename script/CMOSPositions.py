import os, sys
#repo root (parent of script/) so PiMove, Point, ... are importable from anywhere
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from PiMove import PiMikro

def polPosCmos(Pi: PiMikro):
    Pi.GoTo(xlow=148., ylow=11.1, xup=12.5, yup=12.5, velocity=3)

if __name__== "__main__":
    Pi = PiMikro()
    polPosCmos(Pi)
