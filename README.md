# 雨课堂助手 iOS 版（重写）

把 [thuhollow2/yuketang](https://github.com/thuhollow2/yuketang) 的 Android 版（APK：Chaquopy + Jetpack Compose）重写为 iOS 可用的 app：核心业务逻辑（`yuketang.py` / `util.py` / `send.py` / `llm.py` / `draw.py`）原样沿用，界面用 Python 的 Toga 框架重写，由 Briefcase 生成 Xcode 工程，在 GitHub Actions 的 macOS 云主机上用 Xcode 归档打包成未签名 IPA。

## 目录

- `tools/app.py`：Toga 界面（首页状态/启停、账号与通知/模型开关、JSON 配置编辑、日志、文件、扫码二维码）。
- `tools/runner.py`：Android `android_entry.py` 的 iOS 移植（runner 线程、`runner.log`、`status.json`）。
- `tools/freetype.py`：用 Pillow 实现的 `freetype-py` 垫片（iOS 没有 freetype-py 轮子）。
- `tools/make_icon.py`：构建时用上游 `msyh.ttc` 生成 1024 像素应用图标。
- `.github/workflows/ios-ipa.yml`：macOS 云主机构建流程（拼装源码 → Briefcase → xcodebuild archive → 打包 IPA → 发布 Release）。

## 构建

推送到 `main` 或手动运行 **Build iOS IPA** 工作流。成功后 IPA 发布在 Releases 的 `ios-v0.1.5`。

## 已知限制

- IPA 为未签名包，需要 AltStore / Sideloadly / 爱思助手等工具用 Apple ID 自签后安装。
- iOS 不允许普通应用长期后台常驻：切到后台后 runner 会被系统挂起，回到前台后继续（Android 版是前台服务）。
- 账号详细参数、通知服务/模型的新增仍通过 JSON 页编辑，未逐一做成表单。
