"""Download optional offline models once, outside the Streamlit process."""
import os
from pathlib import Path

os.environ.setdefault("HF_HUB_DISABLE_XET", "1")
from huggingface_hub import hf_hub_download

if __name__ == "__main__":
    root = Path(__file__).parent / ".models"
    for repo, filename in [
        ("sentence-transformers/all-MiniLM-L6-v2", "tokenizer.json"),
        ("sentence-transformers/all-MiniLM-L6-v2", "onnx/model_quint8_avx2.onnx"),
        ("Qwen/Qwen2.5-1.5B-Instruct-GGUF", "qwen2.5-1.5b-instruct-q4_k_m.gguf"),
    ]:
        print(hf_hub_download(repo, filename, local_dir=root))
