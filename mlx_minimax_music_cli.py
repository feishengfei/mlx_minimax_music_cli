#!/usr/bin/env python3
"""
MiniMax‑Music3 MLX 独立脚本，对接YAML输入
环境：conda mlx，已安装 pip install mlx‑minimax‑music3 pydub
注意：pydub依赖ffmpeg，brew install ffmpeg

运行示例：
  python generate_from_yaml.py ./song.yaml
  python generate_from_yaml.py ./song.yaml -M /other/model/path
"""
import argparse
import yaml
import re
import time
from pathlib import Path
from pydub import AudioSegment
from mlx_minimax_music3 import Music3Pipeline, GenerationRequest

# ===================== 常量（对齐原始ComfyUI工作流） =====================
SEED = 2947697995307
DEFAULT_MODEL_PATH = "/Users/felix/mlx/MiniMax-Music3-8bit"
# 对齐ComfyUI MiniMaxMusic3TextEncode + KSampler 参数
AUTOREG_CFG_SCALE = 1.7
AUTOREG_TOP_K = 50
FLOW_STEPS = 30
FLOW_CFG_SCALE = 1.7

# mp3输出配置：恒定比特率CBR 320kbps，44100Hz，强制立体声
MP3_CBR_BITRATE = "320k"
MP3_TARGET_SAMPLE_RATE = 44100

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
    后处理：仅用于生成mp3成品
    1.读取原始wav
    2.重采样到44100Hz
    3.强制立体声（单声道复制左右通道）
    4.导出 CBR 320kbps mp3
    """
    seg = AudioSegment.from_wav(str(src_wav))
    seg = seg.set_frame_rate(MP3_TARGET_SAMPLE_RATE)
    if seg.channels == 1:
        seg = seg.set_channels(2)
        print("[AudioPost] mono → stereo (duplicate channels)")
    seg.export(
        dst_mp3,
        format="mp3",
        bitrate=MP3_CBR_BITRATE
    )
    print(f"[AudioPost] Finished mp3: {dst_mp3.resolve()}")

def main():
    parser = argparse.ArgumentParser(description="MiniMax‑Music3 MLX generate from yaml")
    # yaml路径改为位置必选参数
    parser.add_argument("yaml", type=Path, help="输入yaml文件路径")
    parser.add_argument("-M", "--model", default=DEFAULT_MODEL_PATH, type=Path, help="模型本地目录")
    args = parser.parse_args()

    yaml_in: Path = args.yaml
    model_dir: Path = args.model
    if not yaml_in.exists():
        raise FileNotFoundError(f"Input yaml not found: {yaml_in}")
    if not model_dir.exists():
        raise FileNotFoundError(f"Model directory not found: {model_dir}")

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

    # 2.加载pipeline
    print(f"\n[Model Load] {model_dir.resolve()}")
    pipe = Music3Pipeline(str(model_dir))

    # 3. GenerationRequest 严格匹配类签名，对齐ComfyUI原始参数
    req = GenerationRequest(
        caption=caption,
        lyrics=lyrics,
        audio_duration=float(maxduration),
        seed=SEED,
        autoregressive_cfg_scale=AUTOREG_CFG_SCALE,
        autoregressive_top_k=AUTOREG_TOP_K,
        flow_steps=FLOW_STEPS,
        flow_cfg_scale=FLOW_CFG_SCALE
    )

    # 计时区分两个阶段：1 token生成；2解码
    t0_total = time.perf_counter()
    t_stage1_start = time.perf_counter()
    result = pipe.generate(request=req, output=str(raw_wav_out), overwrite=True)
    t_stage1_end = time.perf_counter()

    stage1_elapsed = t_stage1_end - t_stage1_start
    print(f"\n[Timing] 阶段一 Token生成: {stage1_elapsed:.2f} s")

    if hasattr(result, "metadata") and hasattr(result.metadata, "decode_time"):
        stage2_elapsed = result.metadata.decode_time
        print(f"[Timing] 阶段二 VAE‑Flow解码: {stage2_elapsed:.2f} s")
    total_elapsed = time.perf_counter() - t0_total
    print(f"[Timing] 总生成耗时: {total_elapsed:.2f} s")
    print(f"[Raw WAV] MLX原始输出: {raw_wav_out.resolve()}")

    # 4.后处理得到成品mp3
    post_process_audio_to_mp3(raw_wav_out, final_mp3_out)

    print("\n==== All output files ====")
    for fobj in [raw_wav_out, final_mp3_out, yaml_copy, caption_txt, lyric_txt]:
        print(f"  → {fobj.resolve()}")

if __name__ == "__main__":
    main()
