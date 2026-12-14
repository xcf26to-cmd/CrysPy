import numpy as np
from PiMove   import PiMikro
from Point    import Point2D
import ConnectToWSL as WSL

# Folder (relative to C:/Users/XCF/) where the WSL side writes rate.txt / energy.txt
SDD_DIR = "SDDmove/"
SDD_PATH = "C:/Users/XCF/" + SDD_DIR


def axisRange(coord_min, coord_max, step):
    """coord_min, coord_min+step, ... up to coord_max included (no float accumulation)"""
    n = int(np.floor((coord_max - coord_min) / step + 1e-9))
    return coord_min + step * np.arange(n + 1)

def MeasureRate():
    """Acquires the SDD rate through WSL and returns it [Hz]"""
    WSL.callps1(path=SDD_DIR, name='rate', function='r')
    with open(SDD_PATH + "rate.txt", "r") as f:
        rate = float(f.read().strip())
    print(f"Measured rate: {rate} Hz")
    return rate

def MeasureEnergy(Pi: PiMikro = None):
    """Acquires a spectrum through WSL and returns the line (energy, sigma) [keV]"""
    WSL.callps1(path=SDD_DIR, livetime='120', name='energy', function='e')
    with open(SDD_PATH + "energy.txt", "r") as f:
        values = [float(row.strip()) for row in f if row.strip()]
    energy = values[1]
    sigmaEnergy = np.sqrt(values[4])
    print(f"Line energy = {energy} ± {sigmaEnergy} [keV]")
    return energy, sigmaEnergy

def MoveAndRate(Pi: PiMikro, axe, positions, sleep=0):
    """Moves `axe` on every position and measures the rate: returns the rates array"""
    rates = np.empty(len(positions))
    for k, pos in enumerate(positions):
        Pi.MoveThat(axe, pos)
        print(f"Moved {axe} to {pos} mm")
        rates[k] = MeasureRate()
        if sleep:
            Pi.Sleeper(sleep)
    return rates

def fit4Max(position, rate, half_width=2):
    """
    Fit parabola around peak (+-half_width points around the maximum)
    """
    position, rate = np.asarray(position), np.asarray(rate)
    imax = int(np.argmax(rate))
    window = slice(max(imax - half_width, 0), min(imax + half_width + 1, len(rate)))
    print(f"Parabolic range = {position[window]}")
    coeffs = np.polyfit(position[window], rate[window], 2)
    opt_pos_refined = -coeffs[1] / (2 * coeffs[0])  # Vertex formula
    print(f"  Parabolic fit: optimum = {opt_pos_refined:.2f}mm")
    return opt_pos_refined

def GradientSDDrate(Pi: PiMikro, axe, coord_min, coord_max, step=1.5, fine_margin=3, fine_step=0.5):
    """
    Adaptive scan: coarse grid → find gradient sign change →
    fine refinement around maximum
    """
    print(f"\n[PHASE 1] Coarse scan ({axe})")
    positions_coarse = axisRange(coord_min, coord_max, step)
    rates_coarse = MoveAndRate(Pi, axe, positions_coarse)

    # Find where gradient changes sign (coarse maximum)
    sign_changes = np.where(np.diff(np.sign(np.diff(rates_coarse))) != 0)[0]
    if len(sign_changes) == 0:
        center_pos = positions_coarse[np.argmax(rates_coarse)]
        print(f"  No gradient sign change: using global max at {center_pos} mm")
    else:
        max_idx = sign_changes[0] + 1   #the point between the two gradients
        center_pos = positions_coarse[max_idx]
        print(f"  Gradient sign change at index {max_idx}: center={center_pos} mm")

    print(f"\n[PHASE 2] Fine scan around {center_pos} mm")
    positions_fine = axisRange(center_pos - fine_margin, center_pos + fine_margin, fine_step)
    rates_fine = MoveAndRate(Pi, axe, positions_fine)

    imax = int(np.argmax(rates_fine))
    opt_pos, opt_rate = positions_fine[imax], rates_fine[imax]
    if 0 < imax < len(rates_fine) - 1:
        try:
            opt_pos = fit4Max(positions_fine, rates_fine)
        except Exception:
            print("  Parabolic fit failed, using grid maximum")

    print(f"\nFinal optimum: {axe}={opt_pos:.2f}mm ({opt_rate:.1f} Hz)")
    Pi.MoveThat(axe, opt_pos)
    return opt_pos

def _scanAxis(Pi: PiMikro, axe, coord, coord_max, step, sleep=2):
    coords = axisRange(coord, coord_max, step)
    return coords, MoveAndRate(Pi, axe, coords, sleep=sleep)

def MoveSDDRate(Pi: PiMikro, axe, coord, coord_max, step = 1, threshold = 5):
    """Scans `axe` and moves it on the (parabolic fit) maximum. None if max rate < threshold"""
    coords, rates = _scanAxis(Pi, axe, coord, coord_max, step)
    max_rate = rates.max()
    if max_rate <= threshold:
        return None, max_rate
    coord_max_rate = fit4Max(coords, rates)
    Pi.MoveThat(axe, coord_max_rate)
    print(f"Final point ({axe}) set to {coord_max_rate} mm \n")
    return coord_max_rate, max_rate

def MoveSDDRateLineSearcher(Pi: PiMikro, axe, coord, coord_max, step = 2.5):
    """Scans `axe` and moves it on the point with the maximum rate"""
    coords, rates = _scanAxis(Pi, axe, coord, coord_max, step)
    imax = int(np.argmax(rates))
    Pi.MoveThat(axe, coords[imax])
    print(f"Final point ({axe}) set to {coords[imax]} mm \n")
    return coords[imax], rates[imax]

def _startScan(Pi: PiMikro, xLow_min, yLow0, xUp, yUp):
    print("-----------------------------------------------")
    print("Starting SDD max rate scan.")
    Pi.fastReach(Point2D(xUp, yUp))
    Pi.LowReach(Point2D(xLow_min, yLow0))
    print(f"Initial position: Low ({xLow_min} , {yLow0}) ;  Up ({xUp} , {yUp})")

def ScanLineSearcher(Pi: PiMikro, xLow_max = 91, xLow_min = 81, yLow_min = 3, yLow_max = 21, yLow0 = 12, yUp = 18, xUp = 12):
    _startScan(Pi, xLow_min, yLow0, xUp, yUp)
    xLow_max_rate, rate_max = MoveSDDRateLineSearcher(Pi, axe='xlow', coord=xLow_min, coord_max=xLow_max)
    print("-----------------------------------------------")
    return xLow_max_rate, rate_max

def StandardScan(Pi: PiMikro, xLow_max = 95, xLow_min = 77, yLow_min = 3, yLow_max = 21, yLow0 = 12, yUp = 18, xUp = 12):
    _startScan(Pi, xLow_min, yLow0, xUp, yUp)
    xLow_max_rate, max_rate_x = MoveSDDRate(Pi, axe='xlow', coord=xLow_min, coord_max=xLow_max)
    if xLow_max_rate is None:
        return False, None, None, None, None
    yLow_max_rate, max_rate_y = MoveSDDRate(Pi, axe='ylow', coord=yLow_min, coord_max=yLow_max)
    print("-----------------------------------------------")
    return True, xLow_max_rate, max_rate_x, yLow_max_rate, max_rate_y

if __name__== "__main__":
    Pi = PiMikro()
    StandardScan(Pi)
