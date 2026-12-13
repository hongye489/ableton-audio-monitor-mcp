# Ableton Audio Monitor MCP

[中文说明](README.zh-CN.md) · [Download for Windows x64](https://github.com/hongye489/ableton-audio-monitor-mcp/archive/refs/heads/main.zip) · [MIT](LICENSE)

Let an MCP client hear a few seconds of an Ableton Live mix, measure a passage, or compare it with a local reference track. A Max for Live audio effect taps stereo audio in memory. A Python server answers requests over stdio. No audio export or virtual cable is needed.

> Try it while the chorus plays. “Measure the last 12 seconds on tap 1. Compare them with 12 seconds starting at 48 seconds in C:\Music\reference.flac. Report differences in loudness, low end and width. Don't return audio.”

## Quick start

Use Windows x64, Live 12 with Max for Live and Max 9, Python 3.12 x64, and [FFmpeg](https://ffmpeg.org/download.html) with the `ebur128` filter. Install FFmpeg separately and put its bin directory on PATH. Producer Pal is optional. This server cannot start playback, edit a set or control plugins.

1. Unzip the download into a permanent folder. The two built files are in [dist](dist/). You can skip compilation.
2. With Live and Max closed, copy `dist/lyaudiotap~.mxe64` into **Documents → Max 9 → Library** (create the folder if needed). Use your actual Windows Documents location. Keep only one version on Max's search path.
3. In Live, drag `dist/Ableton Audio Monitor.amxd` onto the end of Main, or onto an individual track. You can also keep the device in your User Library. Enable audio, play a track and look for the TAP number, sample rate and moving meters.
4. Open PowerShell in the unzipped folder. Install NumPy and check FFmpeg.

~~~powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
ffmpeg -hide_banner -filters | Select-String ebur128
~~~

### Connect your client

For Codex CLI with FFmpeg on PATH, run this in the same folder and restart the client.

~~~powershell
codex mcp add ableton-audio-monitor -- "$PWD\.venv\Scripts\python.exe" -B -X utf8 "$PWD\server.py"
~~~

For a client that accepts `mcpServers` JSON, merge the following entry into its config. Replace the two example folders with absolute paths. Omit `env` if the client can already find FFmpeg on PATH.

~~~json
{
  "mcpServers": {
    "ableton-audio-monitor": {
      "command": "C:/AudioMonitor/.venv/Scripts/python.exe",
      "args": ["-B", "-X", "utf8", "C:/AudioMonitor/server.py"],
      "env": { "AUDIO_MONITOR_FFMPEG": "C:/ffmpeg/bin/ffmpeg.exe" }
    }
  }
}
~~~

Ask for `monitor_status` first. A streaming tap means that Live is sending audio blocks, which may contain silence. Try “Listen to the next three seconds of tap 1” with an audio-capable client. For a long fresh capture, allow a client timeout longer than the requested window plus processing time.

## Tools

| Tool | Arguments | Result |
| --- | --- | --- |
| `monitor_status` | None | Tap IDs, host PIDs, sample rates, last block age and buffered time |
| `analyze_live` | `tap`, `seconds`, `fresh` | Measurements at the device input |
| `listen` | Same, 1–6 s, default 3 | Measurements plus a stereo 24 kHz, 16-bit WAV. Preview gain may be reduced to avoid overload |
| `analyze_reference` | `path`, `start_s`, `seconds` | File measurements at 48 kHz, even without Live |
| `compare_reference` | Live and file arguments | Equal durations at the live rate, with **live minus reference** differences. Choose matching sections manually |

- Measurement windows span 1–30 seconds (default 10). The default reads recent history. Set `fresh: true` to wait for new audio. Specify `tap` (1–8) if multiple devices are streaming. Numbers can change after reopening a set.
- File tools require an absolute drive-letter path to a readable WAV, FLAC, AIFF or MP3 file. `start_s` defaults to 0. URLs are rejected.
- Measurements include window LUFS, true and sample peaks, RMS, crest factor, stereo correlation, side energy, band shares and spectral peaks. Silence omits some fields. Pulse estimation needs about eight seconds of rhythmic content and can return half or double tempo. Short-window loudness describes only that passage.

## Signal path and privacy

The device connects each `plugin~` channel directly to `plugout~`. A parallel `lyaudiotap~` reads the signal at the insertion point, before the track fader. Audio downstream of the device, interface direct monitoring and other apps are outside the tap.

Each instance keeps 30 seconds of stereo float audio plus a one-second guard in Windows session-local shared memory. Other local processes with access to the mapping can read it. DSP can keep replacing history with silence after transport stops. Remove the device to stop capture. Memory is released when the last handle closes.

The server opens no network listener and writes no audio files. **Only `listen` returns audio to the MCP client.** Clients may store or forward tool results to a model provider. Use a trusted client and review tool permissions, including access to local reference files. The optional developer tests use temporary synthetic audio.

## Troubleshooting

| Symptom | Check |
| --- | --- |
| NO TAP or no devices | Confirm Max 9 can find the x64 external, restart Live and reload the device. Check the eight-instance limit |
| DSP IDLE or stale audio | Enable Live audio, check the signal path and use `fresh: true` during playback |
| Insufficient history | Wait for the meter to fill or request a shorter window |
| FFmpeg unavailable | Set `AUDIO_MONITOR_FFMPEG` in the **client** environment to the full executable path |
| No playable preview | Check the client's MCP audio support. The analysis tools work with text responses |

## Build and test

Install Visual Studio 2022 Build Tools with Desktop development with C++, the Windows SDK and Node.js 20 or later. Use PowerShell from the repository root after the Python setup above. The script also accepts `MAX_SDK_BASE` pointing to the folder containing `c74support`.

~~~powershell
git clone https://github.com/Cycling74/max-sdk-base.git
.\build.ps1 -MaxSdk .\max-sdk-base
.\.venv\Scripts\python.exe -B -X utf8 -m unittest -v test_monitor
~~~

`tap.cpp` builds the external. `device.cjs` generates the device and embeds `display.js`. `capture.py` reads the ring buffer, `analysis_audio.py` measures samples and `server.py` implements MCP. Tests use an isolated mapping and synthesized tones. You can run them against the distributed files without a compiler or Live.

**Optional standalone Max test** — Install the built external first. In a separate, idle Max session with DSP off, run `node native-qa.cjs` in PowerShell. Start `.\.venv\Scripts\python.exe native-test.py <Max-PID>` with the actual Max process ID, then promptly open `build/Audio Monitor QA.maxpat` in that session. The patch runs automatically, requests the NonRealTime driver if available, toggles DSP, checks 997/1723 Hz stereo pass-through and sends zeros to the DAC. Let it finish for at least 20 seconds before closing. Verify your original driver afterward, especially if interrupted. Keep other patches closed.

## License

[MIT](LICENSE). See the [Max SDK notice](MAX-SDK-LICENSE.md). Live, Max, the SDK, NumPy and FFmpeg are obtained separately. This is an independent project.
