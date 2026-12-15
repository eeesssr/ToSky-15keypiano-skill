# ToSky-15keypiano-skill

把一首歌改编成光遇 15 键能弹的**单轨钢琴 MIDI**。戴上耳机，左耳听原曲，右耳听钢琴，确认满意后再交给 [muscriptor2sky](https://github.com/eeesssr/muscriptor2sky) 转成 SkyStudio 琴谱。

> [!IMPORTANT]
> **作者推荐搭配 GPT6.3Astra 使用，效果最佳。其他模型不建议使用。**
>
> 这套 Skill 需要模型逐句校音、判断同音连击、补写前奏和间奏，并在 15 个键里安排旋律与伴奏。脚本生成的音高草稿还需要经过这些编配步骤。

[下载 ZIP](https://github.com/eeesssr/ToSky-15keypiano-skill/archive/refs/heads/main.zip) · [编配指南](references/arrange.md) · [运行与排错](references/run.md) · [在线转光遇琴谱](https://eeesssr.github.io/muscriptor2sky/)

## 效果展示

[![点击前往哔哩哔哩观看《东京不太热》光遇 15 键演奏](demo/cover.jpg)](https://www.bilibili.com/video/BV1JSUAzjEgT/)

**[▶ 【光遇弹琴】东京不太热-6.3Astra编曲](https://www.bilibili.com/video/BV1JSUAzjEgT/)** · 07:35 · [打开 B 站播放器](https://player.bilibili.com/player.html?isOutside=true&aid=117787666159052&bvid=BV1JSUAzjEgT&cid=44460345936&p=1&autoplay=0)

点击封面在 B 站观看。下载仓库后，也可以用浏览器打开 `demo/index.html` 在线观看。

## 它在转谱流程中的位置

本项目和 [muscriptor2sky-skill](https://github.com/eeesssr/muscriptor2sky-skill) 都是 **muscriptor2sky 的上游**。根据手里的素材和想要的成品选一条路线即可。

| 手里的素材和目标 | 从哪里开始 |
| --- | --- |
| 有 MP3 / WAV，想调整伴奏、逐段对比还原度，或保留可编辑的 MIDI | **本项目**。先按光遇键位编配，再把 MIDI 交给下游 |
| 有视频链接，想从下载、自动转录一路得到琴谱 | [muscriptor2sky-skill](https://github.com/eeesssr/muscriptor2sky-skill) |
| 已有 MIDI，想直接生成 SkyStudio `.txt` 或键位谱图片 | [muscriptor2sky](https://github.com/eeesssr/muscriptor2sky) |

```text
本地歌曲 → 分析节拍和音高 → 逐句编配 → 15 键单轨 MIDI ──→ muscriptor2sky → .txt / PNG
                                        └──→ 纯钢琴试听 + 左右耳对比
```

## 快速开始

### 1. 安装 Skill

两种安装方式任选一种。使用 Git 时，下面的命令会直接创建安装目录。

**Git 安装**（Windows PowerShell、macOS 或 Linux）

```bash
git clone https://github.com/eeesssr/ToSky-15keypiano-skill.git "$HOME/.agents/skills/tosky-15keypiano-skill"
```

**ZIP 安装**　[下载源码 ZIP](https://github.com/eeesssr/ToSky-15keypiano-skill/archive/refs/heads/main.zip)，把压缩包内 `ToSky-15keypiano-skill-main/` 里面的全部内容解压到用户目录下的 `.agents/skills/tosky-15keypiano-skill/`。确认 `SKILL.md` 直接位于该目录下。

### 2. 准备运行环境

建议使用 Python 3.11 或 3.12。先安装带 `libmp3lame` 和 `ebur128` 的 FFmpeg，确保终端能找到 `ffmpeg`。在运行 Skill 的 Python 环境中执行以下命令。

```sh
cd "$HOME/.agents/skills/tosky-15keypiano-skill"
python -m pip install -r scripts/requirements.txt
ffmpeg -version
python scripts/smoke.py
```

自测会临时生成一段音乐，检查转录、复音、白键限制、MIDI 回读和试听声道。最后显示 `PASS` 即通过。钢琴采样已随仓库提供。

人声被伴奏盖住时，可以提供与原曲对齐的干声，或按[运行指南](references/run.md)另装 `onnxruntime` 和人声分离模型。录音分析和渲染脚本均在本地运行。

### 3. 附上歌曲，发出请求

在 Codex 中新开会话，选择 **GPT6.3Astra**，附上音频或给出本地路径。在技能列表里选择 `ToSky-15keypiano-skill`，也可以直接输入下面的请求。

```text
请用 $tosky-15keypiano-skill 把这首歌完整改编成光遇 15 键单轨钢琴 MIDI。
保留前奏、间奏和尾奏里的标志性旋律，主歌伴奏轻一点，副歌允许复音。
请给我 MIDI、纯钢琴试听和左耳原曲右耳钢琴的对比试听。
```

| 文件 | 用途 |
| --- | --- |
| `曲名_15键单轨钢琴.mid` | 用于后续转谱或继续编辑。Type 0，单轨，通道 0，钢琴音色 0 |
| `曲名_纯钢琴试听.mp3` | 从导出的 MIDI 读回音符，用真实钢琴采样渲染 |
| `曲名_左原曲_右钢琴.mp3` | 左侧为原调原速的原曲，右侧为同一份钢琴渲染，两侧时间对齐 |

建议戴耳机并关闭系统的单声道混音。若原曲需要移调，两耳的调性会不同。先听节奏、旋律走向和进入时机，再单独听右侧，判断伴奏有没有盖过主线。想返修时可以直接指定时间段，例如“把 0:42～0:48 的同音连击拆开，保留前一版的伴奏”。

## 转成光遇琴谱

**网页转换**　打开 [muscriptor2sky 网页版](https://eeesssr.github.io/muscriptor2sky/)，选择生成的 `.mid`，保持 C 调，转换后下载 `.txt` 或生成图片。

**命令行转换**　在成品 MIDI 所在目录执行以下命令。只需要 MIDI 和试听时可以跳过这一步。

```sh
python -m pip install muscriptor2sky
python -m muscriptor2sky "曲名_15键单轨钢琴.mid" --transpose none --root 60 --pitch-level 0 --grid 0 --max-poly 0 --verify
```

MIDI 已经按 C4～C6 白键编配好。上面的参数关闭二次移调和额外的输入节拍量化，保留全部复音，并回读检查 SkyStudio 格式。下游写入琴谱时仍会适配 SkyStudio 的时间网格。若想降低手弹难度，可以试试 `--max-poly 3`，或让模型重写一版更疏的伴奏。

## 15 个键，怎样保留一首歌的特点？

| 键位 | 音名 | MIDI 音号 |
| --- | --- | --- |
| 1～5 | C4 D4 E4 F4 G4 | 60 62 64 65 67 |
| 6～10 | A4 B4 C5 D5 E5 | 69 71 72 74 76 |
| 11～15 | F5 G5 A5 B5 C6 | 77 79 81 83 84 |

- **先抓最容易认出来的部分。** 人声段跟住咬字和停顿，器乐段找出听众会跟着哼的那条旋律。以任取三秒仍能认出歌曲为编配目标，实际辨识度取决于曲目和听众。
- **整句决定音区。** 先移调，再尽量以乐句为单位换八度。遇到临时升降音，根据旋律方向和和弦选择邻近白键。只用上表中的音，不用弯音。
- **给主旋律留位置。** 不同键可以同时按，同一个键再次起奏前必须先松开。旋律与伴奏撞键时，优先保留主旋律的触键。复音较密的版本可能需要简化后才适合手弹。

## 采样与作品

钢琴音色使用 Alexander Holm 的 Salamander Grand Piano 采样，采用 [CC BY 3.0](https://creativecommons.org/licenses/by/3.0/) 许可。文件来源、处理方式和署名见[采样说明](assets/CREDITS.md)。仓库不含用户歌曲、成品乐谱或人声分离模型。分享含原曲的左右耳对比文件前，请确认相应授权。
