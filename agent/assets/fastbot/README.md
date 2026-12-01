# Fastbot_Android 依赖文件说明

你可以通过以下 **两种方式之一** 为 MonkeyHub 提供 Fastbot 运行依赖：

## 方式 A（推荐）：在 Web 控制台一键上传 `.zip`
在「新建多机压测任务」选择 **Fastbot_Android** 引擎后，直接上传包含以下文件的 `.zip` 压缩包，服务端会自动校验并分发缓存到所有接入的 Agent：
- `monkeyq.jar`
- `framework.jar`
- `fastbot-thirdpart.jar`
- `libs/<abi>/*.so`（如 `libs/arm64-v8a/libfastbot_native.so`、`libs/armeabi-v7a/libfastbot_native.so`）

## 方式 B：放到本地目录作为兜底
如果未在 Web 端上传依赖包，Agent 会自动回退读取本目录（或 `--fastbot-dir` / `MONKEYHUB_FASTBOT_DIR` 指定的目录）：
```text
agent/assets/fastbot/
├── monkeyq.jar
├── framework.jar
├── fastbot-thirdpart.jar
└── libs/
    ├── arm64-v8a/
    │   └── libfastbot_native.so
    └── armeabi-v7a/
        └── libfastbot_native.so
```
