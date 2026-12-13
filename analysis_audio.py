"""In-memory stereo measurements. No device playback or file output."""
import io
import math
import os
from pathlib import Path
import re
import shutil
import subprocess
import wave

import numpy as np

BANDS = (20, 60, 120, 250, 500, 2000, 5000, 10000, 20000)


def codec(args, data=None):
    exe = os.environ.get('AUDIO_MONITOR_FFMPEG') or shutil.which('ffmpeg')
    if not exe or not Path(exe).is_file():
        raise ValueError('FFmpeg is unavailable. Add ffmpeg to PATH or set AUDIO_MONITOR_FFMPEG to its full path.')
    p = subprocess.run([exe, '-hide_banner', '-nostdin', '-nostats', *args],
                       input=data, capture_output=True, creationflags=subprocess.CREATE_NO_WINDOW,
                       timeout=20)
    log = p.stderr.decode('utf-8', 'replace')
    if p.returncode:
        raise ValueError('FFmpeg: ' + log[-400:].strip())
    return p.stdout, log


def reference(path, start, seconds, rate=48000):
    p = Path(path)
    formats = {'.wav':'wav', '.flac':'flac', '.aif':'aiff', '.aiff':'aiff', '.mp3':'mp3'}
    if not p.is_absolute() or not re.match(r'^[A-Za-z]:[\\/]', path) or p.suffix.lower() not in formats:
        raise ValueError('Supply an absolute local Windows WAV, FLAC, AIFF or MP3 file path.')
    if not p.is_file():
        raise ValueError('Reference file not found.')
    raw, _ = codec(['-v','error','-protocol_whitelist','file','-f',formats[p.suffix.lower()],
                    '-ss',str(start),'-i',str(p),'-t',str(seconds),'-map','0:a:0',
                    '-ac','2','-ar',str(rate),'-f','f32le','pipe:1'])
    a = np.frombuffer(raw, '<f4').reshape(-1, 2)
    if len(a) < round(rate*seconds)-2:
        raise ValueError(f'Only {len(a)/rate:.3f} s of reference at {start} s. Choose an earlier start or shorter window.')
    return a[:round(rate*seconds)]


def pcm(rate):
    return ['-f','f32le','-ar',str(rate),'-ac','2','-i','pipe:0']


def loudness(audio, rate):
    _, log = codec([*pcm(rate), '-af', 'ebur128=peak=true:framelog=verbose',
                    '-f','null','-'], audio.tobytes())
    def field(name):
        match = re.search(r'^\s*' + name + r':\s+([-+.\d]+|-inf)\s', log, re.M)
        if not match:
            raise ValueError('FFmpeg ebur128 measurement unavailable.')
        v = float(match.group(1))
        return v if math.isfinite(v) else None
    integrated = field('I')
    return dict(integrated_lufs=integrated if integrated is not None and integrated > -70 else None,
                true_peak_dbtp=field('Peak'))


def preview(audio, rate):
    # A compact, opt-in audition for MCP clients with audio support. Keep
    # levels intact except when the buffer exceeds PCM full scale.
    peak = float(np.max(np.abs(audio)))
    gain = min(1., .999 / max(peak, 1e-12))
    raw, _ = codec(['-v','error',*pcm(rate),'-ar','24000','-ac','2','-f','s16le','pipe:1'],
                   (audio*gain).astype('<f4').tobytes())
    out = io.BytesIO()
    with wave.open(out, 'wb') as w:
        w.setparams((2,2,24000,0,'NONE','not compressed'))
        w.writeframes(raw)
    return out.getvalue(), round(20*math.log10(gain), 2)


def db(a):
    return round(20*math.log10(a), 2) if a > 0 else None


def pulse(flux, hop_s):
    # Search for the strongest repetition within a musical beat range.
    x = np.asarray(flux)
    if len(x)*hop_s < 7.9 or np.std(x) < .02 or np.std(x) < .08*np.mean(x):
        return None
    x = x-x.mean()
    c = np.correlate(x,x,'full')[len(x)-1:]
    c = c/c[0]
    lo, hi = round(60/170/hop_s), round(60/70/hop_s)
    j = lo+np.argmax(c[lo:hi+1])
    if c[j] < .22:
        return None
    denom = c[j-1]+c[j+1]-2*c[j]
    shift = .5*(c[j-1]-c[j+1])/denom if denom < 0 else 0.
    return dict(bpm=round(float(60/(j+np.clip(shift,-.5,.5))/hop_s),1),
                autocorrelation=round(float(c[j]),2))


def spectrum(audio, rate):
    n = 2**int(round(math.log2(rate*.085)))
    hop = round(.01*rate)
    freq = np.fft.rfftfreq(n,1/rate)
    win = np.hanning(n).astype('f')
    frames = np.lib.stride_tricks.sliding_window_view(audio,n,axis=0)[::hop]
    power = np.zeros(len(freq))
    changes = []
    prev = None
    for start in range(0,len(frames),48):
        block = frames[start:start+48] * win
        amp = np.abs(np.fft.rfft(block,axis=2))
        power += np.sum(amp**2,axis=(0,1),dtype='d')
        logmag = np.log1p(amp[:,:,:np.searchsorted(freq,8000)].mean(axis=1)*4096/n)
        if prev is not None:
            logmag = np.vstack((prev,logmag))
        changes.extend(np.maximum(0,np.diff(logmag,axis=0)).sum(axis=1))
        prev = logmag[-1]
    energies = {f'{a}-{b}':power[(freq>=a)&(freq<b)].sum() for a,b in zip(BANDS,BANDS[1:]) if rate/2>=b}
    total = sum(energies.values())
    shares = {name:round(float(100*v/total),3) for name,v in energies.items()} if total else {}
    peaks = np.flatnonzero((power[1:-1]>power[:-2]) & (power[1:-1]>=power[2:]))+1
    peaks = [i for i in peaks if 20 <= freq[i] < 20000 and power[i] > .001*power.max()]
    tones = []
    for i in sorted(peaks,key=lambda i:-power[i])[:5]:
        a,b,c = np.log(power[i-1:i+2]+1e-30)
        tones.append(round(float((i+.5*(a-c)/(a-2*b+c))*rate/n),1))
    return dict(band_energy_pct=shares, strongest_spectral_peaks_hz=tones,
                pulse_estimate=pulse(changes,hop/rate))


def measure(audio, rate):
    if not len(audio) or not np.isfinite(audio).all():
        raise ValueError('Empty audio or invalid samples (NaN/Inf). Check upstream devices.')
    peak = float(np.abs(audio).max())
    l,r = audio.T
    ll = float(np.mean(l*l,dtype='d'))
    rr = float(np.mean(r*r,dtype='d'))
    lr = float(np.mean(l*r,dtype='d'))
    rms = math.sqrt((ll+rr)/2)
    mid, side = max(0,ll+rr+2*lr), max(0,ll+rr-2*lr)
    result = dict(sample_rate=rate, duration_s=round(len(audio)/rate,4), silent=peak<1e-6,
                  sample_peak_dbfs=db(peak), rms_dbfs=db(rms),
                  channel_peak_dbfs=[db(float(np.max(np.abs(x)))) for x in (l,r)],
                  samples_at_or_above_full_scale=int(np.count_nonzero(np.abs(audio)>=1)),
                  crest_db=db(peak/rms) if rms else None,
                  lr_correlation=round(max(-1.,min(1.,lr/math.sqrt(ll*rr))),4) if ll*rr else None,
                  side_energy_pct=round(side*100/(mid+side),2) if mid+side else None)
    if not result['silent']:
        result.update(loudness(audio,rate))
        result.update(spectrum(audio,rate))
        result['rms_dbfs_by_second'] = [db(math.sqrt(np.mean(audio[i:i+rate]**2,dtype='d')))
                                        for i in range(0,len(audio),rate)]
    return result


def compare(live, ref):
    delta = {}
    for key in ('integrated_lufs','true_peak_dbtp','rms_dbfs','crest_db','lr_correlation','side_energy_pct'):
        if live.get(key) is not None and ref.get(key) is not None:
            delta[key] = round(live[key]-ref[key],3)
    ref_bands = ref.get('band_energy_pct',{})
    delta['band_energy_percentage_points'] = {k:round(v-ref_bands[k],3)
        for k,v in live.get('band_energy_pct',{}).items() if k in ref_bands}
    return delta
