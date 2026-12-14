import os, sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import numpy as np
from PiMove import PiMikro

def polPosSpotMinus90(Pi: PiMikro):
    print("Moving xLow")
    Pi.MoveThat("xlow", 297.5, velocity = 3)
    print("Moving yLow")
    Pi.MoveThat("ylow", 4.6, velocity = 3)
    print("Moving xUp")
    Pi.MoveThat("xup",  12.5, velocity = 3)
    print("Moving yUp")
    Pi.MoveThat("yup",  12.5, velocity = 3)
    return 12.5, 12.5

def polPosSpotMinus120(Pi: PiMikro):
    print("Moving xLow")
    Pi.MoveThat("xlow", 290.2, velocity = 3)
    print("Moving yLow")
    Pi.MoveThat("ylow", 0., velocity = 3)
    print("Moving xUp")
    Pi.MoveThat("xup",  10.3, velocity = 3)
    print("Moving yUp")
    Pi.MoveThat("yup",  12.5, velocity = 3)
    return 10.3, 12.5

dchain = PiMikro()
x0, y0 = polPosSpotMinus120(dchain)
snake = dchain.Kaa(side=15.5, distance=1.5, x0=x0, y0=y0)

dchain.MoveTheSnake(20000, snake, 1, width=0.8, rattle=True)
