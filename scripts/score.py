"""Shared score format and timeline-preserving MIDI I/O."""
import csv
import math
import subprocess
from pathlib import Path
import mido
import numpy as np

SR = 44100
KEYS = (60,62,64,65,67,69,71,72,74,76,77,79,81,83,84)
LEVEL = {'lead': 3, 'hook': 3, 'fill': 2, 'back': 1}
FIELDS = ['start_s','end_s','pitch','velocity','role']


def decode(path, channels=2):
    data = subprocess.check_output(['ffmpeg','-v','error','-nostdin','-i',str(Path(path).resolve()),
                                    '-map','0:a:0','-ar',str(SR),'-ac',str(channels),'-f','f32le','-'])
    sound = np.frombuffer(data, '<f4').reshape(-1,channels)
    if not len(sound) or not np.isfinite(sound).all():
        raise ValueError('Empty or invalid audio')
    return sound


def save_score(path, rows):
    with Path(path).open('w', encoding='utf-8', newline='') as f:
        writer = csv.writer(f)
        writer.writerow(FIELDS)
        writer.writerows(sorted(rows))


def load_score(path, duration):
    result = []
    with Path(path).open(encoding='utf-8-sig', newline='') as f:
        reader = csv.DictReader(f)
        if reader.fieldnames != FIELDS:
            raise ValueError(f'Expected {FIELDS}')
        for i, row in enumerate(reader, 2):
            a,b,p,v,r = (fn(row[k]) for fn,k in zip((float,float,int,int,str), FIELDS))
            if not (0 <= a < b <= duration+.00051 and p in KEYS and 1 <= v <= 127 and r in LEVEL):
                raise ValueError(f'Invalid score line {i}: {row}')
            result.append((a,min(b,duration),p,v,r))
    if not result:
        raise ValueError('Score has no notes')
    return result


def resolve(rows):
    kept, dropped, cuts = [], [], []
    for key in KEYS:
        chosen = []
        for row in sorted((n for n in rows if n[2]==key), key=lambda n:(-LEVEL[n[4]],-n[3],n[0])):
            a,b,p,v,r = row
            if any(abs(s-a)<(.035 if LEVEL[r]==LEVEL[z]==3 else .068) or
                   (LEVEL[z]>LEVEL[r] and s<=a<e+.045) for s,e,_,_,z in chosen):
                if LEVEL[r]==3:
                    raise ValueError(f'Conflicting main attacks, edit score: {row}')
                dropped.append(row)
            else:
                chosen.append(row)
        chosen.sort()
        for j,(a,b,p,v,r) in enumerate(chosen):
            if j+1<len(chosen):
                gap = chosen[j+1][0]-a
                end = min(b,a+gap-min(.022,.2*gap))
                if end < b-.001:
                    cuts.append([a,b,p,v,r,end])
                b = end
            if b-a < .025:
                if LEVEL[r]==3:
                    raise ValueError(f'Main note too short at {a}s')
                dropped.append((a,b,p,v,r))
            else:
                kept.append((a,b,p,v,r))
    if not kept:
        raise ValueError('No playable notes')
    return sorted(kept), dropped, cuts


def export(rows, duration, bpm, path, meter='4/4'):
    if not math.isfinite(bpm) or not 4<=bpm<=600:
        raise ValueError('Invalid quarter-note BPM')
    numerator, denominator = map(int, meter.split('/'))
    notes, dropped, cuts = resolve(rows)
    midi = mido.MidiFile(type=0,ticks_per_beat=960)
    track = midi.add_track('15 Key Piano')
    tempo = mido.bpm2tempo(bpm)
    track.extend([mido.MetaMessage('set_tempo',tempo=tempo),
                  mido.MetaMessage('time_signature',numerator=numerator,denominator=denominator),
                  mido.MetaMessage('key_signature',key='C'),
                  mido.Message('program_change',program=0,channel=0)])
    def ticks(sec):
        return round(sec*960000000/tempo)
    events = []
    for a,b,p,v,_ in notes:
        events.extend([(ticks(a),1,p,v),(ticks(b),0,p,0)])
    last = 0
    for t,on,p,v in sorted(events):
        track.append(mido.Message('note_on' if on else 'note_off',channel=0,note=p,velocity=v,time=t-last))
        last = t
    track.append(mido.MetaMessage('end_of_track',time=ticks(duration)-last))
    midi.save(str(path))
    actual, stats = read_midi(path, duration)
    tolerance = tempo/960000000*.51 + 1e-6
    if len(actual)!=len(notes) or any(abs(a-x)>tolerance or abs(b-y)>tolerance or (p,v)!=(q,w)
        for (a,b,p,v,_),(x,y,q,w) in zip(sorted(notes,key=lambda n:(n[2],n[0])),sorted(actual,key=lambda n:(n[2],n[0])))):
        raise ValueError('MIDI roundtrip mismatch')
    return notes, dict(stats, dropped=dropped, shortened=cuts)


def read_midi(path, duration):
    midi = mido.MidiFile(str(path))
    if midi.type!=0 or len(midi.tracks)!=1:
        raise ValueError('Need one Type 0 track')
    active, notes, peak, pos, program = {}, [], 0, 0., False
    for msg in midi:
        pos += msg.time
        if msg.is_meta:
            if msg.type=='key_signature' and msg.key!='C':
                raise ValueError('Unexpected key signature')
            continue
        if getattr(msg,'channel',None)!=0:
            raise ValueError(str(msg))
        if msg.type=='program_change' and msg.program==0:
            program = True
            continue
        if not program or msg.type not in ('note_on','note_off') or msg.note not in KEYS:
            raise ValueError(str(msg))
        if msg.type=='note_on' and msg.velocity:
            if msg.note in active:
                raise ValueError(f'Overlapping key {msg.note} at {pos}')
            active[msg.note] = (pos,msg.velocity)
            peak = max(peak,len(active))
        else:
            if msg.note not in active:
                raise ValueError('Unmatched note off')
            a,v = active.pop(msg.note)
            if pos<=a:
                raise ValueError('Zero length note')
            notes.append((a,pos,msg.note,v))
    if active or not notes or abs(pos-duration)>max(.002, .51*mido.tick2second(1,midi.ticks_per_beat,15000000)):
        raise ValueError(f'Check notes and duration: MIDI {pos:.5f}s, audio {duration:.5f}s')
    return sorted(notes), dict(seconds=pos,notes=len(notes),max_polyphony=peak,keys=sorted({n[2] for n in notes}))
