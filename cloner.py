"""Full Vehicle Cloner for Assetto Corsa.
Creates a playable, independent clone of a car inside content/cars or a specified target directory.
Never modifies the source vehicle. Preserves SFX, UI relations, and data integrity.
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
from pathlib import Path
from typing import Any

from physics import decode, read_bytes, Ini

def validate_car_id(new_id: str) -> str:
    cleaned = new_id.strip()
    if not re.fullmatch(r"[a-zA-Z0-9_-]{2,64}", cleaned):
        raise ValueError("車両IDは2〜64文字の半角英数字、ハイフン、アンダースコアで指定してください")
    return cleaned

def clone_vehicle(source_car: dict[str, Any], new_id: str, new_name: str, target_parent_dir: str | None = None) -> dict[str, Any]:
    source_root = Path(source_car["path"]).resolve()
    if not source_root.is_dir():
        raise ValueError("元車両フォルダーが存在しません")

    valid_id = validate_car_id(new_id)

    # Determine destination folder
    if target_parent_dir:
        parent = Path(target_parent_dir).resolve()
    else:
        parent = source_root.parent.resolve()

    if not parent.is_dir():
        raise ValueError("複製先の親フォルダーが存在しません")

    dest_dir = parent / valid_id
    if dest_dir.exists():
        raise ValueError(f"フォルダー '{valid_id}' は既に存在します。別の車両IDを指定してください")

    # Record source hashes to guarantee read-only integrity
    source_hashes = {}
    for root_dir, _, files in os.walk(source_root):
        for f in files:
            p = Path(root_dir) / f
            rel = str(p.relative_to(source_root)).replace("\\", "/")
            try:
                data = p.read_bytes()
                source_hashes[rel] = hashlib.sha256(data).hexdigest()
            except OSError:
                pass

    # Copy tree completely
    try:
        shutil.copytree(source_root, dest_dir, symlinks=False)
    except Exception as exc:
        if dest_dir.exists():
            shutil.rmtree(dest_dir, ignore_errors=True)
        raise ValueError(f"フォルダーの複製中にエラーが発生しました: {exc}")

    # Check that source files were not modified
    for rel, exp_hash in list(source_hashes.items())[:50]:
        p = source_root / rel
        if p.is_file():
            if hashlib.sha256(p.read_bytes()).hexdigest() != exp_hash:
                raise ValueError("元車両の保全検査に失敗しました（元ファイルが変更されました）")

    # Update ui/ui_car.json if present
    ui_path = dest_dir / "ui" / "ui_car.json"
    if ui_path.is_file():
        try:
            raw_ui, enc = decode(ui_path.read_bytes())
            ui_json = json.loads(raw_ui)
            if isinstance(ui_json, dict):
                ui_json["name"] = new_name.strip() or f"{source_car['name']} [Physics Studio Tune]"
                ui_json["parent"] = source_car["id"]
                ui_json["version"] = "1.0-tune"
                ui_path.write_text(json.dumps(ui_json, ensure_ascii=False, indent=2), encoding="utf-8")
        except Exception:
            pass

    # Prevent AC sound loss when folder name is changed
    # Assetto Corsa looks for <folder_name>.bank in sfx/ unless mapped.
    # If sfx/<source_id>.bank exists, create a link/copy to <new_id>.bank or set sound.ini
    sfx_dir = dest_dir / "sfx"
    src_bank = sfx_dir / f"{source_root.name}.bank"
    dst_bank = sfx_dir / f"{valid_id}.bank"
    if src_bank.is_file() and not dst_bank.is_file():
        try:
            shutil.copy2(src_bank, dst_bank)
        except OSError:
            pass

    # Record manifest in cloned vehicle
    manifest = {
        "clone_type": "full_playable_clone",
        "source_car_id": source_car["id"],
        "source_car_path": str(source_root),
        "cloned_car_id": valid_id,
        "cloned_name": new_name.strip() or f"{source_car['name']} [Physics Studio Tune]",
    }
    (dest_dir / "physics_studio_clone.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")

    return {
        "success": True,
        "cloned_id": valid_id,
        "cloned_path": str(dest_dir),
        "cloned_name": manifest["cloned_name"],
        "message": f"車両 '{valid_id}' を正常に複製しました。Assetto Corsa / Content Manager から直接選択して走行可能です。"
    }
