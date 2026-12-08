# 预设和混音

`apple_sfx_kit.py inspect` 列出当前可用音频、41 个别名及 19 套预设。预设选择示例：

| 画面动作 | 预设 |
| --- | --- |
| 报错、突然停住 | `error_thump`、`stop_sub_thud` |
| 发消息、回复 | `msg_send`、`msg_reply` |
| 唤醒与确认指令 | `ai_wake`、`ai_confirm` |
| 多步进度、九宫格扫过 | `pipeline_steps`、`crown_sweep` |
| 任务交付、解锁、开盒 | `stamp_deliver`、`celebrate_unlock`、`box_pop` |
| 截图、删除、消失、挂载 | `screenshot_shutter`、`trash_crumple`、`poof_vanish`、`plugin_mount` |
| 手写、按键、点击、三连 | `pen_stroke`、`key_tap`、`mouse_click_glow`、`triple_like` |

`render` 需要 FFmpeg 和当前 Python 环境中的 NumPy。下例是 6 秒、30 帧/秒的音效时间表。时间以秒为单位。`native` 可以用任何实际可用的索引 ID 或别名，`file` 用已有的项目音频。相对音频路径从运行命令的目录解析。

```json
{
  "total_dur": 6,
  "fps": 30,
  "cues": [
    {"preset": "ai_wake", "t_sec": 0.8},
    {"preset": "pipeline_steps", "times_sec": [1.4, 2.1, 2.8, 3.5]},
    {"preset": "native", "t_sec": 4.0, "sound_id": "shutter", "gain": 0.2},
    {"preset": "file", "t_sec": 5.3, "path": "assets/sfx/freesound-534103.mp3", "gain": 0.15}
  ]
}
```

```text
python3 <脚本目录>/apple_sfx_kit.py render cues.json audio/sfx.wav
python3 <脚本目录>/apple_sfx_kit.py mux video.mp4 audio/voiceover.wav audio/sfx.wav final.mp4
```

预设默认在视觉落点前约一帧起音。`native` 和 `file` 可设置 `anticipate_f: 0`，再通过短样试听决定对位。混音封装以旁白音轨时长为基准，保留原视频流，混合旁白和音效后编码 AAC。旁白应覆盖完整需要声音的视频时段。若原视频的 BGM 或其他音轨需要保留，请在项目的混音里明确纳入对应音轨。

Python 中可直接使用 `AppleSfxKit` 的 `add_native()`、`add_file()` 和 `save_wav()`。需要清理单独语音文件时可试用 `clean_voice_clip()`，先拿一小段试听，避免截掉轻声尾字。
