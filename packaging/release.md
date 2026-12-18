## Mac 安装

下载 **LocalDictate-1.0.0-arm64.dmg**，打开后把 LocalDictate 拖到「应用程序」，再从那里双击启动。无需终端、Homebrew 或另外安装 Python。适用于 **Apple 芯片、macOS 15 及以上**。已在 M2 Pro 上做独立应用转写测试，未逐一验证各个 macOS 版本。

应用使用临时签名，未经 Apple Developer ID 签名和公证。macOS 可能阻止启动。请核对来源和下方 SHA-256，仅在确认可信时按 [Apple 安全打开 Mac App 的说明](https://support.apple.com/zh-cn/102445) 操作。受管理的 Mac 可能禁止运行。

1. 选择已有 Qwen3-ASR 模型文件夹，或下载 [Maxkuo 中英混说版](https://huggingface.co/Maxkuo/Qwen3-ASR-1.7B-zh-TW-mlx-q8)（约 2.17 GB，CC BY-SA 4.0，简体输出）。联网下载需要能访问 Hugging Face，下载后可离线听写。
2. 按提示为 LocalDictate 开启麦克风、输入监控、辅助功能。必要时退出并重新启动。若以前用过脚本版，请先退出旧进程。
3. 点进输入框，按住右 Option 说话，松开自动粘贴。菜单栏「听写」可配置快捷键、调整 UU 粘贴方式、编辑词表、复制上次听写和退出。

灰色波形显示输入，绿色表示检测到人声。UU 远程依赖剪贴板同步，应用无法确认远端是否收到。漏贴时点击「重新发送」刷新剪贴板并再次粘贴。听写会覆盖系统剪贴板，请留意远程软件和剪贴板管理器的同步设置。
