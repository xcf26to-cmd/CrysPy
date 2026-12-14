import os, sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from PiMove import PiMikro

# Spot positions for the polarized beam: (xlow, ylow, xup, yup) [mm]
POL_SPOT = {
     -90: (297.5, 4.6, 12.5, 12.5),
    -120: (290.2, 0.0, 10.3, 12.5),
}

def polPosSpot(Pi: PiMikro, deg):
    """Moves the axes on the spot (one axis at a time) and returns (xup, yup)"""
    return Pi.GoTo(*POL_SPOT[deg], velocity=3)

def polPosSpotMinus90(Pi: PiMikro):
    return polPosSpot(Pi, -90)

def polPosSpotMinus120(Pi: PiMikro):
    return polPosSpot(Pi, -120)

if __name__ == "__main__":
    dchain = PiMikro()
    x0, y0 = polPosSpot(dchain, -120)
    snake = dchain.Kaa(side=15.5, distance=1.5, x0=x0, y0=y0)
    dchain.MoveTheSnake(20000, snake, 1, width=0.8, rattle=True)
