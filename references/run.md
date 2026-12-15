# 运行与谱面格式

脚本路径相对于本 Skill 目录。实际运行时用脚本绝对路径，在用户项目内存放 `work` 和 `out`。命令里的 `song.mp3`、曲名、速度、移调和起拍是示例，按新录音替换。中文或空格路径用引号括起。

## 环境

使用 Python 3.11 或 3.12 和 PATH 中的 FFmpeg（需要 libmp3lame 和 ebur128）。优先复用可用环境，缺包时在项目虚拟环境安装。可用 `python scripts/smoke.py` 生成一段临时测试曲，验证分析、导出、渲染和左右声道。无须外部录音。

```sh
python -m pip install -r scripts/requirements.txt
ffmpeg -version
python scripts/smoke.py
```

九个钢琴采样随包附带，来源和许可见 [采样署名](../assets/CREDITS.md)。已具备依赖时，基本流程可以离线运行。

## 1. 分析

```sh
python scripts/analyze.py analyze "song.mp3" work
```

- 可在命令末尾加 `--stem "vocal.wav"`，其长度和起点须与原曲对齐。也可加 `--model "models/UVR-MDX-NET-Voc_FT.onnx"` 在本地分离。二选一。分离后可用工作区的 `vocals.wav` 重跑音高分析。若干声过弱或伴奏泄漏，检查原混音证据。
- 可选模型需 `python -m pip install onnxruntime`。如需下载，按所在环境的网络权限操作，只下载模型文件，不上传录音。在工作区缓存并核对下列 SHA-256。脚本加载前也会核对。可用 `python scripts/smoke.py "models/UVR-MDX-NET-Voc_FT.onnx"` 验证本地推理。

```text
https://github.com/TRvlvr/model_repo/releases/download/all_public_uvr_models/UVR-MDX-NET-Voc_FT.onnx
534b2070fcc7df514b13ef660dc8cbb328679c2374d04354a5c42bb14ecce111
```

- `--low 48 --high 81` 可限制原声搜索范围（MIDI 音号，允许 28 到 101）。默认 42～87。只限制检测，不影响输出键位。切换信号源或音区时为各次分析取不同目录名。
- `info.json` 的速度行依次为 BPM、拍内相位秒数、周期强度。相位只表明一拍内的落点，首个完整小节常在数拍后。调性行依次为白键能量覆盖率、候选大调、关系小调、移到 C 大调或 A 小调的半音数。
- `trace.csv` 每 20 ms 记录原声 MIDI 浮点音高、能量、谐波评分和混音起音强度。低能量帧的音高忽略。`peaks.csv` 每 100 ms 列出混音与伴奏的强峰，格式为 `原始音号:幅度`。无干声时第三列为左右差分，单声道输入只用混音列。

## 2. 确认网格，再编曲

```sh
python scripts/analyze.py draft work --bpm 96 --offset 0.375 --shift -5
```

`--offset` 为核实的强拍时间（秒），`--shift` 为有符号半音数。`--gate` 默认 0.12，以第 95 百分位能量为基准。漏掉弱唱可下调，杂音多可上调。每次会更新 `draft.csv` 和 `beats.csv`，不会改动 `score.csv`。`beats.csv` 记录预期位置和附近最强攻击点，弱拍误差不能直接当作节拍漂移。

用单独的 `work/score.csv` 保存校订后的完整编配。UTF-8 逗号分隔，每个音一行。前两列是原曲绝对起止秒数。音高为移调后的白键 MIDI 整数。力度 1～127，角色为 `lead`（主唱）、`hook`（主奏动机）、`fill`（回应）、`back`（伴奏）。角色只参与校验和冲突处理。以下两次同音起奏与一个较轻的低音同时出现在一条轨里。

```csv
start_s,end_s,pitch,velocity,role
0.375,0.940,72,96,hook
0.375,1.475,60,58,back
1.000,1.535,72,88,hook
```

长曲可在项目中写生成谱面的临时脚本，将本包 `scripts` 加入导入路径后调用 `from score import save_score`。`save_score(path, rows)` 接受上述顺序的五元组列表。按段定义乐句和伴奏，保留可单独调整的偏移。每拍秒数 `60 / bpm`，起音 `offset + beat_index * 60 / bpm + correction_ms / 1000`，弱起可用负拍号索引，最终秒数须非负。自由速度使用实测秒数，导出速度只作为 MIDI 时间换算基准。

## 3. 复核与交付

```sh
python scripts/review.py work work/score.csv --shift -5
python scripts/render.py "song.mp3" out --name "曲名" --score work/score.csv --bpm 96 --meter 4/4
```

`review.csv` 和 `charts/` 留在分析目录。查看 `work/score.collisions.json` 及 `work/score.played.csv`，确认实际保留的音符。冲突解决顺序为主唱与主奏优先，其次回应，最后伴奏。同键相邻音会缩短前一个音，主旋律近乎重合会报错，需人工分开或重配。若原曲分段变调，按各段的实际移调解释复核结果。

渲染自动读回 MIDI，按采样音高重采样、分层滤波、加入释放尾音和轻微房间混响。以两侧共同峰值余量为限匹配响度，目标约 -17 LUFS。检查打印报告中左右声道相关性、实际采样数与峰值。若失败，先排查静音、极短文件、错用录音版本、编码器延迟或削波。不要跳过校验。

只重新渲染合规的已有 MIDI 时使用下列命令。需保留原曲前后空白和结束时间。此模式不生成第二份 MIDI。

```sh
python scripts/render.py "song.mp3" out --name "曲名" --midi "finished.mid"
```
