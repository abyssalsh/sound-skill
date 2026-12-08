---
name: sound
description: 为视频自动挑选和下载音效。离线搜索本机 Apple 系统音效，或通过 Freesound 获取 CC0 拟音。适用于软件教程、录屏、动画、短片、界面提示和视频混音。
---

# Sound

从视频、分镜或描述中找出真实发生的状态变化，例如点击、截图、删除、唤醒和任务完成。用动作、音色和时长缩小候选范围。相近动作可以复用同一素材。纯口播时优先留白，避免在普通切镜连续叠加气流转场声。

脚本位于本技能的 `scripts/`。解析为绝对路径后，从项目目录运行以下命令。

## Apple 系统音效

软件界面提示、AI 唤醒、截图和其他短反馈可先查离线中英文索引。只选 `available: true` 的结果。公开安装包含 83 条索引，音频取自本机 macOS 或已提供的本地音效库。`APPLE_SFX_ASSETS` 可指向已有的 `assets/apple/` 音频根目录。不同设备上可用的条数用 `inspect` 核对。

```text
python3 <脚本目录>/apple_sfx_kit.py inspect
python3 <脚本目录>/apple_sfx_kit.py search "ai唤醒" --limit 5
python3 <脚本目录>/apple_sfx_kit.py search "截图 快门" --max-seconds 1
python3 <脚本目录>/apple_sfx_kit.py get assets/sfx ai_wake shutter trash
```

`get` 接受搜索结果的 ID 或别名，返回项目内的音频文件和来源记录路径。需要时在 Mac 上用 `afconvert` 将指定的系统 CAF 解码为 PCM WAV。

## Freesound CC0

找不到匹配的本机音效，或需要物理点击、翻页、脚步和环境音等真实拟音时，用 Freesound。把动作写成具体的英文搜索词，按描述、时长和音色筛选。`get` 把 MP3 预览和包含作者、许可及来源链接的 JSON 写入同一目录。

```text
python3 <脚本目录>/sfx.py search "single mouse click" --max-seconds 1 --limit 5
python3 <脚本目录>/sfx.py get assets/sfx <搜索返回的ID> [更多ID]
```

用户只需试听时提供 `preview_url`。搜索缓存目录可通过 `XDG_CACHE_HOME` 指定，例如项目盘或外接盘上的缓存目录。网络超时可使用项目所在环境的代理重试。

## 混音与交付

仅请求素材时，直接交付文件及动作对应表。用户要求配到视频里时，见 [预设和混音](references/mixing.md)。把瞬态对准动作落点，成组反馈保持较低增益，抽查旁白前后和切点。遇到缺失的声音，列出对应动作并尝试另一来源。
