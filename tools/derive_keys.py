"""把 lldb 抓到的 PBKDF 参数派生成各库密钥，校验通过后写入 ~/.vchat/data/keys.json。
派生与校验逻辑和 vchat 自带的 `vchat key`（vchat_core/frida_keys.py）一致。
用法：python3 ~/.vchat/setup/derive_keys.py
"""
import hashlib
import json
import os
import sys
from pathlib import Path

TOOLKIT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(TOOLKIT))
from vchat_core import crypto  # noqa: E402
from vchat_core import decrypt_pipeline as dp  # noqa: E402

PRF_NAMES = {3: "sha256", 5: "sha512"}
CAPTURE = Path(os.environ.get("VCHAT_CAPTURE", str(Path.home() / ".vchat/setup/capture.jsonl")))
KEYS = Path.home() / ".vchat/data/keys.json"


def main():
    storage = dp.find_db_storage()
    if not storage:
        sys.exit("找不到微信数据目录")
    dbs = dp.enumerate_dbs(storage)
    cached = json.loads(KEYS.read_text()) if KEYS.exists() else {}
    records = []
    if CAPTURE.exists():
        records = [json.loads(line) for line in CAPTURE.read_text().splitlines() if line.strip()]

    keys, ok = {}, set()
    recovered = []
    for db in dbs:
        rel = str(db.relative_to(storage))
        with open(db, "rb") as f:
            salt = f.read(16)
        if cached.get(rel) and crypto.quick_verify_key(db, cached[rel]):
            keys[rel] = cached[rel]
            ok.add(rel)
            continue
        for r in records:
            if r.get("salt") != salt.hex():
                continue
            names = []
            for n in (PRF_NAMES.get(r.get("prf"), "sha512"), "sha512", "sha256"):
                if n not in names:
                    names.append(n)
            for n in names:
                dk = hashlib.pbkdf2_hmac(n, bytes.fromhex(r["pwd"]), salt, int(r["rounds"]), dklen=32).hex()
                if crypto.quick_verify_key(db, dk):
                    keys[rel] = dk
                    ok.add(rel)
                    recovered.append(rel)
                    break
            break
        print(("  ✓ " if rel in ok else "  ✗ ") + rel)

    KEYS.parent.mkdir(parents=True, exist_ok=True)
    KEYS.write_text(json.dumps(keys, indent=1))
    print("\n密钥：{} / {} 个库（本次新恢复 {} 个，抓到的记录 {} 条）".format(
        len(ok), len(dbs), len(recovered), len(records)))


if __name__ == "__main__":
    main()
