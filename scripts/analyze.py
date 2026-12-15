"""Local MDX vocal extraction, pitch trace, attack grid and accompaniment evidence."""
import argparse, csv, hashlib, json
from pathlib import Path
import numpy as np
from scipy import signal, ndimage
from scipy.fft import rfft
from score import SR, decode, save_score, KEYS

MODEL_SHA = '534b2070fcc7df514b13ef660dc8cbb328679c2374d04354a5c42bb14ecce111'
PC = 'C C# D D# E F F# G G# A A# B'.split()
HOP = 882

def vocals(x, model):
    import onnxruntime as ort
    if hashlib.sha256(model.read_bytes()).hexdigest() != MODEL_SHA:
        raise ValueError('Expect UVR-MDX-NET-Voc_FT.onnx, check SHA256')
    opt = ort.SessionOptions()
    opt.intra_op_num_threads = 6
    opt.inter_op_num_threads = 1
    sess = ort.InferenceSession(str(model),opt,providers=['CPUExecutionProvider'])
    n,h,k,pad = 7680,1024,255*1024,28*1024
    padded = np.pad(x,((pad,k),(0,0)))
    out = np.zeros(len(x),np.float32)
    for i in range(0,len(x),k-2*pad):
        a = signal.stft(padded[i:i+k].T,nperseg=n,noverlap=n-h)[2]*(n/2)
        a[:,:3] = 0
        data = np.stack((a.real,a.imag),axis=1).reshape(1,4,-1,256)[:,:,:3072].copy()
        z = sess.run(None,{sess.get_inputs()[0].name:data})[0].reshape(2,2,-1,256)
        a[:,:3072] = z[:,0]+1j*z[:,1]
        a[:,3072:] = 0
        y = signal.istft(a/(n/2),nperseg=n,noverlap=n-h)[1].mean(0)
        length = min(k-2*pad,len(x)-i)
        out[i:i+length] = y[pad:pad+length]
        print(f'Vocals {100*(i+length)/len(x):.0f}%',flush=True)
    return out


def spectra(y, width, hop, fft, bins):
    windows = np.lib.stride_tricks.sliding_window_view(np.pad(y,width//2),width)[::hop]
    win = np.hanning(width).astype('f')
    for i in range(0,len(windows),192):
        yield abs(rfft(windows[i:i+192]*win,fft)[:,:bins])/width


def tempo(m):
    h = 220
    last = np.zeros((1,1025),'f')
    flux = []
    for a in spectra(m,2048,h,2048,1025):
        z = np.log1p(8192*a)
        flux.extend(np.maximum(0,np.diff(np.vstack([last,z]),axis=0)).mean(1))
        last = z[-1:]
    flux = np.asarray(flux)
    n = max(262144,2**(len(flux)-1).bit_length())
    amps = abs(rfft(flux-flux.mean(),n))
    bpm = np.fft.rfftfreq(n,h/SR)*60
    peaks = signal.find_peaks(amps, distance=max(1,int(2/bpm[1])))[0]
    peaks = peaks[(bpm[peaks]>=50)&(bpm[peaks]<=220)]
    candidates = []
    time = np.arange(len(flux))*h/SR
    for k in peaks[np.argsort(-amps[peaks])[:8]]:
        period = 60/bpm[k]
        phase = np.bincount(np.rint((time%period)/period*128).astype(int)%128,weights=flux,minlength=128)
        offset = ndimage.gaussian_filter1d(phase,2,mode='wrap').argmax()/128*period
        candidates.append([round(float(bpm[k]),3),round(float(offset),4),round(float(amps[k]),2)])
    return candidates, time, flux


def trace(y, low, high):
    p = np.arange(low,high+.01,.1)
    idx = np.rint(440*2**((p-69)/12)*8192/SR*np.arange(1,7)[:,None]).astype(int)
    result = []
    for a in spectra(y,3072,HOP,8192,4097):
        power = a**.74
        score = sum(w*power[:,j] for w,j in zip([1,.78,.56,.43,.32,.23],idx))
        k = score.argmax(1)
        energy = np.linalg.norm(a,axis=1)
        result.append(np.column_stack([p[k],energy,score.max(1)/(1e-8+power.max(1))]))
    return np.vstack(result).T


def evidence(y):
    frames = []
    chroma = np.zeros(12)
    for a in spectra(y,10584,4410,16384,820):
        for row in a:
            peaks = signal.find_peaks(row,distance=5)[0]
            peaks = peaks[peaks>=15]
            peaks = peaks[np.argsort(-row[peaks])[:18]]
            peaks = peaks[row[peaks]>row.max()*.065]
            l,c,r = row[peaks-1],row[peaks],row[peaks+1]
            hz = (peaks+.5*(l-r)/(l+r-2*c-1e-10))*SR/16384
            pitches = np.rint(69+12*np.log2(hz/440)).astype(int)
            chroma += np.bincount(pitches%12,weights=c,minlength=12)
            frames.append(' '.join(f'{q}:{amp:.4f}' for q,amp in zip(pitches,c)))
    return chroma, frames


def analyze(args):
    x = decode(args.audio)
    m = x.mean(1)
    if abs(m).max()<1e-6:
        raise ValueError('Silent or phase-cancelled mix')
    if not 28<=args.low<args.high<=101:
        raise ValueError('Select MIDI limits between 28 and 101')
    folder = args.work
    folder.mkdir(parents=True,exist_ok=True)
    if args.model:
        lead = vocals(x,args.model)
        from scipy.io.wavfile import write
        write(folder/'vocals.wav',SR,lead)
    elif args.stem:
        lead = decode(args.stem).mean(1)
        if len(lead)!=len(m):
            raise ValueError('Aligned stem required')
    else:
        lead = m
    candidates,t,flux = tempo(m)
    pitch,energy,harmonic = trace(lead,args.low,args.high)
    times = np.arange(len(pitch))*.02
    attack = np.interp(times,t,ndimage.maximum_filter1d(flux,5))
    hist,mix = evidence(m)
    _,bed = evidence(m-lead if args.model or args.stem else (x[:,0]-x[:,1])*.5)
    ranks = sorted([(round(float(hist[(np.array(KEYS[:7])+i)%12].sum()/max(hist.sum(),1e-10)),4),
                     PC[i],PC[(i+9)%12],(6-i)%12-6) for i in range(12)],reverse=True)
    info = dict(seconds=len(m)/SR,tempo_bpm_phase_s_strength=candidates,
                coverage_major_minor_shift=ranks[:5],lead='stem' if args.model or args.stem else 'mix',
                bed='residual' if args.model or args.stem else 'side')
    (folder/'info.json').write_text(json.dumps(info,indent=2),encoding='utf8')
    np.savez(folder/'data.npz',time=times,pitch=pitch,energy=energy,attack=attack,duration=len(m)/SR,
             flux=flux,onset_time=t,source_sha=hashlib.sha256(x.tobytes()).hexdigest())
    np.savetxt(folder/'trace.csv',np.column_stack([times,pitch,energy,harmonic,attack]),delimiter=',',
               header='time_s,source_midi,energy,harmonic_score,mix_attack',comments='',fmt='%.5f')
    with (folder/'peaks.csv').open('w',encoding='utf8',newline='') as f:
        w = csv.writer(f)
        w.writerow(['time_s','mix_peaks','bed_peaks'])
        w.writerows((round(i*.1,2),u,v) for i,(u,v) in enumerate(zip(mix,bed)))
    print(json.dumps(info))


def fit_phrase(pitches, shift):
    # Choose octave and neighbour on the white keys jointly, penalizing contour changes.
    q = np.array(KEYS)
    p = np.array(pitches)+shift
    costs = ((q[None,:]-p[:,None]+6)%12-6)**2*12 + .022*(q-74)**2
    prev = []
    for i in range(1,len(p)):
        delta = p[i]-p[i-1]
        gap = q[None,:]-q[:,None]
        matrix = costs[i-1,:,None]+np.minimum((gap-delta)**2*.95,40)+4*(gap*delta<0)
        prev.append(matrix.argmin(axis=0))
        costs[i] += matrix.min(0)
    route = [costs[-1].argmin()]
    for back in reversed(prev):
        route.append(back[route[-1]])
    return q[route[::-1]].tolist()


def draft(args):
    z = np.load(args.work/'data.npz')
    t,e = z['time'],z['energy']
    if not 0<args.gate<1 or not 4<=args.bpm<=600:
        raise ValueError('Check gate and quarter-note bpm')
    pitch = np.rint(ndimage.median_filter(z['pitch'],5)).astype(int)
    pitch[e<=np.percentile(e,95)*args.gate] = 0
    splits = np.flatnonzero(np.diff(pitch)!=0)+1
    dips = signal.find_peaks(-e,prominence=np.percentile(e,95)*.14,distance=5)[0]
    dips = [j for j in dips if e[j]<.48*max(e[j-3:j+4],default=0) and 3<=j<len(t)-3]
    bounds = sorted(set([0,*splits,*dips,len(t)]))
    beat = 60/args.bpm
    def snap(s):
        grid = args.offset+round((s-args.offset)*4/beat)*beat/4
        return round(float(np.clip(grid if abs(grid-s)<.028 else s,0,float(z['duration']))),4)
    raw = []
    for i,j in zip(bounds,bounds[1:]):
        if pitch[i] and j-i>=4 and snap(j*.02)-snap(i*.02)>.04:
            raw.append((snap(i*.02),snap(j*.02),int(pitch[i])))
    rows = []
    i = 0
    while i<len(raw):
        j = i+1
        while j<len(raw) and raw[j][0]-raw[j-1][1]<.38 and raw[j][0]-raw[i][0]<beat*16:
            j += 1
        mapped = fit_phrase([p for a,b,p in raw[i:j]],args.shift)
        rows.extend((a,b,q,93,'lead') for (a,b,p),q in zip(raw[i:j],mapped))
        i = j
    save_score(args.work/'draft.csv',rows)
    with (args.work/'beats.csv').open('w',encoding='utf8',newline='') as f:
        w = csv.writer(f)
        w.writerow(['beat','expected_s','strongest_attack_s','error_ms','strength'])
        times = z['onset_time']
        flux = z['flux']
        for k in range(int(np.ceil(-args.offset/beat)),int(np.ceil((float(z['duration'])-args.offset)/beat))):
            s = args.offset+k*beat
            l,r = np.searchsorted(times,[s-.21*beat,s+.21*beat])
            if r>l:
                peak = l+np.argmax(flux[l:r])
                w.writerow([k,round(s,4),round(times[peak],4),round((times[peak]-s)*1000,1),round(flux[peak],4)])
    print(f'{len(rows)} candidate notes. Review and arrange before export.')

if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest='command',required=True)
    a = commands.add_parser('analyze')
    a.add_argument('audio',type=Path)
    a.add_argument('work',type=Path)
    group = a.add_mutually_exclusive_group()
    group.add_argument('--model',type=Path)
    group.add_argument('--stem',type=Path)
    a.add_argument('--low',type=int,default=42)
    a.add_argument('--high',type=int,default=87)
    b = commands.add_parser('draft')
    b.add_argument('work',type=Path)
    b.add_argument('--shift',type=int,required=True)
    b.add_argument('--bpm',type=float,required=True)
    b.add_argument('--offset',type=float,required=True)
    b.add_argument('--gate',type=float,default=.12)
    args = parser.parse_args()
    (analyze if args.command=='analyze' else draft)(args)
