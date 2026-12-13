"""Windows tests for buffered audio, metering, and the MCP stdio transport."""
import base64
import io
import json
import mmap
import os
import subprocess
import sys
import tempfile
import unittest
import wave
from pathlib import Path
from unittest.mock import patch
import numpy as np
import analysis_audio as audio
import capture
import server


class MonitorTests(unittest.TestCase):
    @patch.object(capture, 'MAPPING_PREFIX', f'Local\\AudioMonitorTest_{os.getpid()}_')
    def test_wrap_and_stale_stream(self):
        rate = 48000
        cap = 31*rate
        slot = 1
        name = f'{capture.MAPPING_PREFIX}{slot}'
        with mmap.mmap(-1,64+8*cap,tagname=name) as m:
            def publish(tick):
                capture.HEADER.pack_into(m,0,b'LYTAP01',rate,cap,os.getpid(),0,2,cap+rate*3,tick)
            samples = np.arange(cap,dtype='f')
            m[64:] = np.column_stack((samples,-samples)).tobytes()
            publish(capture.ticks())
            data,sr,info = capture.snapshot(slot,30)
            self.assertEqual(sr,rate)
            self.assertEqual(info['host_pid'],os.getpid())
            self.assertEqual(data.shape,(rate*30,2))
            np.testing.assert_array_equal(data[:,0],np.roll(samples,-4*rate)[:rate*30])
            np.testing.assert_array_equal(data[:,1],-data[:,0])
            publish(capture.ticks()-1000)
            with self.assertRaisesRegex(ValueError,'stopped'):
                capture.snapshot(slot,1)

    def test_stereo_and_silence(self):
        rate=48000
        s=(.25*np.sin(2*np.pi*1000*np.arange(rate)/rate)).astype('f')
        silent=audio.measure(np.zeros((rate,2),'f'),rate)
        self.assertTrue(silent['silent'])
        self.assertIsNone(silent['lr_correlation'])
        for sign in [-1,1]:
            m=audio.measure(np.column_stack((s,sign*s)),rate)
            self.assertEqual(m['lr_correlation'],sign)
            self.assertEqual(m['side_energy_pct'],50*(1-sign))
            self.assertAlmostEqual(m['rms_dbfs'],-15.05,places=2)
            self.assertAlmostEqual(m['true_peak_dbtp'],-12.04,delta=.15)
            self.assertAlmostEqual(m['integrated_lufs'],-12.04,delta=.2)
            self.assertAlmostEqual(m['strongest_spectral_peaks_hz'][0],1000,delta=.5)
            self.assertEqual(m['band_energy_pct']['500-2000'],100.)
        with self.assertRaisesRegex(ValueError,'invalid samples'):
            audio.measure(np.full((rate,2),np.nan,'f'),rate)

    def test_listen_and_reference(self):
        rate = 48000
        t = np.arange(rate) / rate
        stereo = np.column_stack([.25*np.sin(2*np.pi*f*t) for f in (997,1723)]).astype('f')
        with patch.object(capture, 'snapshot', return_value=(stereo, rate, {'tap':1})):
            result = server.call('listen', {'seconds':1})
            wav = base64.b64decode(result['content'][1]['data'])
            with wave.open(io.BytesIO(wav)) as w:
                self.assertEqual(w.getparams()[:4], (2,2,24000,24000))
                pcm = np.frombuffer(w.readframes(24000), '<i2').reshape(-1,2)
                np.testing.assert_array_equal(np.argmax(abs(np.fft.rfft(pcm,axis=0)),axis=0), [997,1723])
            with tempfile.TemporaryDirectory() as tmp:
                ref = Path(tmp) / 'reference.wav'
                ref.write_bytes(wav)
                args = {'seconds':1,'path':str(ref)}
                analysis = server.call('analyze_reference',args)
                self.assertEqual(len(analysis['content']),1)
                comparison = server.call('compare_reference',args)
                delta = comparison['structuredContent']['live_minus_reference']
                self.assertAlmostEqual(delta['rms_dbfs'],0,delta=.05)
                with self.assertRaisesRegex(ValueError,'shorter window'):
                    server.call('analyze_reference',dict(args,seconds=2))

    def test_device_connections(self):
        raw = Path('dist/Ableton Audio Monitor.amxd').read_bytes()
        self.assertEqual(raw[:4], b'ampf')
        self.assertEqual(int.from_bytes(raw[28:32],'little'),len(raw)-32)
        p = json.loads(raw[32:-1])['patcher']
        boxes = {i['box']['id']: i['box'] for i in p['boxes']}
        self.assertEqual([boxes[k]['text'] for k in ('in','out','tap')],
                         ['plugin~','plugout~','lyaudiotap~'])
        self.assertEqual(boxes['display']['textfile']['text'].splitlines(),
                         Path('display.js').read_text('utf8').splitlines())
        for target in ('out','tap'):
            routes = [w['patchline'] for w in p['lines'] if w['patchline']['destination'][0]==target]
            for c in (0,1):
                self.assertIn({'source':['in',c], 'destination':[target,c]}, routes)
            if target=='out':
                self.assertEqual(len(routes),2)

    def test_stdio_and_bad_inputs(self):
        messages = [('initialize',dict(protocolVersion='2025-06-18')),
                    ('notifications/initialized',{}),('tools/list',{}),
                    ('tools/call',dict(name='listen',arguments=dict(seconds=31))),
                    ('tools/call',dict(name='analyze_reference',arguments=dict(path='https://example.invalid/file.wav'))),
                    ('tools/call',dict(name='monitor_status')),('ping',{})]
        commands = []
        for i,(method,params) in enumerate(messages):
            req=dict(jsonrpc='2.0',method=method,params=params)
            if i!=1:
                req['id']=i
            commands.append(json.dumps(req))
        raw = subprocess.check_output([sys.executable,'-B','server.py'],input=('\n'.join(commands)+'\n').encode(),timeout=10)
        out={msg['id']:msg['result'] for msg in map(json.loads,raw.splitlines())}
        self.assertNotIn(1,out)
        self.assertEqual(out[0]['protocolVersion'],'2025-06-18')
        self.assertEqual(len(out[2]['tools']),5)
        self.assertTrue(out[3]['isError'] and out[4]['isError'])
        self.assertIn('taps',out[5]['structuredContent'])
        self.assertEqual(out[6],{})


if __name__ == '__main__':
    unittest.main()
