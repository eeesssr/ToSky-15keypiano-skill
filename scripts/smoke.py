"""End-to-end fixture. Creates its own 96 BPM melody, then checks the CLI in a temporary folder."""
import sys, tempfile, subprocess, json
from pathlib import Path
from scipy.io.wavfile import write
import numpy as np
from score import SR, KEYS, decode, read_midi, load_score, save_score


def run(script,*args):
    subprocess.run([sys.executable,str(Path(__file__).with_name(script+'.py')),*map(str,args)],check=True)


def test(d, model=None):
    beat, offset = 60/96,.375
    src = np.zeros(round(11*SR),'f')
    lead = [65,69,72,72,74,77,76,72,70,69,67,64,65,72,69,65]
    score = []
    for j,p in enumerate(lead):
        a = offset+j*beat
        t = np.arange(int(.53*SR))/SR
        phase = 2*np.pi*440*2**((p-69)/12)*t
        tone = .42*(np.sin(phase)+.24*np.sin(phase*2)+.12*np.sin(phase*3))*np.exp(-2*t)
        start = round(a*SR)
        src[start:start+len(t)] = tone
        score.append((a,a+.53,p+7,94,'lead' if j>=4 else 'hook'))
        if j%2==0:
            score.append((a,a+.8,[60,65,67,64][j//2%4],59,'back'))
    score.append((offset,offset+.2,72,42,'back'))
    write(d/'in.wav',SR,src)
    subprocess.run(['ffmpeg','-v','error','-i',str(d/'in.wav'),'-b:a','192k',str(d/'test.mp3')],check=True)
    audio = d/'test.mp3'
    run('analyze','analyze',audio,d)
    run('analyze','draft',d,'--bpm',96,'--offset',offset,'--shift',-5)
    draft = load_score(d/'draft.csv',11)
    assert len(draft)>=14 and sum(any(abs(a-offset-j*beat)<.08 and (q-p-7)%12==0 for a,b,q,v,r in draft) for j,p in enumerate(lead))>=14
    save_score(d/'score.csv',score)
    run('review',d,d/'score.csv','--shift',-5)
    assert (d/'charts'/'00000.png').is_file()
    run('render',audio,d/'out','--score',d/'score.csv','--name','自测','--bpm',96)
    notes,stats = read_midi(next((d/'out').glob('*.mid')),11)
    assert len(notes)==len(score)-1 and stats['max_polyphony']>=2
    assert abs(notes[0][0]-offset)<.001 and set(stats['keys'])<=set(KEYS)
    assert len(json.loads((d/'score.collisions.json').read_text())['dropped'])==1
    stereo = decode(next((d/'out').glob('*左*.mp3')))
    right = decode(next((d/'out').glob('*纯*.mp3')),1)[:,0]
    assert len(stereo)==len(src)==len(right) and np.corrcoef(stereo[:,0],src)[0,1]>.99
    assert np.corrcoef(stereo[:,1],right)[0,1]>.99
    save_score(d/'bad.csv',[(0,.2,61,85,'lead')])
    try:
        load_score(d/'bad.csv',11)
    except ValueError:
        pass
    else:
        raise AssertionError('Black key accepted')
    if model:
        run('analyze','analyze',audio,d/'mdx','--model',model)
        assert len(decode(d/'mdx'/'vocals.wav'))==len(src)
    print('PASS')

if __name__=='__main__':
    with tempfile.TemporaryDirectory() as folder:
        test(Path(folder),sys.argv[1] if len(sys.argv)>1 else None)
