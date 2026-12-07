#!/usr/bin/env python3
"""
MiniMax‑Music3 MLX‑Audio 独立YAML命令行生成工具
环境：conda activate audio，使用Blaizzy/mlx‑audio指定commit版本
依赖：pip install pydub pyyaml ; brew install ffmpeg

运行示例：
  python generate_music.py ./song.yaml
  python generate_music.py ./song.yaml -M ~/mlx/MiniMax-Music3-8bit
"""
import argparse
import yaml
import re
import time
from pathlib import Path
from pydub import AudioSegment
import mlx.core as mx
from mlx_audio.music import load
from mlx_audio.audio_io import write as audio_write

# ===================== 常量（对齐原始ComfyUI工作流） =====================
SEED = 2947697995307
DEFAULT_MODEL_PATH = "/Users/felix/mlx/MiniMax-Music3-8bit"
FLOW_STEPS = 30
# mp3输出配置：恒定比特率CBR 320kbps
MP3_CBR_BITRATE = "320k"

def sanitize_filename(name: str) -> str:
    """清洗文件名/目录名，替换非法字符为下划线"""
    if not isinstance(name, str):
        name = ""
    bad_chars = r'[\/:*?"<>|]'
    clean = re.sub(bad_chars, "_", name.strip())
    if len(clean) == 0:
        clean = "untitled_gen"
    return clean

def parse_yaml_file(yaml_path: Path):
    """复刻ComfyUI MiniMaxMusicYamlParser节点逻辑"""
    title_out = ""
    caption_out = ""
    lyric_out = ""
    maxdur_out = 120
    try:
        with open(yaml_path, "r", encoding="utf-8") as f:
            data = yaml.safe_load(f)
        if isinstance(data, dict):
            title_out = data.get("title", "").strip()
            caption_out = data.get("caption", "").strip()
            lyric_out = data.get("lyrics", "").strip()
            raw_dur = data.get("maxduration", 120)
            if isinstance(raw_dur, int):
                maxdur_out = raw_dur
    except Exception as e:
        print(f"[WARN] YAML parse failed, use defaults. err: {str(e)}")
    # 钳位 10‑300
    maxdur_out = max(10, min(300, maxdur_out))
    print(f"[YAML Parse] maxduration={maxdur_out}, title={repr(title_out)}")
    return title_out, caption_out, lyric_out, maxdur_out

def post_process_audio_to_mp3(src_wav: Path, dst_mp3: Path):
    """
    仅转码输出CBR‑320kbps mp3。
    注意：mlx‑audio原生输出已经是44100Hz立体声，不再做重采样、声道转换。
    """
    seg = AudioSegment.from_wav(str(src_wav))
    seg.export(
        dst_mp3,
        format="mp3",
        bitrate=MP3_CBR_BITRATE
    )
    print(f"[AudioPost] Finished mp3: {dst_mp3.resolve()}")

def is_local_filesystem_path(s: str) -> bool:
    """简单判断是否为本地磁盘路径：以 / ~ 开头则视为本地路径，否则当做HF repo‑id"""
    return s.startswith("/") or s.startswith("~")

def main():
    parser = argparse.ArgumentParser(description="MiniMax‑Music3 MLX‑Audio generate from yaml")
    parser.add_argument("yaml", type=Path, help="输入yaml文件路径")
    parser.add_argument("-M", "--model", default=DEFAULT_MODEL_PATH, help="本地模型目录 或者 HuggingFace repo‑id")
    args = parser.parse_args()

    yaml_in: Path = args.yaml
    model_arg: str = args.model

    if not yaml_in.exists():
        raise FileNotFoundError(f"Input yaml not found: {yaml_in}")

    # 本地路径才做存在性校验；HF仓库id跳过磁盘校验
    if is_local_filesystem_path(model_arg):
        model_p = Path(model_arg).expanduser()
        if not model_p.exists():
            raise FileNotFoundError(f"Model directory not found: {model_p.resolve()}")

    # 1.解析yaml
    title_raw, caption, lyrics, maxduration = parse_yaml_file(yaml_in)
    sanitized_title = sanitize_filename(title_raw)
    out_root = Path(yaml_in.parent) / sanitized_title
    out_root.mkdir(exist_ok=True)
    print(f"\n[Output Dir] {out_root.resolve()}")

    # 输出附属文本文件
    yaml_copy = out_root / f"{sanitized_title}.yaml"
    caption_txt = out_root / f"{sanitized_title}_caption.txt"
    lyric_txt = out_root / f"{sanitized_title}_lyric.txt"
    with open(yaml_in, "rb") as src, open(yaml_copy, "wb") as dst:
        dst.write(src.read())
    with open(caption_txt, "w", encoding="utf-8") as f:
        f.write(caption)
    with open(lyric_txt, "w", encoding="utf-8") as f:
        f.write(lyrics)
    print(f"[Meta Files] Saved yaml/caption/lyric → {out_root}")

    raw_wav_out = out_root / f"{sanitized_title}.wav"
    final_mp3_out = out_root / f"{sanitized_title}.mp3"

    # 2.加载模型
    print(f"\n[Model Load] {model_arg}")
    model = load(model_arg)

    # 3.生成迭代获取音频块
    t0_total = time.perf_counter()
    chunks = []
    sample_rate = None

    print("[Generation] Running generate ...")
    for res in model.generate(
        text=caption,
        lyrics=lyrics,
        duration=float(maxduration),
        steps=FLOW_STEPS,
        seed=SEED
    ):
        if sample_rate is None:
            sample_rate = res.sample_rate
        elif res.sample_rate != sample_rate:
            raise RuntimeError(f"Inconsistent sample rate: got {res.sample_rate}, expected {sample_rate}")
        chunks.append(res.audio)

    if not chunks or sample_rate is None:
        raise RuntimeError("Generation produced empty audio result")

    # 拼接全部音频片段
    if len(chunks) == 1:
        full_audio = chunks[0]
    else:
        full_audio = mx.concatenate(chunks, axis=0)

    # 写出原生wav（mlx‑audio原生44100Hz stereo）
    audio_write(raw_wav_out, full_audio, sample_rate)
    total_elapsed = time.perf_counter() - t0_total

    print(f"\n[Timing] 全部总耗时: {total_elapsed:.2f} s")
    print(f"[Raw WAV] MLX‑Audio原始输出: {raw_wav_out.resolve()}")

    # 4.转码得到mp3成品（仅CBR‑320kbps，不再做重采样/声道转换）
    post_process_audio_to_mp3(raw_wav_out, final_mp3_out)

    print("\n==== All output files ====")
    for fobj in [raw_wav_out, final_mp3_out, yaml_copy, caption_txt, lyric_txt]:
        print(f"  → {fobj.resolve()}")

if __name__ == "__main__":
    main()
