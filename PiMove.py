from astropy import units as u
from pipython import GCSDevice, pitools
import numpy as np
from tqdm import tqdm
from Point import Point2D
import time

"""Note that all tracks generators have games names"""

# Daisy-chain address of every PI controller (all of them use axis 1)
DAISY_CHAIN = {'h': 1, 'xlow': 8, 'yup': 12, 'xup': 13, 'ylow': 14, 'rot': 15}
AXIS = 1
# Numerical tolerance [mm] used to decide if a target was already commanded
TOL = 1e-9


class PiMikro:
    def __init__(self, comport=4, baudrate=115200, seed=None, secondDevSerial='0122008821', secondDevName='E-872'):
        self.comport = comport
        self.baudrate = baudrate
        self.GPDl = 15 #GPD frame length [mm]
        self.upRange = 25 #[mm]
        self.xOrigin = 0 #[mm]
        self.yOrigin = 0 #[mm]
        self.positiveAngleStep = 10000/0.404
        self.negativeAngleStep = 10000/0.436
        # --- daisy chain: the first device opens the RS232 port
        self.hCrystal = GCSDevice()
        self.hCrystal.OpenRS232DaisyChain(comport=self.comport, baudrate=self.baudrate)
        daisychainid = self.hCrystal.dcid
        self.axes = {'h': self.hCrystal}
        for name, address in DAISY_CHAIN.items():
            if name != 'h':
                self.axes[name] = GCSDevice()
            self.axes[name].ConnectDaisyChainDevice(address, daisychainid)
        self.xLow, self.yLow = self.axes['xlow'], self.axes['ylow']
        self.xUp, self.yUp = self.axes['xup'], self.axes['yup']
        self.piAngle = self.axes['rot']
        self._vel = {}  #last velocity sent to each axis (avoids useless serial round trips)
        # --- second controller (theta/phi stepping motors)
        self.secondCtrl = GCSDevice(secondDevName) if secondDevName else GCSDevice()
        self.secondCtrl.ConnectUSB(serialnum=secondDevSerial)
        self.Limits()
        print('Second controller connection status: SUCCESS')
        self.thetaAxis = 1 #N-470.21V
        self.phiAxis = 2 #N-470.21VY
        self.seed = int(time.time()) if seed is None else seed
        np.random.seed(self.seed)
        print('Connection status: SUCCESS')
        print(f'Random seed set to: {self.seed}')

    # ------------------------------------------------------------------ #
    #  Low level helpers: every movement in this class goes through here  #
    # ------------------------------------------------------------------ #
    def _dev(self, axe):
        try:
            return self.axes[axe]
        except KeyError:
            raise ValueError(f'Unknown axis {axe!r}: use one of {list(self.axes)}') from None

    def SetVelocity(self, axe, velocity):
        """Sends VEL only if the velocity is different from the last one sent"""
        if self._vel.get(axe) != velocity:
            self._dev(axe).VEL(AXIS, velocity)
            self._vel[axe] = velocity
        return 1

    def Move(self, targets, velocity=None, wait=True):
        """Moves several axes at the same time.
           targets = {'xup': 12.5, 'yup': 3., ...}: all the MOV are sent first,
           then (if wait) it waits for every axis to be on target."""
        devs = []
        for axe, pos in targets.items():
            dev = self._dev(axe)
            if velocity is not None:
                self.SetVelocity(axe, velocity)
            dev.MOV(AXIS, self.CheckLimits(axe, pos))
            devs.append(dev)
        if wait:
            for dev in devs:
                pitools.waitontarget(dev, axes=AXIS)
        return 1

    # ------------------------------------------------------------------ #
    def Angle2Step(self, initial_angle, target_angle):
        delta_angle = (target_angle - initial_angle).to_value(u.deg)
        if delta_angle < 0:
            step = int(round(abs(delta_angle) * self.positiveAngleStep))
        else:
            step = -int(round(abs(delta_angle) * self.negativeAngleStep))
        print(f'    Number of steps = {step}')
        return step

    def CheckLimits(self, axe, pos):
        """Clips the position within the limits of the axis (h and rot are not limited)"""
        lim = self.limits.get(axe)
        if lim is None:
            return pos
        return min(max(pos, lim[0]), lim[1])

    def Cobra(self, velocity=1, step = 0.5, amplitude=7, Pa=900, Px=107, Py=127, Nstep=None, verbose=False):
        """This fuction emulates dithering movements"""
        k = 0
        self.SetVelocity('xup', velocity)
        self.SetVelocity('yup', velocity)
        Origin = self.ObserverOrigin()
        while True:
            goTo = Point2D(Origin.GetX() + amplitude*self.xDithering(Pa, Px, k),
                           Origin.GetY() + amplitude*self.yDithering(Pa, Py, k))
            if verbose:
                print(k, " (", goTo.GetX(), ", ", goTo.GetY(), ")")
            self.fastReach(goTo)
            if Nstep is not None and k > Nstep:
                break
            k += step
        return 1

    def fastReach(self, Target, verbose=False):
        """Given a point it moves to it using Up axe (both axes together)"""
        if verbose:
            print(f'fastReach Target: {Target.GetX()} , {Target.GetY()}')
        return self.Move({'xup': Target.GetX(), 'yup': Target.GetY()})

    def GaussQuake(self, width=0.5):
        # [width] = mm !!
        P0 = self.ObserverOrigin()
        P0.Shift(np.random.normal(scale=width, loc=0.), np.random.normal(scale=width, loc=0.))
        self.MoveOn(P0)
        return 1

    def GetSeed(self):
        return self.seed

    def GoTo(self, xlow=None, ylow=None, xup=None, yup=None, velocity=3, verbose=True):
        """Moves the given axes ONE AT A TIME (xlow, ylow, xup, yup order).
           Axes left to None are not moved. Returns (xup, yup)."""
        for axe, pos in (('xlow', xlow), ('ylow', ylow), ('xup', xup), ('yup', yup)):
            if pos is not None:
                if verbose:
                    print(f'Moving {axe} to {pos}')
                self.MoveThat(axe, pos, velocity=velocity)
        return xup, yup

    def HotSpot(self, x0, y0):
        """Sets the coordinate origin on the hotspot (GPD axes)"""
        self.xOrigin = x0 #[mm]
        self.yOrigin = y0 #[mm]
        return 1

    def Kaa(self, side, distance, x0, y0):
        """Given the side's lenght of the square and the distance between the lines, it returns the track.
           Horizontal lines from the top (y0+side/2) going down by `distance`; the last line is the
           first one below the bottom side (y0-side/2). The track is then run backwards to close the loop."""
        x, y = x0 - side/2, y0 + side/2
        bottom = y0 - side/2
        target = []
        i = 0
        while True:
            target.append((x, y))
            x += (-1)**i * side
            target.append((x, y))
            if y < bottom:
                break
            y -= distance
            i += 1
        target = np.array(target)
        snake = np.concatenate((target, target[::-1]))
        print('\nKaa done\n')
        print(snake)
        return snake

    def Limits(self):
        """Sets the limits of the axes"""
        self.UpLim = [0, 25.]
        self.XLowLim = [0, 300]
        self.limits = {'xup': self.UpLim, 'yup': self.UpLim, 'ylow': self.UpLim, 'xlow': self.XLowLim}
        return 1

    def LowReach(self, Target, verbose=False):
        """Given a point it moves to it using Low axes (both axes together)"""
        if verbose:
            print(f'LowReach Target: {Target.GetX()} , {Target.GetY()}')
        return self.Move({'xlow': Target.GetX(), 'ylow': Target.GetY()})

    def Mamba(self, side, d):
        """Given the side's lenght of the square and the 2*spacing
           between the lines, it returns the track"""
        O = self.ObserverOrigin()
        x, y = O.GetX() + side, O.GetY() + side
        bottom = O.GetY() - side
        target = []
        while True:
            target.append((x, y))
            if y < bottom:
                break
            y -= d/2
            target.append((x - 2*side, y))
            y -= d/2
        target = np.array(target)
        snake = np.concatenate((target, target[::-1]))
        print('\nMamba done\n')
        print(snake)
        return snake

    def MoveOn(self, target):
        """Given a point it moves to it using Up axe WITHOUT waiting"""
        return self.Move({'xup': target.GetX(), 'yup': target.GetY()}, wait=False)

    def MoveThat(self, axe, pos, velocity = 1):
        """Moves one axis (xup, yup, xlow, ylow, h, rot) and waits for it"""
        return self.Move({axe: pos}, velocity=velocity)

    def MoveTheta(self, steps):
        print(f"Moving Theta by {steps} steps")
        self.secondCtrl.OSM(self.thetaAxis, steps)
        return 1

    def MovePhi(self, steps):
        print(f"Moving Phi by {steps} steps")
        self.secondCtrl.OSM(self.phiAxis, steps)
        return 1

    def _RunTrack(self, nLoops, track, velocity, shift, order):
        """Runs `track` (array of (x, y) points) nLoops times with the Up axes.
           shift() is called once per loop and returns the (dx, dy) offset of that loop:
           the offset is applied to the ORIGINAL track, so it never accumulates.
           order: 'xy' moves x then y on every point, 'yx' moves y then x.
           An axis whose target did not change is not commanded (it saves the serial round trips)."""
        self.SetVelocity('xup', velocity)
        self.SetVelocity('yup', velocity)
        track = np.asarray(track, dtype=float)
        axes = ('xup', 'yup') if order == 'xy' else ('yup', 'xup')
        col = {'xup': 0, 'yup': 1}
        last = {'xup': None, 'yup': None}
        for _ in tqdm(range(nLoops), desc='Snake'):
            offset = np.asarray(shift(), dtype=float)
            for point in track + offset:
                for axe in axes:
                    pos = point[col[axe]]
                    if last[axe] is None or abs(pos - last[axe]) > TOL:
                        self.Move({axe: pos})
                        last[axe] = pos
        return 1

    def MoveTheSnake(self, nLoops, snake, velocity, width=0.5, rattle=False):
        """Makes the snake move in position with a given velocity for nLoops times.
           With rattle=True each loop is shifted in y by a random U(-width, width) offset
           with respect to the original snake."""
        if rattle:
            shift = lambda: (0., np.random.uniform(low=-width, high=width))
        else:
            shift = lambda: (0., 0.)
        return self._RunTrack(nLoops, snake, velocity, shift, order='xy')

    def NewCoord(self, x, y):
        """Given a point returns its new coordinate"""
        O = self.ObserverOrigin()
        return Point2D(x+O.GetX(), y+O.GetY())

    def ObserverOrigin(self):
        """Shifts the origins in (x0,y0)"""
        return Point2D(self.xOrigin + self.upRange/2, self.yOrigin + self.upRange/2)

    def Rattling(self, nLoops, snake, velocity, direction='y', maxShift=0.5):
        """Makes the snake move in position with a given velocity for nLoops times.
           This makes the snake RATTLE which means shaking or shifting its positions
           by a random U(0, maxShift) offset (one per loop) along `direction` (x, y or xy)"""
        mask = {'x': (1., 0.), 'y': (0., 1.), 'xy': (1., 1.)}.get(direction)
        if mask is None:
            print('Invalid direction: use x, y or xy')
            return 1
        shift = lambda: np.random.rand()*maxShift*np.array(mask)
        return self._RunTrack(nLoops, snake, velocity, shift, order='yx')

    def ReactionTime(self, axe, pos, velocity):
        start = time.time()
        self.MoveThat(axe, pos, velocity=velocity)
        return time.time()-start

    def Sleeper(self, sleeptime):
        time.sleep(sleeptime)
        return 'Go'

    def SpotPosition(self):
        return self.Move({'xlow': 28.15, 'ylow': 11.25, 'xup': 12.5, 'yup': 12.5})

    def Step2Angle(self, step):
        if step < 0:
            delta_angle = abs(step) / self.negativeAngleStep
        else:
            delta_angle = -abs(step) / self.positiveAngleStep
        print(f'    Delta Angle = {delta_angle}')
        return delta_angle

    def UniformQuake(self, width=0.5, Pup=None, verbose=False):
        # [width] = mm !!
        # Pup is the epicenter: it is NOT modified, so every quake starts from the same point
        if Pup is None:
            Pup = Point2D()
        if verbose:
            print(f'EpiCenter : {Pup.GetX()} , {Pup.GetY()}')
        P = Point2D(Pup.GetX() + np.random.uniform(low=-width, high=width),
                    Pup.GetY() + np.random.uniform(low=-width, high=width))
        if verbose:
            print(f'Shifted in: {P.GetX()} , {P.GetY()}')
        self.fastReach(P)
        return 1

    def UnPolPosition(self, deg, move=True):
        positions = {
            -90: ((23.5, 10.8), (12.5, 12.5)),   #old: low (226.5, 8.5), up (10.2, 16.9)
              0: ((43., 3.5),   (12.5, 16.9)),
        }
        if deg not in positions:
            print(f'! Degree {deg } not specified !')
            return 1, 1
        print(f'Degree: {deg}')
        Plow, Pup = (Point2D(*p) for p in positions[deg])
        if move:
            self.Move({'xlow': Plow.GetX(), 'ylow': Plow.GetY(), 'xup': Pup.GetX(), 'yup': Pup.GetY()}, velocity=3)
        return Plow, Pup

    def upLine(self, A, B):
        """Given 2 points, moves to B by A using Up axes.
           It does it by moving in one direction at a time"""
        self.upReach(A)
        self.upReach(B)
        return 1

    def upReach(self, Target):
        """Given 1 points, moves to it using Up axes.
           It moves in one direction at a time"""
        self.Move({'xup': Target.GetX()})
        self.Move({'yup': Target.GetY()})
        return 1

    def xDithering(self, a, x, k):
        """Returns x as in Dithering function evolving with k"""
        return np.cos(2*np.pi*k/a)*np.cos(2*np.pi*k/x + np.pi/2)

    def yDithering(self, a, y, k):
        """Returns y as in Dithering function evolving with k"""
        return np.sin(2*np.pi*k/a)*np.sin(2*np.pi*k/y)
