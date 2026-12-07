# generate_from_yaml — MiniMax‑Music3 (mlx‑audio) YAML命令行生成工具
> 硬件目标：Apple Silicon M4 Pro 24GB；底层使用 **Blaizzy/mlx‑audio 指定commit版本**，不再使用废弃包`mlx‑minimax‑music3`；脱离ComfyUI，复用原有ComfyUI工作流YAML输入规范。

## 功能简介
- 读取ComfyUI工作流产出/兼容格式YAML配置，调用mlx‑audio推理MiniMax‑Music‑3生成歌曲。
- 复刻原ComfyUI自定义节点 `MiniMaxMusicYamlParser` YAML解析逻辑。
- mlx‑audio原生输出已经为 **44100Hz 立体声PCM wav**；脚本仅做mp3转码输出CBR‑320kbps，不再额外重采样、强制声道转换。
- 输出目录自动生成：原生wav + CBR‑320kbps mp3成品，同时保存yaml副本、caption、lyric文本。
- 支持传入**本地模型目录**或者**HuggingFace repo‑id字符串**。
> 注意：新版本mlx‑audio库**不再对外暴露autoregressive/flow/decode各阶段回调接口**，无法打印frame级进度与子阶段细分耗时，只能输出脚本整体总墙钟耗时；ComfyUI的`tiled_decode(tile_size=1536, overlap=64)`属于PyTorch节点层扩展，mlx‑audio没有对应配置项。

## 环境准备
### 1. Conda环境（audio，由mlx环境克隆而来）
```bash
conda activate audio
```

### 2. 安装指定commit版本mlx‑audio（关键，普通pip mlx‑audio不包含MiniMax‑Music3支持）
> 两种安装方式二选一：

#### 方式A：直接git+https安装（网络好）
```bash
python -m pip install "mlx-audio @ git+https://github.com/Blaizzy/mlx-audio.git@784b29e2691a93ca7483147d86f61859dfaa6296"
```

#### 方式B：本地clone源码安装（网络受限，你当前使用的方案）
```bash
git clone https://github.com/Blaizzy/mlx-audio.git mlx-audio_blaizzy
cd mlx-audio_blaizzy
git checkout 784b29e2691a93ca7483147d86f61859dfaa6296
# editable可编辑模式
pip install -e .
```

### 3. 附加依赖
```bash
pip install pydub pyyaml
brew install ffmpeg
```

### 4. 模型准备
- 可以本地预先下载权重放置默认路径：`/Users/felix/mlx/MiniMax‑Music3‑8bit`
- 也可以直接使用HF‑repo‑id，例如 `mlx‑community/MiniMax‑Music3‑8bit` / `mlx‑community/MiniMax‑Music3‑mxfp8`；网络受限场景推荐本地目录。

## YAML输入格式规范
完全兼容原有ComfyUI `MiniMaxMusicYamlParser` 解析逻辑：
```yaml
caption: |
  音乐全局描述、配器、人声、编曲段落
caption_cn: |
  中文翻译（脚本不读取此字段，原样复制到输出yaml副本）
lyrics: |
  [Intro]
  Mmm...
  [Verse]
  歌词内容
maxduration: 180
title: 歌曲名称
```
- `maxduration`：单位秒，钳位范围 `10 ~ 300`（模型最大5分钟）
- `title`：用于文件夹、文件名，脚本自动清洗非法路径字符
- `caption_cn`：仅原样拷贝，脚本不做业务解析

## 运行方式
### 使用默认本地模型路径
```bash
python generate_music.py ./your_song.yaml
```

### 指定自定义本地模型目录
```bash
python generate_music.py ./your_song.yaml -M /path/to/your/model_dir
```

### 直接使用HuggingFace repo‑id（网络可访问hf时）
```bash
python generate_music.py ./your_song.yaml -M mlx‑community/MiniMax‑Music3‑mxfp8
```

## 输出产物说明
执行后会在**输入yaml的同级目录**新建文件夹，文件夹名称为清洗后的`title`。
```
./your_title/
├─ your_title.wav          # mlx‑audio原生输出，44100Hz立体声，无任何修改
├─ your_title.mp3          # ✅成品：仅转码 CBR恒定320kbps，不做重采样/声道变换
├─ your_title.yaml         # 输入yaml完整副本
├─ your_title_caption.txt  # 单独保存caption文本
└─ your_title_lyric.txt    # 单独保存lyrics歌词文本
```

## 控制台输出说明
> ⚠️ 新版本库不再暴露内部三阶段回调，**不再打印frame/step/chunk细分进度**。
```
[YAML Parse] maxduration=180, title='xxx'

[Output Dir] /xxx/xxx
[Meta Files] Saved yaml/caption/lyric → /xxx/xxx

[Model Load] /Users/felix/mlx/MiniMax-Music3-8bit
[Generation] Running generate ...

[Timing] 全部总耗时: 245.70 s
[Raw WAV] MLX‑Audio原始输出: /xxx/xxx.wav
[AudioPost] Finished mp3: /xxx/xxx.mp3

==== All output files ====
  → /xxx/xxx.wav
  → /xxx/xxx.mp3
  → /xxx/xxx.yaml
  → /xxx/xxx_caption.txt
  → /xxx/xxx_lyric.txt
```

## 脚本头部可修改常量
```python
SEED = 2947697995307          # 固定随机种子，对齐原ComfyUI工作流
DEFAULT_MODEL_PATH = "/Users/felix/mlx/MiniMax‑Music3‑8bit"
FLOW_STEPS = 30               # Flow‑matching采样步数
MP3_CBR_BITRATE = "320k"      # mp3恒定比特率
```
> 注意：`autoregressive_cfg_scale`、`autoregressive_top_k`、`flow_cfg_scale` 参数在mlx‑audio该版本内部封闭，上层脚本不可配置。

## 已知限制 & 注意事项
1. **无内部阶段回调**：Ctrl‑C直接终止进程，会留下不完整wav，需要手动清理。
2. **没有tiled_decode开关**：mlx‑audio公开API没有对应tile_size/overlap参数；长曲目内存占用需要实际运行测试。
3. wav文件为模型原生输出；mp3仅做CBR‑320kbps转码，不再重采样、强制立体声。
4. 运行前尽量关闭浏览器、大型IDE，释放Apple统一内存，避免swap导致生成速度暴跌。
5. 脚本**不处理MP3 ID3标签写入**，只输出音频与元文本文件。
6. 必须使用指定commit版本mlx‑audio；普通pypi发布版mlx‑audio尚未包含MiniMax‑Music3支持。

## 排错提示
1. 模块导入报错：确认mlx‑audio安装为commit `784b29e2691a93ca7483147d86f61859dfaa6296`，并且已经激活`audio` conda环境。
2. `Model directory not found`：`‑M`传入本地路径时，检查路径是否正确展开`~`；传入HF‑repo‑id不会做磁盘存在校验。
3. YAML解析警告：yaml格式异常，脚本回退默认参数 `maxduration=120`。
4. ffmpeg相关报错：确认执行过`brew install ffmpeg`，pydub依赖ffmpeg做mp3编码。
5. 生成耗时异常高：大概率系统发生swap，关闭其他占用内存的软件。

## 和原ComfyUI工作流对应关系
| ComfyUI组件 | 脚本实现情况 |
|---|---|
| MiniMaxMusicYamlParser | ✅完全复刻解析、异常兜底、时长钳位 |
| AudioStreamProcessor | ✅仅MP3做CBR‑320kbps转码；原始wav完全不处理 |
| MiniMax‑Music3子图参数 | ⚠️`steps=30`、seed可配置；cfg、top_k库内部封闭，上层不可调 |
| tiled_decode(tile_size=1536 overlap=64) | ❌mlx‑audio无该对外配置 |
| Seed | ✅脚本头部常量固定，对齐原工作流 |
| 元数据保存(yaml/caption/lyric) | ✅全部落盘 |

## 参考
- 底层库：**Blaizzy/mlx‑audio commit:784b29e2691a93ca7483147d86f61859dfaa6296**
- HuggingFace模型：`mlx‑community/MiniMax‑Music3‑*` 系列量化权重
- 原始ComfyUI工作流：`minimax_music3_workflow.json`
- YAML提示词规范：来自MiniMax‑AI官方 music‑caption‑rewriter参考实现
