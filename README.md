# Sound Skill

Codex 视频音效技能。可离线搜索本机 Apple 系统音效，或从 Freesound 下载 CC0 音效及来源记录。

## 安装

1. 从 [Releases](https://github.com/abyssalsh/sound-skill/releases/latest) 下载并解压 `sound-skill.zip`。
2. 把里面的 `sound` 文件夹放到 `~/.codex/skills/`。
3. 在 Codex 中输入下面这句。

> 用 `$sound` 根据我提供的视频或分镜，为需要配声的动作查找音效，把音频和来源记录保存到项目的 `assets/sfx/`，并列出每个动作对应的文件。

需要 Python 3.9 或更高版本。Freesound 下载需要网络，无需 API 密钥。Apple 音效从本机 macOS 或自有的本地音效目录读取，公开安装包包含 83 条中英文索引、41 个别名和 19 套预设。离线检索和导出无需 NumPy，渲染混音需要 NumPy 和 FFmpeg。

具体命令见 [SKILL.md](sound/SKILL.md)。
