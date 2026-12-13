"""Local stdio MCP for Ableton Audio Monitor. Only emits audio on listen."""
import base64
import json
import math
import sys

import analysis_audio as audio
import capture

WINDOW = dict(type='number', minimum=1, maximum=30, default=10, description='Seconds of stereo audio.')
TAP = dict(type='integer', minimum=1, maximum=8, description='TAP number on the Max device. Omit for a single active device.')
FRESH = dict(type='boolean', default=False, description='Wait for the next window instead of reading the most recent audio.')
FILE = dict(type='string', minLength=1, description='Absolute local Windows path to the selected WAV, FLAC, AIFF or MP3.')
START = dict(type='number', minimum=0, default=0, description='Reference start time in seconds.')
LIVE = dict(tap=TAP, seconds=WINDOW, fresh=FRESH)


def tool(name, description, fields, required=()):
    return dict(name=name, description=description,
                inputSchema=dict(type='object', properties=fields, required=list(required), additionalProperties=False),
                annotations=dict(readOnlyHint=True, destructiveHint=False, openWorldHint=False))


TOOLS = {t['name']:t for t in [
    tool('monitor_status', 'List stereo memory taps, host PIDs, sample rates, freshness and available history. '
         'Streaming means DSP callbacks, not necessarily music. No playback or transport changes.', {}),
    tool('analyze_live', 'Measure the Ableton tap. Returns window LUFS, true/sample peaks, dynamics, stereo, '
         'relative band energy, spectral peaks and an approximate pulse for rhythmic windows of at least 8 s. '
         'No audio is returned. Play the desired material before measuring.', LIVE),
    tool('listen', 'Return a short stereo audio/wav excerpt from the Live tap as MCP audio plus measurements. '
         'Use when audio audition is requested. Does not save files or start playback.',
         dict(LIVE, seconds=dict(WINDOW, maximum=6, default=3))),
    tool('analyze_reference', 'Measure a section of a local reference file with the same analysis as analyze_live. '
         'Does not require Live. Returns measurements only.', dict(path=FILE,start_s=START,seconds=WINDOW), ['path']),
    tool('compare_reference', 'Compare a Live window with an equal-length section of a user-selected audio file. '
         'Select matching musical sections. Deltas are Live minus reference. No automatic alignment or playback.',
         dict(LIVE, path=FILE, start_s=START), ['path'])
]}


def arguments(name, supplied):
    schema = TOOLS[name]['inputSchema']
    fields = schema['properties']
    if not isinstance(supplied, dict) or set(supplied)-fields.keys() or set(schema['required'])-supplied.keys():
        raise ValueError('Invalid arguments. Check tools/list for allowed and required fields.')
    values = {k:s['default'] for k,s in fields.items() if 'default' in s}
    for k, v in supplied.items():
        spec = fields[k]
        kind = spec['type']
        if kind in ('number','integer'):
            if (type(v) not in (int,float) or (kind == 'integer' and type(v) is not int)
                    or not math.isfinite(v) or not spec['minimum'] <= v <= spec.get('maximum', math.inf)):
                raise ValueError('Invalid number or range for '+k)
        elif kind == 'boolean' and type(v) is not bool:
            raise ValueError(k+' must be a boolean')
        elif kind == 'string' and (not isinstance(v,str) or not v.strip()):
            raise ValueError(k+' must be a non-empty string')
        values[k] = v
    return values


def call(name, supplied):
    args = arguments(name, supplied)
    result, extra = {}, []
    rate = 48000
    if name == 'monitor_status':
        result = dict(taps=capture.status(), buffer_limit_s=30)
        if not result['taps']:
            result['hint'] = 'Load Ableton Audio Monitor.amxd at the end of Main, then check that Live audio is enabled.'
    if name in ('listen','analyze_live','compare_reference'):
        samples, rate, info = capture.snapshot(args.get('tap'),args['seconds'],args['fresh'])
        result.update(source=info,live=audio.measure(samples,rate))
        if name == 'listen':
            wav, gain = audio.preview(samples,rate)
            result['preview_gain_db'] = gain
            extra.append(dict(type='audio',mimeType='audio/wav',data=base64.b64encode(wav).decode('ascii')))
    if name in ('analyze_reference','compare_reference'):
        samples = audio.reference(args['path'],args['start_s'],args['seconds'],rate)
        result.update(reference_start_s=args['start_s'], reference=audio.measure(samples,rate))
        if name == 'compare_reference':
            result['live_minus_reference'] = audio.compare(result['live'],result['reference'])
    text = json.dumps(result, ensure_ascii=False, allow_nan=False, separators=(',',':'))
    return dict(content=[dict(type='text',text=text),*extra], structuredContent=result, isError=False)


def respond(req):
    out = dict(jsonrpc='2.0', id=req.get('id') if isinstance(req,dict) else None)
    if not isinstance(req,dict) or req.get('jsonrpc') != '2.0' or not isinstance(req.get('method'),str):
        return dict(out,error=dict(code=-32600,message='Invalid request'))
    if 'id' not in req:
        return None
    method = req['method']
    params = req.get('params',{})
    if not isinstance(params,dict):
        return dict(out,error=dict(code=-32602,message='Invalid parameters'))
    if method == 'initialize':
        versions = ('2025-11-25','2025-06-18','2025-03-26','2024-11-05')
        version = params.get('protocolVersion')
        result = dict(protocolVersion=version if version in versions else versions[0],
                      capabilities={'tools':{'listChanged':False}},
                      serverInfo=dict(name='ableton-audio-monitor',version='1.0.0'))
    elif method == 'ping':
        result = {}
    elif method == 'tools/list':
        result = dict(tools=list(TOOLS.values()))
    elif method == 'tools/call':
        name = params.get('name')
        if not isinstance(name,str) or name not in TOOLS:
            return dict(out,error=dict(code=-32602,message='Unknown tool'))
        try:
            result = call(name,params.get('arguments',{}))
        except Exception as exc:
            result = dict(isError=True,content=[dict(type='text', text=str(exc) or type(exc).__name__)])
    else:
        return dict(out,error=dict(code=-32601,message='Method not found'))
    return dict(out,result=result)


if __name__ == '__main__':
    for line in sys.stdin.buffer:
        try:
            response = respond(json.loads(line))
        except (ValueError,UnicodeError):
            response = dict(jsonrpc='2.0',id=None,error=dict(code=-32700,message='Parse error'))
        if response is not None:
            sys.stdout.buffer.write(json.dumps(response,ensure_ascii=False,allow_nan=False).encode('utf8')+b'\n')
            sys.stdout.buffer.flush()
