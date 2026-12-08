# Sound Skill

Codex 技能，用于根据视频、分镜或动作描述，搜索并下载 Freesound 的 CC0 音效。每个 MP3 会附带来源、作者和许可记录。

## 安装

1. 在 [Releases](https://github.com/abyssalsh/sound-skill/releases/latest) 下载并解压 `sound-skill.zip`。
2. 将里面的 `sound` 文件夹放到 `~/.codex/skills/`。
3. 在 Codex 中输入下面这句。

> 用 `$sound` 根据我提供的视频或分镜，为需要配声的动作查找并下载合适的 CC0 音效，把 MP3 和来源记录保存到项目的 `assets/sfx/`，并列出每个动作对应的音效文件。

需要 Python 3.9 或更高版本和网络连接。无需 API 密钥。下载的文件为 Freesound MP3 预览。手动调用方法见 [SKILL.md](sound/SKILL.md)。
