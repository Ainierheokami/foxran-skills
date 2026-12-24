# foxran-skills

Foxran Agent 的可选技能。每个文件夹是一个技能，装了才会加载。

| 技能 | 用途 | 导入地址 |
| --- | --- | --- |
| [qq-avatar](qq-avatar/SKILL.md) | 用 QQ 号获取头像，去看、去发、去改图 | `Ainierheokami/foxran-skills/qq-avatar` |
| [minecraft-server-status](minecraft-server-status/SKILL.md) | 查 Minecraft 服务器在线人数、玩家和版本，Java 版和基岩版都行 | `Ainierheokami/foxran-skills/minecraft-server-status` |

## 安装

在 WebUI 的「插件市场」里选「技能」，点安装就行，装好马上能用；更新和卸载也在那里（需要 Foxran 4.20.0 或更新）。

其他办法：

- 在「能力管理」页点「导入技能」，填上表里的导入地址，预览没问题后批准。
- 把技能文件夹直接复制到 Foxran 项目根目录的 `skills/` 下。

## 添加技能

新建一个文件夹，里面放 `SKILL.md`，开头写 `name`、`description`、`version`、`tags`。推送后它会自动出现在插件市场里，不用再登记；改了内容记得把 `version` 加一。

- 需要较新的 Foxran 时加一行 `foxran: ">=4.19.2"`，版本不够的装不上，会说明原因。
- 正文不超过 900 字时，聊到相关内容会直接带上全文；更长的只带一行简介，需要时再激活。
- 需要跑代码的技能，把脚本放在 `script.py`（或 `scripts/` 下），正文里写清命令和参数：`python /skills/技能名/script.py 参数`。脚本在沙盒里运行，用到时会自动放进去（需要 Foxran 4.19.2 或更新）。
