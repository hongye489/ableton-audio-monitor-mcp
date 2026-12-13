"""Run beside native-qa.cjs in standalone Max while DSP is active."""
import base64
import io
import json
from pathlib import Path
import subprocess
import sys
import time
import tempfile
import wave
import numpy as np
import capture

qa_pid=int(sys.argv[1])
started=time.time()
end=time.monotonic()+40
while time.monotonic()<end:
    found=[t for t in capture.status() if t.get('host_pid')==qa_pid and t.get('buffered_s',0)>3]
    if found:
        break
    time.sleep(.3)
else:
    raise SystemExit('NO ACTIVE QA TAP: '+str(capture.status()))
print(found)
tap=found[0]['tap']
with subprocess.Popen([sys.executable,'-B','server.py'],stdin=subprocess.PIPE,stdout=subprocess.PIPE) as p:
    def send(method,params):
        p.stdin.write(json.dumps(dict(id=1,jsonrpc='2.0',method=method,params=params)).encode()+b'\n')
        p.stdin.flush()
        return json.loads(p.stdout.readline())['result']
    def call(name,**kw):
        r=send('tools/call',dict(name=name,arguments=dict(tap=tap,**kw)))
        assert not r.get('isError'), r['content'][0]
        return r
    print(send('initialize',{'protocolVersion':'2025-11-25'}))
    print([t['name'] for t in send('tools/list',{})['tools']])
    listen=call('listen',seconds=2)
    a=listen['structuredContent']['live']
    print(a)
    np.testing.assert_allclose(a['channel_peak_dbfs'],[-12.04,-18.06],atol=.03)
    with wave.open(io.BytesIO(base64.b64decode(listen['content'][1]['data'])),'rb') as w:
        assert w.getnframes()==48000 and w.getnchannels()==2 and w.getframerate()==24000
        stereo=np.frombuffer(w.readframes(48000),'<i2').reshape(-1,2)
        freqs=np.argmax(np.abs(np.fft.rfft(stereo,axis=0)),axis=0)/2
        print('MCP audition L, R',freqs)
        np.testing.assert_allclose(freqs,[997,1723],atol=.5)
    with tempfile.TemporaryDirectory() as tmp:
        ref = Path(tmp) / 'tones.wav'
        ref.write_bytes(base64.b64decode(listen['content'][1]['data']))
        r=call('compare_reference',seconds=2,fresh=True,path=str(ref),start_s=0)
        assert abs(r['structuredContent']['live_minus_reference']['rms_dbfs']) < .05
    print('Fresh comparison',r['structuredContent']['live_minus_reference'])
    p.stdin.close()
    p.wait(5)
report=Path('build/host-test.json')
for i in range(100):
    if report.exists() and report.stat().st_mtime>started and report.stat().st_size:
        break
    time.sleep(.1)
assert report.stat().st_mtime>started
data=json.loads(report.read_text())
print('Direct path: count, min, max',data)
for k,peak in [('l',.25),('r',.125),('dl',0),('dr',0)]:
    assert data[k][0]>20
    np.testing.assert_allclose(data[k][1:],peak,atol=1e-4 if len(k)==1 else 1e-6)
print('Stereo direct path and material in MCP checked.')
