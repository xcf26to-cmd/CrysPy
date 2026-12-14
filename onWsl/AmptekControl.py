import numpy as np
import time
import amptek_hardware_interface as Amp
from datetime import datetime as dt
from matplotlib import pyplot as plt
from scipy.optimize import curve_fit

NCHN = 8192
CHANNELS = np.arange(NCHN, dtype=float)     #channel number (left edge of every bin)
BIN_EDGES = np.arange(NCHN + 1, dtype=float)
LOG_FIT = r"/mnt/c/Users/XCF/Desktop/PiMoveLogs/logFitEnergy.txt"

class SDD(object):

    def __init__(self):
        self.itSelf = Amp.AmptekHardwareInterface()
        self.itSelf.connectUSB(-1)
        self.CalP0 = -0.03544731540487446
        self.CalP1 = 0.0015013787118821926
        self.sigmaP0 = 0.0004
        self.sigmaP1 = 9.6e-8
        self.energyAxis = self.Chn2Energy(CHANNELS)

    def _Run(self, livetime, poll):
        """Starts an acquisition of `livetime` seconds; yields the status every `poll` seconds"""
        self.itSelf.ClearSpectrum()
        self.itSelf.SetPresetAccumulationTime(livetime)
        self.itSelf.Enable()
        try:
            while True:
                time.sleep(poll)
                status = self.itSelf.updateStatus(-1)
                yield status
                if not status.IsEnabled():
                    break
        finally:
            self.itSelf.Disable()

    def Acquire(self, livetime=60):
        """Acquire spectrum for livetime seconds, return spectrum and fit params"""
        start = self.GetTime()
        print("Acquisition started")
        fig, ax = plt.subplots(figsize=(15, 8))
        par = cov = None
        par0 = (None, None, None)   #last fit in channels: initial guess of the next one
        for status in self._Run(livetime, poll=1):
            utilData = [status.AccTime(), status.FastCount(), status.SlowCount(),
                        status.DeadTime(), status.FastCount()/status.AccTime(), start]
            y = np.array(self.itSelf.GetSpectrum())
            self.Plotter(ax, y)
            if y.sum() >= 150:
                text = (f"Accumulation Time: {np.round(status.AccTime(),2)}s\nFast Counts: {status.FastCount()}\n"
                        f"Slow Counts: {status.SlowCount()}\nDead Time: {np.round(status.DeadTime(),2)}%\n"
                        f"Rate: {np.round(status.FastCount()/status.AccTime(), 2)} Hz")
                try:
                    par, cov, chi2, par0 = self.FitAround(y, *par0)
                    self.LogFitEnergy(*par0, chi2)
                    if chi2 <= 100:
                        self.plotGauss(ax, amplitude=par[0], mean=par[1], sigma=par[2], nsigma=3)
                    text += (f"\nMean: {np.round(par[1],3)} +- {np.round(np.sqrt(cov[1][1]),3)} keV"
                             f"\nSigma: {np.round(par[2],3)} +- {np.round(np.sqrt(cov[2][2]),3)} keV"
                             f"\nChi2: {np.round(chi2,2)}")
                except Exception as e:
                    print(f"Fit failed: {e}")
                ax.text(9, 0.6*y.max(), text, fontsize = 14,
                        bbox=dict(boxstyle='round', fc='white', ec='blue', alpha=1))
            plt.draw()
            plt.pause(1)
            plt.cla()
        plt.close(fig)
        utilData.append(self.GetTime())
        return y, np.array(utilData), par, cov

    def Chn2Energy(self, x, q=True):
        """Channel -> energy [keV]. q=False for a width (no offset)"""
        return x*self.CalP1 + (self.CalP0 if q else 0.)

    def Chn2keV(self, chn):
        return self.Chn2Energy(chn)

    def Chn2EnergyVariance(self, x, sigmax=0, q=True):
        """Variance [keV^2] of Chn2Energy(x, q); x and sigmax in channels"""
        return (x*self.sigmaP1)**2 + (self.sigmaP0**2 if q else 0.) + (self.CalP1*sigmax)**2

    def FitAround(self, data, amplitude=None, mean=None, sigma=None, verbose=True):
        if amplitude is None:
            amplitude = data.max()
        if mean is None:
            mean = int(np.argmax(data))
        if sigma is None:
            sigma = 0.1*mean
        initial_guess = [amplitude, mean, sigma]
        if verbose:
            print(f"Initial guess for fit: ({amplitude} , {mean}, {sigma}) chn")
        par0, cov, chi2 = fit_Gaushistogram(data, BIN_EDGES, xmin=0.95*mean, xmax=1.05*mean, initial_pars=initial_guess)
        par = [par0[0], self.Chn2Energy(par0[1]), self.Chn2Energy(par0[2], False)]
        cov[1][1] = self.Chn2EnergyVariance(par0[1], np.sqrt(cov[1][1]))
        cov[2][2] = self.Chn2EnergyVariance(par0[2], np.sqrt(cov[2][2]), q=False)
        if verbose:
            print(f"Fitted parameters: ({par0[0]} , {par0[1]}, {par0[2]}) chn.\nChi2: {chi2}")
            print(f"Fitted parameters: ({par[0]} , {par[1]}, {par[2]}) keV.\nChi2: {chi2}")
        return par, cov, chi2, par0

    def GetGain(self):
        return self.itSelf.GetTextConfiguration('GAIN')

    def GetRate(self, livetime=15):
        print("Rate measurement enabled.")
        for status in self._Run(livetime, poll=0.2):
            pass
        rate = status.FastCount() / status.AccTime()
        print(f"Rate: {rate} +- {np.sqrt(status.FastCount()) / status.AccTime()} Hz")
        return rate

    def GetTime(self):
        return time.time()

    def LogFitEnergy(self, amp, mean, sigma, chi2):
        with open(LOG_FIT, "a") as f:
            f.write(f"{amp} \n {mean} \n {sigma} \n {chi2} \n -------- \n")

    def PingPong(self):
        P = self.itSelf.Ping()
        print('Ping: ',P)
        return P

    def plotGauss(self, ax, amplitude, mean, sigma, nsigma=1):
        x = np.linspace(mean-nsigma*sigma,mean+nsigma*sigma,1000)
        ax.plot(x, gaussian_model(x, amplitude, mean, sigma), color='blue', marker='')

    def Plotter(self, ax, y=None):
        if y is None:
            y = np.array(self.itSelf.GetSpectrum())
        ax.grid()
        ax.set_xlim(0, self.energyAxis[-1])
        fSize = 16
        ax.set_xlabel('Energy [keV]', fontsize = fSize)
        ax.set_ylabel('Counts [#]', fontsize = fSize)
        ax.step(self.energyAxis, y, where='pre', color = 'red')

    def SaveAndAcquire(self, livetime, path='./', name=None):
        data, utilData, _, _ = self.Acquire(livetime)
        now = dt.now()
        oFile = path + f"{'file' if name is None else name}_{now.year}_{now.month}_{now.day}_{now.hour}_{now.minute}"
        print(f'Saving Data in: {oFile}')
        np.savez(oFile, spectrum = data, utils = utilData)
        return data, utilData


def fit_Gaushistogram(counts,bins,xmin=-100000,xmax=100000, initial_pars=(1,1,1), parsBoundsLow=-np.inf, parsBoundsUp=np.inf, verbose=False):
    bin_centers = get_centers(bins)
    _mask = (counts > 0)&(bin_centers>xmin)&(bin_centers<xmax)
    y_data=counts[_mask]
    x_data=bin_centers[_mask]
    if verbose:
        print("y_data=",y_data)
        print("len(y_data)=",len(y_data))
        print("sum(y_data)=", np.sum(y_data))
        print("Bounds=",(parsBoundsLow, parsBoundsUp ))
    popt, pcov = curve_fit(gaussian_model, x_data, y_data, p0=initial_pars, absolute_sigma=True, sigma=np.sqrt(y_data),
                           bounds=(parsBoundsLow, parsBoundsUp), maxfev=5000)
    popt[2] = abs(popt[2])   #the model depends on sigma**2: keep the positive solution
    y_fit = gaussian_model(x_data, *popt)
    chisq = (((y_data - y_fit)**2)/y_fit).sum()
    ndof = len(y_data) - len(popt)
    redChi2 = chisq/ndof
    print("fitting histo, chi2=",chisq," ndof=",ndof,"  red chi2=",redChi2)
    return popt, pcov, redChi2

def gaussian_model(x, amplitude, peak, sigma):
    return amplitude * np.exp(-0.5 * ((x - peak)**2. / sigma**2.))

def get_centers(bins):
    bins = np.asarray(bins, dtype=float)
    return 0.5*(bins[1:] + bins[:-1])
