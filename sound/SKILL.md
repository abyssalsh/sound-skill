---
name: sound
description: 为视频自动搜索、筛选和下载 Freesound 音效。适用于剪辑、动画、录屏及其他视频里的点击声、提示音、转场声、拟音和环境声。
---

# Sound

从视频、分镜或用户描述中找出需要音效的动作。把每个动作转成具体的简短英文搜索词，例如 `single mouse click`、`short soft whoosh`、`paper page turn`。优先复用项目中匹配的音效，同类动作可以共用一个文件。

通过 Python 3.9+ 运行相对于本 `SKILL.md` 的 `scripts/sfx.py`。先将脚本定位为绝对路径，命令可在任意项目目录运行。脚本使用 Python 标准库及 Freesound 的公开搜索和 MP3 试听源。

```text
python3 <脚本绝对路径> search "single mouse click" --max-seconds 1 --limit 5
python3 <脚本绝对路径> get <项目音效目录> <搜索返回的ID> [更多ID]
```

1. 按搜索结果的音源描述、时长和动作匹配度选择素材。短点击和快速转场可用 `--max-seconds`；候选不足时换成更具体的词，或用 `--pages 2` 扩大范围。避免下载与实际声音无关的热门结果。
2. 需要音效文件时，选好就下载到项目的音效目录，例如 `assets/sfx/`。默认只取 CC0。`get` 输出实际文件路径，并为每个 MP3 保留来源、作者、许可和校验值 JSON。用户只要求试听或比较时，给出候选的 `preview_url`。
3. 用实际文件确认素材可用。有 FFmpeg 工具时用 `ffprobe` 核对音频流和时长。用户要求放进视频时，将声音对准点击、落点或画面切换，按旁白响度调节混音。交付时列出对应动作和音效文件。无匹配或下载失败时，明确指出缺少哪个声音。

网络超时可按当前环境的代理设置重试。
