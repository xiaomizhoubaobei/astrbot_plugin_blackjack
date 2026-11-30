# 21点游戏插件

[![GitHub Repo stars](https://img.shields.io/github/stars/xiaomizhoubaobei/astrbot_plugin_blackjack)](https://github.com/xiaomizhoubaobei/astrbot_plugin_blackjack)
[![GitHub forks](https://img.shields.io/github/forks/xiaomizhoubaobei/astrbot_plugin_blackjack)](https://github.com/xiaomizhoubaobei/astrbot_plugin_blackjack)
[![GitHub watchers](https://img.shields.io/github/watchers/xiaomizhoubaobei/astrbot_plugin_blackjack)](https://github.com/xiaomizhoubaobei/astrbot_plugin_blackjack)
[![GitHub issues](https://img.shields.io/github/issues/xiaomizhoubaobei/astrbot_plugin_blackjack)](https://github.com/xiaomizhoubaobei/astrbot_plugin_blackjack/issues)
[![GitHub license](https://img.shields.io/github/license/xiaomizhoubaobei/astrbot_plugin_blackjack)](https://github.com/xiaomizhoubaobei/astrbot_plugin_blackjack/blob/main/LICENSE)
[![GitHub release (latest by date)](https://img.shields.io/github/v/release/xiaomizhoubaobei/astrbot_plugin_blackjack)](https://github.com/xiaomizhoubaobei/astrbot_plugin_blackjack/releases)
[![Commit Activity](https://img.shields.io/github/commit-activity/w/xiaomizhoubaobei/astrbot_plugin_blackjack)](https://github.com/xiaomizhoubaobei/astrbot_plugin_blackjack)
[![GitHub last commit](https://img.shields.io/github/last-commit/xiaomizhoubaobei/astrbot_plugin_blackjack)](https://github.com/xiaomizhoubaobei/astrbot_plugin_blackjack)
[![GitHub contributors](https://img.shields.io/github/contributors/xiaomizhoubaobei/astrbot_plugin_blackjack)](https://github.com/xiaomizhoubaobei/astrbot_plugin_blackjack)
![Python Version](https://img.shields.io/badge/Python-3.12+-blue.svg)
![Maintenance](https://img.shields.io/badge/Maintained%3F-yes-green.svg)
![Status](https://img.shields.io/badge/status-active-success.svg)
![Repo Size](https://img.shields.io/github/repo-size/xiaomizhoubaobei/astrbot_plugin_blackjack.svg)
[![Repo Age](https://commit.cool/badge/age/XMZZUZHI/Astrbot/astrbot_plugin_blackjack)](https://cnb.cool/XMZZUZHI/Astrbot/astrbot_plugin_blackjack)
[![Issue Close Rate](https://commit.cool/badge/issues/close_rate/XMZZUZHI/Astrbot/astrbot_plugin_blackjack)](https://cnb.cool/XMZZUZHI/Astrbot/astrbot_plugin_blackjack)
[![PR Merge Rate](https://commit.cool/badge/pull/merge_rate/XMZZUZHI/Astrbot/astrbot_plugin_blackjack)](https://cnb.cool/XMZZUZHI/Astrbot/astrbot_plugin_blackjack)

一个基于AstrBot框架的21点游戏插件，支持PVE和PVP模式，具有完整的赌场级21点规则。

## 功能特性

- ✅ 经典21点游戏规则
- 🎯 PVE模式（玩家对战AI庄家）
- 👥 PVP模式（玩家之间对战）
- 💰 下注系统
- 🔄 支持加倍、分牌、投降、保险等高级玩法
- 📊 个人战绩统计
- 🏆 盈亏排行榜
- 🎮 简单直观的命令交互

## 安装方法

1. 将此插件文件夹复制到AstrBot的`plugins`目录下
2. 重启AstrBot服务

## 使用方法

### 基本命令

- `blackjack` - 查看21点游戏帮助
- `blackjack.create` - 创建新的PVE游戏
- `blackjack.create -n` - 创建新的PVP游戏（无庄家模式）
- `blackjack.end` - 强制结束当前游戏
- `blackjack.stats` - 查询个人战绩
- `blackjack.rank` - 查看盈亏排行榜

### 游戏流程

1. **创建游戏**: 使用 `blackjack.create` 创建PVE游戏或 `blackjack.create -n` 创建PVP游戏
2. **加入游戏**: 发送 `下注 <金额>` 加入游戏
3. **开始游戏**: 发送 `开始` 开始发牌
4. **游戏操作**:
   - `要牌` (`hit`/`h`) - 要一张牌
   - `停牌` (`stand`/`s`) - 停止要牌
   - `加倍` (`double`/`d`) - 双倍下注并要最后一张牌
   - `分牌` (`split`/`p`) - 如果手牌相同则分开
   - `投降` (`surrender`) - 投降并退回一半赌注
   - `保险` (`insurance`) - 在庄家明牌为A时购买保险

## 游戏规则

- **BJ赔率**: 21点（BJ）赔付3:2
- **庄家规则**: 庄家小于17点必须拿牌
- **分牌A规则**: 分裂A牌后每手只发一张牌

## 技术特点

- 使用Python 3.8+开发
- 基于AstrBot框架
- 支持多平台接入
- 异步非阻塞架构

## 作者

祁筱欣

## 许可证

GNU AFFERO GENERAL PUBLIC LICENSE Version 3 (AGPL-3.0)
