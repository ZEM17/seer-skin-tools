# Seer Skin Tools

用于赛尔号精灵动画的离线重绘工具。可以把图集拆成带编号的透明 PNG，按组重绘后沿用原动作预览，再导出新的 Unity AssetBundle。

本仓库只含工具和文档。请自行准备有权使用的本地资源。工具不连接游戏、不安装 MOD，也不处理登录时的资源清理或完整性校验。

## 快速开始

以下命令在仓库根目录运行，使用 Python 3.11。将示例中的 input.bundle 换成源文件路径。demo 是将要创建的目录。

~~~sh
python -m venv .venv
# Windows PowerShell
.\.venv\Scripts\Activate.ps1
# macOS 或 Linux 使用 source .venv/bin/activate
python -m pip install -r requirements.txt
python scripts/skin.py extract demo --source input.bundle
python scripts/skin.py preview demo --out original.html
~~~

用浏览器打开 original.html。先试改一个部件，在 demo 下新建 redraw 文件夹，把 parts/000.png 的重绘版保存为 redraw/000.png。保留透明通道、方向、比例和留白。未替换的部件继续使用原图。

## 批量重绘

~~~sh
python scripts/sheets.py plan demo
python scripts/sheets.py join demo --group 0
~~~

1. 查看 demo/sheets/groups.json 的分组，组号从 0 开始。重新执行 plan 会覆盖分组。
2. 用绘图软件或生图模型编辑 demo/sheets/in000.png，另存为同目录下的 out000.png。保留网格位置和透明背景。脚本本身不调用生图服务。
3. 拆回单件并重新预览。已有的重绘文件会保留，出现 review 时请人工检查该格是否越界。省略 --group 可处理所有组。

~~~sh
python scripts/sheets.py split demo --group 0
python scripts/skin.py preview demo --out edited.html
python scripts/skin.py audit demo
~~~

audit 列出相邻帧的位移、换片数量和首尾差异。纹理闪烁仍需播放检查。详见[分组提示词和雷翼跳帧案例](docs/art.md)。

## 导出

~~~sh
python scripts/skin.py pack demo --source input.bundle --out edited.bundle
~~~

使用拆包时的同一个源文件，指定新的输出路径。脚本重新载入结果并检查对象、纹理数据和采样误差，生成 edited.bundle.json 报告。导出会将重绘图缩放到原图集的位置，BC7 压缩可能带来色差。

另可通过 Node.js、Chrome 和 FFmpeg 录制本工具生成的预览，按需设置 CHROME 环境变量指向浏览器可执行文件。示例导出待机动作前 120 帧。

~~~sh
node scripts/render.cjs edited.html standby.mp4 standby 120
~~~

## 适用范围

仅适配单张 Texture2D 和单个包含 Sequences 的动画对象，回包要求外置 BC7 纹理且只有一级 mip。不同版本的资源结构可能不兼容。

本地验证样本为 8192 × 4096 图集、511 个部件、7 个动作。用第 0 组的 4 个部件做了拼表、切分、生成 HTML 和回包读回测试。示例资源不随仓库分发。
