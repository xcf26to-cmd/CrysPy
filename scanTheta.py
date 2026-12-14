from astropy import units as u
import numpy as np
from PiMove   import PiMikro
from SDDscan import ScanLineSearcher
import time

THRESHOLD = 20      #[Hz] minimum rate to say that the line is there


class ThetaScan:
    """Moves theta by +-delta and measures the max rate of the line (ScanLineSearcher) at every step"""

    def __init__(self, Pi: PiMikro, delta):
        self.Pi = Pi
        self.delta = delta
        self.steps = {+1: Pi.Angle2Step(0, delta), -1: Pi.Angle2Step(0, -delta)}
        self.pos = 0        #current angle in units of delta
        self.rates = []

    def measure(self):
        p, r = ScanLineSearcher(self.Pi)
        self.rates.append(r)
        print(f"fast scan... n = {len(self.rates)-1} Max rate = {r} Hz, Position = {p} mm, Angle = {self.pos*self.delta}")
        return r

    def move(self, n):
        """Moves theta by n*delta (one single command)"""
        self.Pi.MoveTheta(self.steps[n] if n in self.steps else self.Pi.Angle2Step(0, n*self.delta))
        self.pos += n

    def probe(self, direction):
        self.move(direction)
        return self.measure()

    # --- shape of the last measured rates
    def rising(self):
        """the rate is increasing and above threshold: the max is further on"""
        r = self.rates
        return len(r) >= 2 and r[-1] > r[-2] and r[-1] > THRESHOLD

    def falling(self):
        """the rate is decreasing from above threshold"""
        r = self.rates
        return len(r) >= 2 and r[-2] > THRESHOLD and r[-1] < r[-2]

    def peakPassed(self):
        """the previous point was a local maximum above threshold"""
        r = self.rates
        return len(r) >= 3 and self.falling() and r[-2] > r[-3]

    def climb(self, direction):
        """Keeps moving in `direction` while the rate is rising.
           It stops one step after the max: returns the direction to go back"""
        self.probe(direction)
        while self.rising():
            self.probe(direction)
        return -direction

    def search(self, direction, nSteps, fallingTurns=False):
        """Moves nSteps times in `direction` looking for the max.
           Returns the direction to go back to the max, or None if not found."""
        for _ in range(nSteps):
            self.probe(direction)
            if self.peakPassed():
                print("Max rate found")
                return -direction
            if fallingTurns and self.falling():
                #the rate decreases but it never increased: the max is behind
                print(f"Max rate is before the scan, changing direction at angle = {self.pos*self.delta}")
                return self.climb(-direction)
            if not fallingTurns and self.rising():
                print("Max rate is after the scan, continuing")
                return self.climb(direction)
        return None


def main():
    Pi = PiMikro()
    t0 = time.time()

    # ---------------- First scan: steps of 0.2 deg
    scan = ThetaScan(Pi, 0.2 * u.deg)
    ScanLineSearcher(Pi)
    scan.move(-5)
    print(f"Initially moved to {scan.pos*scan.delta}")
    scan.measure()

    #case 1: the rate decreases after the max ; case 4: it decreases but never increased
    dir = scan.search(+1, 10, fallingTurns=True)
    if dir is None and scan.rising():
        #case 2: the rate is increasing at the end of the scan, continue
        print("Max rate is after the scan, continuing")
        dir = scan.climb(+1)
    if max(scan.rates) < THRESHOLD:
        #case 3: the line was not found, go further
        print("Max rate not found, continuing the scan")
        dir = scan.search(+1, 5)
        if dir is None:
            #case 3.3: still not found, go back and look before the starting point
            print(f"Max rate not found, changing direction and moving by {-14*scan.delta}")
            scan.move(-14)
            dir = scan.search(-1, 6)
    if dir is None:
        print("WARNING: max rate not found, theta is not moved in the second scan")
        dir = 0

    t1 = time.time()
    print(f"First scan ended in {t1-t0} s")
    max_angle_rate = np.max(scan.rates)
    print(f"Max rate of the first scan = {max_angle_rate} Hz")

    # ---------------- Second scan: steps of 0.05 deg, back towards the max
    #dir = +1 -> si sposta di + delta_angle_2
    #dir = -1 -> si sposta di - delta_angle_2
    fine = ThetaScan(Pi, 0.05 * u.deg)
    fine.measure()
    if dir != 0:
        for _ in range(8):
            if fine.probe(dir) > max_angle_rate*0.95:
                break

    #se supera il massimo deve fermarsi e fare lo scan piccolo
    #se il rate aumenta agli estremi dello scan, continua lo scan
    t2 = time.time()
    print(f"Second scan ended in {t2-t1} s, total time: {t2-t0} s")
    return scan.rates, fine.rates


if __name__ == "__main__":
    main()
