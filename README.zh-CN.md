# Ableton Audio Monitor MCP

[English](README.md) · [下载 Windows x64 完整包](https://github.com/hongye489/ableton-audio-monitor-mcp/archive/refs/heads/main.zip) · [MIT 许可](LICENSE)

让支持 MCP 的 AI 客户端试听 Ableton Live 中的片段、分析混音，或与本地参考曲比较。Max for Live 设备从插入点读取立体声，Python 服务通过标准输入输出响应请求。无需导出音频或安装虚拟声卡。

> 播放副歌时可以说「分析 TAP 01 最近 12 秒，和 C:\Music\reference.flac 从第 48 秒开始的 12 秒比较。告诉我响度、低频和声场宽度的差异，只返回数值。」

## 安装

适用环境为 Windows x64、支持 Max for Live 的 Live 12、Max 9、Python 3.12 x64 和带有 `ebur128` 滤镜的 [FFmpeg](https://ffmpeg.org/download.html)。请单独安装 FFmpeg，将其 bin 目录加入 PATH。Producer Pal 可选。本服务只负责监听和分析，不能启动播放、编辑工程或控制插件。

1. 下载完整包，解压到长期保留的目录。[dist](dist/) 中已有两个成品，无需编译。
2. 关闭 Live 和 Max，将 `dist/lyaudiotap~.mxe64` 复制到 Windows 的 **文档 → Max 9 → Library**。没有目录时可新建。若文档目录已重定向，请使用实际位置。Max 搜索路径中只保留一个版本。
3. 打开 Live，把 `dist/Ableton Audio Monitor.amxd` 拖到 Main 轨效果链末尾。监听单轨时放在对应轨道。也可把设备放进 User Library。启用音频并播放，确认面板显示 TAP 编号、采样率和跳动的左右声道电平。
4. 在解压后的项目根目录打开 PowerShell，安装 NumPy 并确认 FFmpeg 能找到 `ebur128`。

~~~powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
ffmpeg -hide_banner -filters | Select-String ebur128
~~~

### 连接 AI 客户端

使用 Codex CLI 且 FFmpeg 已加入 PATH 时，在同一目录运行以下命令，再重启客户端。

~~~powershell
codex mcp add ableton-audio-monitor -- "$PWD\.venv\Scripts\python.exe" -B -X utf8 "$PWD\server.py"
~~~

其他支持 `mcpServers` 的客户端可以把下面的配置合并到现有文件。将示例目录改成实际绝对路径。客户端能从 PATH 找到 FFmpeg 时可以省略 `env`。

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

先调用 `monitor_status` 查看监听点。显示 `streaming` 代表设备正在接收音频块，其中可能是静音。支持音频的客户端可以尝试「从现在开始试听 TAP 01 三秒」。采集较长片段时，客户端超时需留出采集和处理时间。

## 五个工具

| 工具 | 参数 | 返回内容 |
| --- | --- | --- |
| `monitor_status` | 无 | TAP 编号、宿主进程、采样率、最后一块音频的时间间隔和缓存时长 |
| `analyze_live` | `tap`、`seconds`、`fresh` | 插入点的测量结果 |
| `listen` | 同上，1–6 秒，默认 3 秒 | 测量结果及 24 kHz、16 位立体声 WAV。预览可能降低增益以防过载 |
| `analyze_reference` | `path`、`start_s`、`seconds` | 以 48 kHz 分析文件，独立于 Live |
| `compare_reference` | 合并现场和文件参数 | 用现场采样率测量等长片段，差值为**现场减参考**。需要手动选择对应段落 |

- 常规测量范围 1–30 秒，默认读取最近 10 秒。设置 `fresh: true` 会等待新音频。多路同时工作时需指定 `tap`，范围 1–8。重开工程后编号可能改变。
- 文件分析需要带盘符的绝对路径，支持 WAV、FLAC、AIFF 和 MP3。`start_s` 默认为 0，不接受网络链接。
- 指标包括片段响度 LUFS、真峰值、采样峰值、RMS、峰均比、左右相关度、侧声道能量占比、频段能量分布和频谱峰值。静音时部分指标会省略。脉冲估算需要约 8 秒以上有节奏的素材，可能出现半速或倍速。片段响度只代表所选时间段。

## 信号路径和隐私

左右声道从 `plugin~` 直连 `plugout~`。并联的 `lyaudiotap~` 读取轨道推子前的信号。设备之后的处理、声卡直通监听和其他程序的声音不会进入这个监听点。

每个实例在当前 Windows 会话的共享内存中保留 30 秒立体声浮点音频，另有 1 秒读写保护。有相应权限的本机进程也能读取这块内存。停止播放后 DSP 可能继续用静音覆盖缓存。移除设备可停止采集，最后一个句柄关闭时释放内存。

服务不开放网络监听端口，不把音频写入文件。**只有 `listen` 会把试听音频交给 MCP 客户端。** 客户端可能保存工具结果或发给模型服务商。请使用可信客户端，并检查试听和本地文件分析权限。开发测试会临时写入合成音频。

## 常见问题

| 现象 | 处理 |
| --- | --- |
| NO TAP 或找不到设备 | 检查 Max 9 能否找到 x64 外部组件，重启 Live 后重新加载，确认未超过 8 路 |
| DSP IDLE 或数据过期 | 启用 Live 音频并检查路由，播放时试用 `fresh: true` |
| 缓存不足 | 等缓存增长，或缩短时长 |
| 找不到 FFmpeg | 在客户端环境中把 `AUDIO_MONITOR_FFMPEG` 指向 ffmpeg.exe 的完整路径 |
| 客户端无法播放预览 | 确认客户端支持 MCP 音频。仅支持文本时仍能查看测量结果 |

## 从源码构建和测试

安装 Visual Studio 2022 Build Tools 的「使用 C++ 的桌面开发」、Windows SDK 和 Node.js 20 或更新版本。按前面的步骤配置 Python 后，在项目根目录运行以下命令。也可以用环境变量 `MAX_SDK_BASE` 指向包含 `c74support` 的目录。

~~~powershell
git clone https://github.com/Cycling74/max-sdk-base.git
.\build.ps1 -MaxSdk .\max-sdk-base
.\.venv\Scripts\python.exe -B -X utf8 -m unittest -v test_monitor
~~~

`tap.cpp` 编译为 Max 外部组件。`device.cjs` 生成设备并嵌入 `display.js`。`capture.py` 读取环形缓存，`analysis_audio.py` 分析音频，`server.py` 提供 MCP 工具。已下载成品时可直接运行最后一条测试命令。测试使用隔离的共享内存和合成音频，无需 Live。

**可选的独立 Max 测试**　先安装编译好的外部组件。在空闲的独立 Max 中关闭其他补丁和 DSP。在 PowerShell 执行 `node native-qa.cjs`，再把 `.\.venv\Scripts\python.exe native-test.py <Max-PID>` 中的占位符替换为 Max 进程号并运行，随即在该 Max 实例打开 `build/Audio Monitor QA.maxpat`。补丁会自动切换到可用的 NonRealTime 驱动、启停 DSP，使用 997 Hz 和 1723 Hz 检查双声道直通，送到 DAC 的信号为零。等待至少 20 秒再关闭，确认驱动恢复，尤其注意中途被打断的情况。

## 许可

本项目使用 [MIT 许可](LICENSE)。另见 [Max SDK 声明](MAX-SDK-LICENSE.md)。Live、Max、SDK、NumPy 和 FFmpeg 需单独获取。本项目由社区独立开发。
