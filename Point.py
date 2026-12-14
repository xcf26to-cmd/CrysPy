import numpy as np

class Point2D:
    __slots__ = ('coord',)

    def __init__(self, X=0., Y=0.):
        self.coord = np.array([X, Y], dtype=float)

    def SetX(self, newX):
        self.coord[0] = newX
        return 1

    def SetY(self, newY):
        self.coord[1] = newY
        return 1

    def SetPoint(self, X, Y):
        self.coord[:] = (X, Y)
        return 1

    def GetX(self):
        return self.coord[0]

    def GetY(self):
        return self.coord[1]

    def Shift(self, addX, addY):
        self.coord += (addX, addY)

    def GetCoord(self):
        return self.coord.reshape(1, 2).copy()

    def __repr__(self):
        return f'Point2D({self.GetX()}, {self.GetY()})'
