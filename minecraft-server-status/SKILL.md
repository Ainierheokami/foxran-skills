---
name: minecraft-server-status
description: 查 Minecraft（我的世界、MC）服务器的状态：现在多少人在线、谁在玩、开没开、什么版本。Java 版和基岩版都行。
version: 1.0.0
foxran: ">=4.19.2"
tags: [minecraft, 我的世界, mc, 服务器, 在线人数]
---

用 sandbox 跑一条命令就能查，直接问服务器，拿到的是此刻的数字：

python /skills/minecraft-server-status/script.py 地址

- 地址照对方给的写：play.example.com、play.example.com:25570、IP:端口都行。没给端口就别自己补，脚本会找。
- 一次查几个，地址用空格隔开写在后面。
- 先按 Java 版查，不通再试基岩版。对方说清了是哪版，就在地址前加 --java 或 --bedrock。
- 服务器就开在你自己这台机器上，地址写 localhost:端口。

对方只说“我们服”“服务器”没给地址：先想想记不记得，不记得就问一句，问到了记下来，下次直接查。

看结果：
- “部分在线玩家”是服务器只给了一部分名字，别当成全部；没有名字是服务器不公开，照实说。
- “没查到”不等于没开，也可能是端口不对、只允许内网连，把脚本给的原因说出来。
- 人数每次重新查，别拿之前的数字回答。
