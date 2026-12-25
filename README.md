# WeLearn 学习助手

基于开源项目 [jhl337/Auto_WeLearn](https://github.com/jhl337/Auto_WeLearn) 修改的 WeLearn 学习辅助工具。
支持按小节挑选刷学习时长、并发执行、自动登录、进度条与结束提示音。

> 本项目仅供学习交流，请勿用于有偿代刷或任何商业用途。

## 界面截图

![登录](images/login.png)

![设置](images/settings.png)

![日志](images/log.png)

## 功能

- 选课程 → 选单元（或全部单元）→ 读取小节列表 → 勾选要刷的小节，只处理勾选的小节
- 刷时长模式：固定时长 / 随机时长，并发 1~5
- 刷作业模式：提交完成状态与正确率
- 记住账号密码，下次打开自动登录（保存在本机 `%APPDATA%\WeLearnHelper\login.json`）
- 总进度条 0~100%
- 任务结束提示音（叮咚）
- 网络异常时自动重试（心跳、保存）

## 使用步骤

1. 打开 `WeLearn学习助手.exe`（Windows 10/11 64 位）
2. 输入 WeLearn 账号密码并登录
3. 刷新课程列表 → 选中课程 → 点「选择课程」
4. 在「单元选择」中选具体单元，或选全部单元
5. 点「读取小节列表」，勾选要刷的小节
6. 选择学习模式、时长设置与并发数
7. 点「开始学习」，切到日志页查看进度

## 下载

到 [Releases](https://github.com/seils/WeLearnHelper/releases/latest) 下载最新版 exe。

首次运行时若被 Windows SmartScreen 拦截，点「更多信息」→「仍要运行」。

## 说明

- 仅支持 Windows 10/11 64 位，单文件 exe，无需安装 Python
- 学习时长以网站服务器记录为准；每个节点有站点自己的时长上限，到达上限后程序会自动跳过等待
- 并发数建议 1~3，过高可能被服务端判定为异常
- 账号密码只保存在本机 `%APPDATA%\WeLearnHelper\login.json`，不会上传到任何服务器
- 网站改版后接口可能失效；详细排错日志在 `%APPDATA%\WeLearnHelper\debug.log`

## 项目结构

- `source/new_main.py`：主程序（PyQt5 + requests）
- `source/build_final.py`：打包脚本
- `source/draw_icons.ps1`、`source/icons/`：图标生成脚本与素材
- `images/`：界面截图

## 致谢

- 原版作者：[jhl337](https://github.com/jhl337)，原项目：[Auto_WeLearn](https://github.com/jhl337/Auto_WeLearn)
- 本项目在原版基础上重写了入口程序与界面，并修复了接口参数

## 免责声明

本项目仅供学习交流使用，请于下载后 24 小时内删除。使用本项目产生的一切后果由使用者自行承担。
