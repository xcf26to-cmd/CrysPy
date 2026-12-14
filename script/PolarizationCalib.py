import os, sys
#repo root (parent of script/) so PiMove, Point, ... are importable from anywhere
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
"""
This script is made by XCF team to correctly position the crystal inside the chamber.
It cycles trough a routine of energy measurements using the SDD and repositioning the crystal.
At the end it will save everything in one file.
"""

import argparse as ar
import numpy as np
from AmptekControl import SDD
from astropy import units as u
from PiMove import PiMikro
from Crystal import Crystal

formatter = ar.ArgumentDefaultsHelpFormatter
parser = ar.ArgumentParser(formatter_class=formatter)
parser.add_argument('-target', type=float, help='target angle', required=True)
parser.add_argument('-path', type=str, help='npz file path', default='./', required=False)
parser.add_argument('-suf', type=str, help='saved file name suffix', default='', required=False)
parser.add_argument('-crEl', type=str, help='crystal element: InSb111, Ge111, Si111, Si220, Si400, Ge422', default='InSb111', required=False)
parser.add_argument('-time', type=float, help='livetime', default=180., required=False)
parser.add_argument('-sigma', type=float, help='Energy difference from target [keV]', default=0.002, required=False)
args = parser.parse_args()

if __name__== "__main__":
    cr = Crystal(args.crEl)
    if args.path == './':
        path = '/mnt/c/Users/XCF/'
    else:
        path = '/mnt/c/Users/XCF/' + args.path
    print(f'Starting Calibration routine. Each calibration cycle will take {args.time} seconds.')
    sigma = (args.sigma * u.keV).to(u.eV)

    Amptek = SDD()
    Pi = PiMikro()
    while True:
        name = args.name + str(i)
        # in data are stored the bins heigth of the mca spectrum
        data, utilData = Amptek.SaveAndAcquire(livetime=args.time, path=path, name=args.name)
        # searches for the mode value
        chn = np.linspace(0, len(data))
        mode_energy = SDD.Chn2keV(chn[np.where(data == data.max())]) * u.keV
        print(f'Measured energy: {mode_energy}.')
        print(f'Current crystal angle: {cr.BraggTheta(mode_energy)}')
        delta = (np.abs(mode_energy-cr.BraggEnergy(args.target))).to(u.eV)
        print(f'Energy delta {delta}.')
        # checks that the mode value is the same as we expected
        if delta <= sigma:
            print(f'The difference in angle is acceptable.\n')
            print(f'FINAL ANGLE: {cr.BraggTheta(mode_energy)}')
            break
        # CODE 2 GET THAT THING CHANGE THETA
        i += 1
