"""Render only the MIDI read back from disk, then decode and verify both MP3s."""
import argparse, json, re, subprocess
from pathlib import Path
import numpy as np
from scipy import signal
from score import SR, decode, read_midi, load_score, export, save_score

ASSETS = Path(__file__).resolve().parents[1]/'assets'
CREDIT = ('Salamander Grand Piano by Alexander Holm, CC BY 3.0 '
          'https://creativecommons.org/licenses/by/3.0/ via https://tonejs.github.io/audio/salamander/ '
          'Samples resampled, filtered and mixed from MIDI.')


def piano(notes, length):
    names = ['C4','Ds4','Fs4','A4','C5','Ds5','Fs5','A5','C6']
    bank = {}
    for p in {n[2] for n in notes}:
        k = round((p-60)/3)
        raw = decode(ASSETS/(names[k]+'.mp3'),1)[:,0]
        on = max(np.argmax(abs(raw)>abs(raw).max()*.04)-100,0)
        sample = raw[on:].copy()
        fade = min(len(sample),int(.03*SR))
        sample[-fade:] *= np.linspace(1,0,fade)
        sample = signal.resample(sample,round(len(sample)*2**((60+3*k-p)/12))).astype('f')
        sample *= .115/np.std(sample[:int(.22*SR)])
        for layer,hz in enumerate([2700,4000,6500,11000]):
            bank[p,layer] = signal.sosfilt(signal.butter(2,hz,fs=SR,output='sos'),sample).astype('f')
    y = np.zeros(length,'f')
    last = max(a for a,b,p,v in notes)
    for a,b,p,v in notes:
        start = round(a*SR)
        sample = bank[p,np.searchsorted([50,66,89],v)]
        release = .14 if a>=last-.07 else (.061 if p<72 else .047)
        size = min(len(sample),int((b-a+release*7)*SR),length-start)
        if size<=0:
            raise ValueError('Note outside audio timeline')
        tone = sample[:size].copy()
        tone *= np.exp(-np.maximum(0,np.arange(size)/SR-(b-a))/release)
        y[start:start+size] += tone*(v/92.)**1.71*1.01**(p-73)
    t = np.arange(SR*2)/SR
    ir = np.random.default_rng(72).normal(size=len(t))*np.exp(-t*5.7)
    ir[t<.024] = 0
    ir = signal.sosfilt(signal.butter(2,5900,fs=SR,output='sos'),ir)
    wet = signal.oaconvolve(y,(ir/np.linalg.norm(ir)).astype('f'))[:len(y)]
    y += wet*(y.std()/max(wet.std(),1e-9)*.147)
    y = signal.sosfilt(signal.butter(2,95,fs=SR,btype='highpass',output='sos'),y).astype('f')
    n = min(len(y),round(.012*SR))
    y[-n:] *= np.linspace(1,0,n)
    return .5*np.tanh(y/.5)


def ff_input(channels):
    return ['ffmpeg','-hide_banner','-nostats','-f','f32le','-ar',str(SR),'-ac',str(channels),'-i','-']


def loudness(y):
    log = subprocess.run(ff_input(1)+['-af','ebur128','-f','null','-'],input=y.astype('<f4').tobytes(),
                         capture_output=True,check=True).stderr.decode('utf8','ignore')
    matches = re.findall(r'I:\s+([-0-9.]+) LUFS',log)
    if not matches or float(matches[-1])<=-69 or abs(y).max()<1e-7:
        raise ValueError('Silent/very short signal or missing ebur128')
    return float(matches[-1])


def encode(path, data, rate):
    cmd = ff_input(data.shape[1])+['-loglevel','error','-y','-codec:a','libmp3lame','-b:a',rate,
           '-joint_stereo','0','-metadata','title='+path.stem,'-metadata','comment='+CREDIT,str(path)]
    subprocess.run(cmd,input=data.astype('<f4').tobytes(),check=True)
    decoded = decode(path,data.shape[1])
    if decoded.shape!=data.shape:
        raise ValueError(f'Length mismatch {decoded.shape} vs {data.shape}')
    corr = [float(np.corrcoef(u,v)[0,1]) for u,v in zip(data.T,decoded.T)]
    peak = float(abs(decoded).max())
    if not all(c>.975 for c in corr) or peak>=1:
        raise ValueError(f'Check audio correlation or reduce levels: {corr}, peak {peak}')
    return dict(samples=len(data),correlation=corr,peak=peak)


def render(midi, mix, folder, name):
    notes, stats = read_midi(midi,len(mix)/SR)
    sound = piano(notes,len(mix))
    ll,lr = loudness(mix),loudness(sound)
    target = float(min(-17,ll+20*np.log10(.82/abs(mix).max()),lr+20*np.log10(.82/abs(sound).max())))
    left = mix*10**((target-ll)/20)
    right = sound*10**((target-lr)/20)
    stereo = encode(folder/(name+'_左原曲_右钢琴.mp3'),np.column_stack([left,right]),'320k')
    solo = encode(folder/(name+'_纯钢琴试听.mp3'),right[:,None],'192k')
    return dict(stats,target_lufs=target,comparison=stereo,piano=solo)


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('audio',type=Path)
    parser.add_argument('output',type=Path)
    parser.add_argument('--name',required=True)
    choice = parser.add_mutually_exclusive_group(required=True)
    choice.add_argument('--score',type=Path)
    choice.add_argument('--midi',type=Path,help='Re-render an existing conforming MIDI')
    parser.add_argument('--bpm',type=float)
    parser.add_argument('--meter',default='4/4')
    args = parser.parse_args()
    if Path(args.name).name!=args.name or not args.name.strip():
        parser.error('Choose a simple file stem')
    if args.score and args.bpm is None:
        parser.error('--bpm required with --score')
    args.output.mkdir(parents=True,exist_ok=True)
    mix = decode(args.audio).mean(1)
    duration = len(mix)/SR
    midi = args.midi
    if args.score:
        midi = args.output/(args.name+'_15键单轨钢琴.mid')
        kept, report = export(load_score(args.score,duration),duration,args.bpm,midi,args.meter)
        save_score(args.score.with_suffix('.played.csv'),kept)
        args.score.with_suffix('.collisions.json').write_text(json.dumps(report,indent=2),encoding='utf8')
        print('Dropped backing notes:',len(report['dropped']),'Shortened:',len(report['shortened']))
    print(json.dumps(render(midi,mix,args.output,args.name),indent=2))
