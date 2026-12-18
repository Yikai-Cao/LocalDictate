# LocalDictate

在 Apple Silicon Mac 上按住右 Option 说话，松开后自动复制，在本机输入框中自动粘贴。UU 远程默认自动粘贴，漏贴时可一键重新发送。轻点一下进入免提模式，再点一下结束。使用本机 Qwen3-ASR，支持中文、英文和中英混说。

| 收到背景声 | 检测到人声 |
| --- | --- |
| ![低灰色波形](docs/noise.png) | ![绿色人声波形](docs/voice.png) |

录音浮窗出现在鼠标所在屏幕下方。灰色波形随麦克风输入变化，稳定的背景声保持低位。检测到人声时波形变绿。即使人声判断偶尔漏掉音节，灰色波形也会显示音量变化。持续约 1.2 秒没有信号时会显示提示。Silero VAD 只调节显示，不裁剪音频，也不能区分说话人。附近的谈话、视频中的人声也会触发绿色波形。

## Mac 安装包

[下载 GitHub Releases 中的 DMG](https://github.com/Yikai-Cao/LocalDictate/releases/latest) · Apple 芯片 · macOS 15 及以上

1. 双击打开 DMG，将 LocalDictate 拖入「应用程序」，从那里启动。已有脚本版请先退出，避免两个程序同时响应按键。
2. 下载约 2.17 GB 的中英混说版，或选择已有的 Qwen3-ASR 模型目录。下载需要访问 Hugging Face，支持续传和 SHA-256 校验。
3. 按提示为 **LocalDictate** 开启麦克风、输入监控和辅助功能。必要时退出后重新打开。按住右 Option 说话，松开自动粘贴。
4. 在菜单栏「听写」里设置快捷键和粘贴方式、编辑词表或切换模型。应用版的设置、词表和下载默认保存在 `~/Library/Application Support/LocalDictate/`，与脚本版相互独立。

当前发行包采用临时签名，未使用 Developer ID 签名，未经 Apple 公证。macOS 可能阻止启动。请核对来源和发布页的 SHA-256，仅在确认可信时参考 [Apple 说明](https://support.apple.com/zh-cn/102445) 操作。

## 从源码安装

需要 Apple Silicon Mac、终端和 [uv](https://docs.astral.sh/uv/getting-started/installation/)。如果已安装 Homebrew，可用 `brew install uv`。首次安装需要联网获取 Python 3.13、依赖和模型。

```bash
git clone https://github.com/Yikai-Cao/LocalDictate.git
cd LocalDictate
bash setup.sh
bash start.sh
```

也可下载 ZIP，解压后在项目目录运行最后两条命令。首次启动时，在「系统设置 → 隐私与安全性」中为实际运行脚本的终端开启麦克风、输入监控和辅助功能。按系统提示重新启动终端。以后双击「启动.command」即可，保持终端窗口打开。按 Control+C 退出。

只想复用本地 Qwen3-ASR 权重时，首次安装请用 `bash setup.sh --model-dir "/模型目录"` 代替默认安装。所选目录须有配置、分词器和完整的 safetensors 权重，普通 Qwen 聊天模型不适用。安装脚本会加载模型自检。

## 模型

| 命令 | 用途 |
| --- | --- |
| `bash setup.sh` | 复用已记录的路径。首次安装按内存选择模型，16 GB 及以上选择 1.7B |
| `bash setup.sh --small` | 安装 [Qwen3-ASR-0.6B](https://huggingface.co/Qwen/Qwen3-ASR-0.6B) |
| `bash setup.sh --large` | 安装 [Qwen3-ASR-1.7B](https://huggingface.co/Qwen/Qwen3-ASR-1.7B) |
| `bash setup.sh --mixed` | 另装 [Maxkuo 中英混说 MLX 8-bit](https://huggingface.co/Maxkuo/Qwen3-ASR-1.7B-zh-TW-mlx-q8)，保留已有默认模型 |

混说版针对台湾普通话及中英混说微调，约 2.17 GB。在默认混说目录下加载时，使用 OpenCC 的 tw2sp 规则转为简体和部分大陆常用词。口音、术语和录音条件都会影响准确率，建议用同一段音频比较。两个模型依次加载，无需同时常驻。

```bash
bash start.sh --model default --file sample.wav
bash start.sh --model mixed --file sample.wav
```

双击「设置.command」切换模型，保存后退出并重新启动听写。只安装了混说版时，默认模型也指向混说版。常用人名和术语可写入本地 `vocab.txt`，一行一个，下次听写生效。

## 自定义按键

双击「设置.command」。按键和等待时间保存在本机 `settings.json`，空闲时自动重读。正在运行的命令行参数优先。

- **录音键**可选右 Option、右 Control、右 Command、右 Shift 或 F1 至 F20。若功能键被系统占用，请换一个空闲键。录音键本身仍会传给前台程序。
- **本机粘贴**和 **UU 远程粘贴**可各自选择或输入组合键。默认都为 `cmd+v`。可用 `ctrl+v`、`ctrl+shift+v`、`cmd+shift+v`、`shift+insert` 或 `copy`（仅复制）。自定义组合使用 cmd、ctrl、alt、shift 加一个 A–Z 字母或 insert，按美式键盘物理键位发送。请只设置目标程序实际的粘贴键。
- **UU 粘贴方式**默认「等待后自动粘贴」。听写完成后写入本机剪贴板，等待 0.85 秒，向原 UU 窗口发送一次粘贴快捷键。等待时间可设为 0 到 10 秒。选择「点击粘贴」后，首次粘贴要主动点「发送」。命令行指定 `--uu-delay` 会启用自动模式。
- **重新发送**适用于第一次粘贴没有收到文字的情况。15 秒内点浮窗的「重新发送」，即使文字相同，也会把这段听写重新写入本机剪贴板，再等待设定的同步时间，发送一次粘贴键。期间重复点击不会排队。若粘贴前检测到窗口切换或另行复制了不同内容，会取消这次粘贴。菜单栏「听写 → 复制上次听写」可单独复制。
- **同步限制**取决于 UU 的网络连接。程序无法确认 UU 是否已把剪贴板传到远端。网络慢时仍可能贴出旧内容。只有确认漏贴时再点，避免重复输入。程序不会按回车。

![UU 听写浮窗](docs/clipboard.png)

示例中 UU 自动等待 1.2 秒，随后发送 Control+V。

```bash
bash start.sh --key f13 --local-key cmd+v --uu-key ctrl+v --uu-delay 1.2
```

## 剪贴板与隐私

每次成功听写都会用最新文本覆盖系统剪贴板。浮窗消失或剪贴板被其他内容覆盖后，点 Mac 菜单栏「听写 → 复制上次听写」即可取回。程序仅在内存中保留最近一次结果，下次成功听写会替换它。「清除听写缓存」或退出会释放这段缓存，不会清空系统剪贴板。没有输入框、识别到窗口切换或粘贴未成功时，点进输入框再手动粘贴即可。遇到无法判断焦点的应用，可能仍会尝试粘贴，可将对应选项改为 `copy`。等待期间另行复制内容会取消自动粘贴，浮窗允许重新复制这次听写。

音频在本机处理，录音最长 5 分钟。常规听写不保存录音或历史文本。`--no-paste` 只在终端打印识别结果，`--file` 用于单文件转写。系统通用剪贴板、剪贴板管理器和远程软件可能同步或保留剪贴板内容，处理敏感内容前请检查相关设置。

## 开发与测试

运行 `.venv/bin/python -I test_local.py` 验证焦点切换、剪贴板保留、快捷键和设置。测试替换了系统剪贴板和按键发送函数。实机测试还应覆盖系统权限、物理按键和实际远控会话。

依赖包括 [mlx-qwen3-asr](https://pypi.org/project/mlx-qwen3-asr/)、[Silero VAD](https://github.com/snakers4/silero-vad)、[ONNX Runtime](https://onnxruntime.ai/) 和 [OpenCC Python](https://pypi.org/project/opencc-python-reimplemented/)。仓库不包含模型权重、语音样本、个人词表或本地配置。模型与依赖各自的许可见对应项目。

### 构建 DMG

在 Apple 芯片 Mac 上安装 Xcode 命令行工具和 uv，运行下列命令。构建使用独立的 Python 和支持 macOS 15 的 MLX 轮子，检查应用签名、二进制依赖、模型与个人文件误打包等情况。

```bash
export UV_PYTHON_INSTALL_DIR="$PWD/.build/python"
uv venv --managed-python --python 3.13.18 .build/portable
uv pip install --python .build/portable/bin/python --no-deps -r packaging/requirements.txt -r packaging/mlx-pins.txt
bash packaging/build.sh
bash packaging/dmg.sh
```

开发者可用 `dist/LocalDictate.app/Contents/MacOS/LocalDictate --self-test "/混说版目录" "/测试录音.wav"` 验证离线识别。录音格式为 16 kHz 单声道 16 位 PCM，需含人声。自检不监听键盘或录制麦克风。
