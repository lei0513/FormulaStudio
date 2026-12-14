"""Explicit online deployment; normal app execution never downloads models."""
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]

def main():
    from huggingface_hub import snapshot_download
    snapshot_download('breezedeus/pix2text-mfr-1.5',revision='1cef9f0bdcd6a4c63df7de1311fb0894593340cc',local_dir=ROOT/'models/pix2text',allow_patterns=['*.json','*.onnx','*.txt'])
    print('模型部署完成。可断网运行；识别结果仍需人工检查。')

if __name__=='__main__':main()
