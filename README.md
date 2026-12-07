# generate_from_yaml — MiniMax‑Music3 (MLX) YAML命令行生成工具
> 硬件目标：Apple Silicon M4 Pro 24GB；依赖 `mlx‑minimax‑music3` MLX社区推理包，**脱离ComfyUI**，复用原有ComfyUI工作流的YAML输入规范。

## 功能简介
- 读取ComfyUI工作流产出/兼容格式的YAML配置文件，调用MLX版本MiniMax‑Music‑3生成歌曲。
- 复刻原ComfyUI自定义节点 `MiniMaxMusicYamlParser` YAML解析逻辑。
- 内置三阶段进度回调打印：**自回归token阶段（可观测 s/frame 每帧耗时，对应ComfyUI中7‑8s/frame现象）、Flow‑Matching声学采样、Vocoder解码分块进度**。
- 输出目录自动生成：原始MLX输出wav + 后处理成品mp3（**CBR‑320kbps，44.1kHz，强制立体声**），同时保存yaml副本、caption、lyric文本。
- 支持指定本地模型目录，默认指向 `/Users/felix/mlx/MiniMax‑Music3‑8bit`。

> 注意：本脚本**不实现ComfyUI的tiled_decode（tile_size=1536 overlap=64）**，该功能属于Comfy‑Org PyTorch节点层扩展，`mlx‑minimax‑music3` 公开API未对外暴露该组参数。长音频内存压力请实际运行观测。

## 环境准备
### 1. Conda环境（mlx）
```bash
conda activate mlx
```

### 2. Python依赖安装
```bash
pip install mlx-minimax-music3 pydub pyyaml
brew install ffmpeg
```

### 3. 模型准备
下载 `mlx‑community/MiniMax‑Music3‑8bit` 权重，放置默认路径：
`/Users/felix/mlx/MiniMax‑Music3‑8bit`
> 也可以放在其它路径，运行时用 `-M /‑‑model` 参数指定。

## YAML输入格式规范
兼容原有ComfyUI `MiniMaxMusicYamlParser` 解析逻辑，必须字段：
```yaml
caption: |
  音乐全局描述、配器、人声、编曲段落
caption_cn: |
  中文翻译（脚本不读取此字段，保留原样复制输出）
lyrics: |
  [Intro]
  Mmm...
  [Verse]
  歌词内容
maxduration: 180
title: 歌曲名称
```
- `maxduration`：单位秒，会被钳位在 `10 ~ 300`（模型硬上限5分钟）
- `title`：用于文件夹与文件名，脚本会自动清洗非法路径字符
- `caption_cn`：脚本**不做业务读取**，仅原样拷贝保存到输出yaml副本。

## 运行方式
### 使用默认模型路径
```bash
python generate_from_yaml.py ./your_song.yaml
```

### 指定自定义模型目录
```bash
python generate_from_yaml.py ./your_song.yaml -M /path/to/your/model_dir
```

## 输出产物说明
执行后会在**输入yaml的同级目录**新建文件夹，文件夹名称为清洗后的`title`。
```
./your_title/
├─ your_title.wav          # MLX原生直接输出，原始波形，不做任何音频修改
├─ your_title.mp3          # ✅后处理成品：44100Hz、强制立体声、CBR恒定320kbps
├─ your_title.yaml         # 输入yaml完整副本
├─ your_title_caption.txt  # 单独保存caption文本
└─ your_title_lyric.txt    # 单独保存lyrics歌词文本
```

## 控制台输出说明
运行时终端实时打印三阶段进度：
1. **Autoregressive（阶段一，耗时大头）**
原地刷新输出：`frame X / Y | instant:X.XX s/frame | avg:X.XX s/frame`
> `instant`：当前这一帧耗时；如果数值持续大于8‑9s/frame，代表大概率发生内存swap，性能严重下降。
2. **Flow‑Matching（阶段二声学采样）**：打印step进度（默认30步）
3. **Decode‑Vocoder（阶段三分块解码）**：打印分块解码进度

全部完成后输出各阶段墙钟耗时报告：
```
==== Stage Timing Report ====
  autoregressive : 245.32 s
  acoustic       : 12.45 s
  decode         : 8.11 s
  output         : 0.02 s
[Timing] 全部总耗时: 265.98 s
```

## 脚本内可修改常量（脚本头部）
```python
SEED = 2947697995307          # 固定随机种子，对齐原ComfyUI工作流
DEFAULT_MODEL_PATH = "/Users/felix/mlx/MiniMax-Music3-8bit"
AUTOREG_CFG_SCALE = 1.7
AUTOREG_TOP_K = 50
FLOW_STEPS = 30
FLOW_CFG_SCALE = 1.7
```

## 已知限制 & 注意事项
1. **没有实现中断回调**：需要停止请直接 `Ctrl‑C`，会遗留未完成wav文件，需要手动清理。
2. **无tiled_decode开关**：库公开API没有暴露tile_size/overlap；长曲目内存表现需要实际测试。
3. wav文件为原始模型输出；**只有mp3会执行重采样、立体声强制转换**。
4. 运行前尽量关闭浏览器、大型IDE，释放统一内存，避免swap拖慢生成速度。
5. 本脚本**不处理MP3 ID3标签写入**，只输出音频与文本元文件。

## 排错提示
1. `Model directory not found`：检查 `-M` 指定的模型目录路径是否正确，目录内必须包含`manifest.json`。
2. YAML解析警告：yaml格式错误，脚本会回退默认参数 `maxduration=120`。
3. ffmpeg相关报错：确认 `brew install ffmpeg` 已执行，pydub依赖ffmpeg。
4. 帧耗时异常高：系统swap，关闭其它占用内存的软件。

## 和原ComfyUI工作流对应关系
| ComfyUI组件 | 脚本实现情况 |
|---|---|
| MiniMaxMusicYamlParser | ✅完全复刻解析、异常兜底、时长钳位 |
| AudioStreamProcessor | ✅仅作用于输出MP3；原始wav不处理 |
| MiniMax‑Music3子图参数 | ✅autoregressive_cfg_scale、top_k、flow_steps、flow_cfg_scale对齐 |
| tiled_decode(tile_size=1536 overlap=64) | ❌库API未暴露该配置 |
| Seed | ✅脚本头部大写常量固定，同原工作流 |
| 元数据保存(yaml/caption/lyric) | ✅全部落盘 |

## 参考
- 底层库：`mlx‑minimax‑music3`，MLX实现MiniMax‑Music3推理
- 原始ComfyUI工作流：`minimax_music3_workflow.json`
- YAML提示词规范：来自MiniMax‑AI官方 `music‑caption‑rewriter` 参考实现
