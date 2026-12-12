# RepoPin for VS Code

v0.3 新增「RepoPin: 继续排查任务」。将保存任务时的同一目录作为工作区根目录打开，选择一项任务，优先查看发生变化的源码和受影响的历史推断。跳转到的是当前磁盘位置，变化项只给补读提示。需要保存新版或删除任务时使用本地工作台。

在已信任的本地工作区，选中一段报错，右键「RepoPin: 定位选中的报错」。选中候选行即可打开源码。也可在命令面板运行「RepoPin: 从剪贴板定位报错」「RepoPin: 在本地改动中定位」「RepoPin: 返回最近的候选位置」或「RepoPin: 打开本地工作台」。

扩展依赖本机安装了 RepoPin 的 Python 解释器。在 [RepoPin 仓库](https://github.com/hhaotai/RepoPin) 根目录创建虚拟环境，激活后运行 `python -m pip install ".[ui,languages]"`。把解释器绝对路径填写到 VS Code 用户设置 `repopin.python`。Windows 使用虚拟环境中的 `Scripts/python.exe`，macOS/Linux 使用 `bin/python`。

读取磁盘快照。未保存的编辑不会进入索引。问题经进程标准输入传递，扩展不会把内容发送给模型。复制前检查所选片段。工作台在本机回环地址运行，关闭编辑器扩展时一并停止。

## 从源码安装

在仓库根目录执行 `python editors/vscode/package_local.py`。通过 VS Code 的「扩展 → 从 VSIX 安装」选择 dist 目录生成的本地包。该包未签名，未发布到 Marketplace。也可使用官方 @vscode/vsce 在扩展目录打包。
