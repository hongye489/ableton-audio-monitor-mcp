"""Read-only snapshots from the Max audio tap, in the current Windows login session."""
import ctypes as ct
from ctypes import wintypes as wt
from contextlib import contextmanager
import struct
import time

import numpy as np

kernel = ct.WinDLL('kernel32', use_last_error=True)


def api(name, result, *args):
    fn = getattr(kernel, name)
    fn.argtypes, fn.restype = args, result
    return fn


open_mapping = api('OpenFileMappingW', wt.HANDLE, wt.DWORD, wt.BOOL, wt.LPCWSTR)
view = api('MapViewOfFile', ct.c_void_p, wt.HANDLE, wt.DWORD, wt.DWORD, wt.DWORD, ct.c_size_t)
unmap = api('UnmapViewOfFile', wt.BOOL, ct.c_void_p)
close = api('CloseHandle', wt.BOOL, wt.HANDLE)
ticks = api('GetTickCount64', ct.c_uint64)
HEADER = struct.Struct('<8sIIIIQQQ16x')
READ = 4
MAPPING_PREFIX = 'Local\\LY_AbletonAudioMonitor_v1_'


@contextmanager
def mapping(slot):
    handle = open_mapping(READ, False, f'{MAPPING_PREFIX}{slot}')
    if not handle:
        if ct.get_last_error() == 2:
            raise FileNotFoundError(f'Tap {slot} is not connected. Load Ableton Audio Monitor on Main and turn on Live audio.')
        raise ct.WinError(ct.get_last_error())
    addr = None
    try:
        addr = view(handle, READ, 0, 0, HEADER.size)
        if not addr:
            raise ct.WinError(ct.get_last_error())
        _, capacity, _, _, _, _ = header(addr)
        unmap(addr)
        addr = view(handle, READ, 0, 0, HEADER.size + 8 * capacity)
        if not addr:
            raise ct.WinError(ct.get_last_error())
        yield addr
    finally:
        if addr:
            unmap(addr)
        close(handle)


def header(addr):
    magic, rate, capacity, pid, _, generation, frames, tick = HEADER.unpack(ct.string_at(addr, HEADER.size))
    if magic != b'LYTAP01\0' or not 8000 <= rate <= 384000 or capacity != rate * 31:
        raise ValueError('Incompatible or initializing tap. Check the installed lyaudiotap~ version.')
    return rate, capacity, pid, generation, frames, tick


def status():
    taps = []
    for slot in range(1, 9):
        try:
            with mapping(slot) as addr:
                sr, _, pid, gen, count, tick = header(addr)
                age = max(0, ticks() - tick) if tick else None
                active = age is not None and age <= 500 and gen % 2 == 0
                taps.append(dict(tap=slot, host_pid=pid, sample_rate=sr, streaming=active,
                                 buffered_s=round(min(30, count/sr), 3) if active else 0,
                                 last_block_age_ms=age))
        except FileNotFoundError:
            continue
        except (ValueError, OSError) as exc:
            taps.append(dict(tap=slot, error=str(exc)))
    return taps


def snapshot(tap, seconds, fresh=False):
    if tap is None:
        ids = [t['tap'] for t in status() if t.get('streaming')]
        if len(ids) > 1:
            raise ValueError(f'Multiple active taps {ids}. Specify the number shown on the device.')
        if not ids:
            raise ValueError('No active tap. Load Ableton Audio Monitor.amxd on Main, enable DSP and check monitor_status.')
        tap = ids[0]
    with mapping(tap) as addr:
        rate, capacity, pid, generation, first, _ = header(addr)
        length = round(seconds * rate)
        if not 0 < length <= 30 * rate:
            raise ValueError('Window must fit in the 30 s audio buffer.')
        target = length + (first if fresh else 0)
        deadline = time.monotonic() + seconds + 2
        while True:
            _, _, _, gen, end, tick = header(addr)
            if gen != generation or gen % 2 or not tick or ticks()-tick > 500:
                raise ValueError('Audio stopped or restarted. Check the device and retry once DSP is running.')
            if end >= target:
                break
            if not fresh or time.monotonic() > deadline:
                raise ValueError(f'Only {max(0, end-(first if fresh else 0))/rate:.2f} s available. Use a shorter window or fresh=true.')
            time.sleep(.02)

        data = addr + HEADER.size
        start = (end-length) % capacity
        head = min(length, capacity-start)
        audio = np.empty((length,2),dtype='<f4')
        ct.memmove(audio.ctypes.data, data+8*start, head*8)
        if head < length:
            ct.memmove(audio.ctypes.data+head*8, data, (length-head)*8)
        _, _, _, after, new_end, new_tick = header(addr)
        # Even an in-flight vector must fit in the spare space. Max vectors are
        # much smaller than the half second we reserve at the end of the ring.
        if (after != generation or new_end < end or new_end-end > capacity-length-rate//2
                or not new_tick or ticks()-new_tick > 500):
            raise ValueError('Audio changed during the snapshot. Retry with a shorter window.')
        return audio, rate, dict(
            tap=tap, host_pid=pid, window='fresh' if fresh else 'recent',
            end_frame=end, last_block_age_ms=max(0, ticks()-tick))
