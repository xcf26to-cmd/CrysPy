from AmptekControl import SDD
import argparse as ar

ROOT = '/mnt/c/Users/XCF/'

formatter = ar.ArgumentDefaultsHelpFormatter
parser = ar.ArgumentParser(formatter_class=formatter)
parser.add_argument('-path', type=str, help='npz file path', default='./', required=False)
parser.add_argument('-time', type=str, help='livetime', default='120', required=False)
parser.add_argument('-name', type=str, help='name', default='', required=False)
parser.add_argument('-function', type=str, help='function(r, e, s)', default='', required=True)
args = parser.parse_args()

Amp = SDD()

def writeValues(fileName, values):
    with open(ROOT + args.path + fileName, "w") as f:
        f.write("\n".join(str(v) for v in values) + "\n")

def rate(args):
    print("Acquiring Rate")
    writeValues("rate.txt", [Amp.GetRate()])

def energy(args):
    print("Acquiring Energy")
    _, _, par, cov = Amp.Acquire(livetime=float(args.time))
    #amplitude, mean, sigma, then the variances of the three
    writeValues("energy.txt", list(par) + [cov[0][0], cov[1][1], cov[2][2]])

def standardSDD(args, path):
    print("Acquiring Spectrum")
    Amp.SaveAndAcquire(livetime=float(args.time), path=path, name=args.name)

if __name__== "__main__":
    path = ROOT if args.path == './' else ROOT + args.path
    print(path)
    if args.function == "r":
        rate(args)
    elif args.function == "e":
        energy(args)
    else:
        standardSDD(args, path)
