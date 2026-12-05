"""Physics Parameter Editor.
Provides schema-validated parameter reading, diff generation, and safe committing.
Works with drafts.py to preserve comments, untouched keys, and original files.
"""
from __future__ import annotations

import difflib
import hashlib
import re
import math
import json
import os
from datetime import datetime, timezone
from uuid import uuid4
from pathlib import Path
from typing import Any

from drafts import patch_ini
from physics import decode, read_bytes, Ini, lut_points
from schema import describe_file, describe_key

# Editable parameter definitions: file, section, key, label, unit, min, max, type
PARAM_DEFS = {
    "total_mass": {"file": "data/car.ini", "section": "BASIC", "key": "TOTALMASS", "label": "車両総質量", "unit": "kg", "min": 200, "max": 5000, "type": "int"},
    "cg_location": {"file": "data/suspensions.ini", "section": "BASIC", "key": "CG_LOCATION", "label": "重心位置 (前後配分比率)", "unit": "", "min": 0.2, "max": 0.8, "type": "float"},

    "front_spring_rate": {"file": "data/suspensions.ini", "section": "FRONT", "key": "SPRING_RATE", "label": "フロント ばね定数", "unit": "N/m", "min": 5000, "max": 500000, "type": "int"},
    "rear_spring_rate": {"file": "data/suspensions.ini", "section": "REAR", "key": "SPRING_RATE", "label": "リア ばね定数", "unit": "N/m", "min": 5000, "max": 500000, "type": "int"},

    "front_damp_bump": {"file": "data/suspensions.ini", "section": "FRONT", "key": "DAMP_BUMP", "label": "フロント ダンパー減衰 (縮み)", "unit": "N·s/m", "min": 500, "max": 50000, "type": "int"},
    "front_damp_fast_bump": {"file": "data/suspensions.ini", "section": "FRONT", "key": "DAMP_FAST_BUMP", "label": "フロント 高速縮み減衰", "unit": "N·s/m", "min": 100, "max": 50000, "type": "int"},
    "front_damp_fast_thresh": {"file": "data/suspensions.ini", "section": "FRONT", "key": "DAMP_FAST_BUMP_THRESHOLD", "label": "フロント 減衰高速切替閾値", "unit": "m/s", "min": 0.01, "max": 1.0, "type": "float"},
    "front_damp_rebound": {"file": "data/suspensions.ini", "section": "FRONT", "key": "DAMP_REBOUND", "label": "フロント ダンパー減衰 (伸び)", "unit": "N·s/m", "min": 500, "max": 50000, "type": "int"},
    "front_damp_fast_rebound": {"file": "data/suspensions.ini", "section": "FRONT", "key": "DAMP_FAST_REBOUND", "label": "フロント 高速伸び減衰", "unit": "N·s/m", "min": 100, "max": 50000, "type": "int"},

    "front_bumpstop_up": {"file": "data/suspensions.ini", "section": "FRONT", "key": "BUMPSTOP_UP", "label": "フロント バンプストップ隙間", "unit": "m", "min": 0.01, "max": 0.20, "type": "float"},
    "front_bumpstop_dn": {"file": "data/suspensions.ini", "section": "FRONT", "key": "BUMPSTOP_DN", "label": "フロント リバウンドストップ隙間", "unit": "m", "min": 0.01, "max": 0.20, "type": "float"},
    "front_packer_range": {"file": "data/suspensions.ini", "section": "FRONT", "key": "PACKER_RANGE", "label": "フロント パッカー調整範囲", "unit": "m", "min": 0.0, "max": 0.50, "type": "float"},
    "front_bump_stop_rate": {"file": "data/suspensions.ini", "section": "FRONT", "key": "BUMP_STOP_RATE", "label": "フロント バンプラバー剛性", "unit": "N/m", "min": 5000, "max": 500000, "type": "int"},

    "rear_damp_bump": {"file": "data/suspensions.ini", "section": "REAR", "key": "DAMP_BUMP", "label": "リア ダンパー減衰 (縮み)", "unit": "N·s/m", "min": 500, "max": 50000, "type": "int"},
    "rear_damp_rebound": {"file": "data/suspensions.ini", "section": "REAR", "key": "DAMP_REBOUND", "label": "リア ダンパー減衰 (伸び)", "unit": "N·s/m", "min": 500, "max": 50000, "type": "int"},
    "rear_bumpstop_up": {"file": "data/suspensions.ini", "section": "REAR", "key": "BUMPSTOP_UP", "label": "リア バンプストップ隙間", "unit": "m", "min": 0.01, "max": 0.20, "type": "float"},
    "rear_bumpstop_dn": {"file": "data/suspensions.ini", "section": "REAR", "key": "BUMPSTOP_DN", "label": "リア リバウンドストップ隙間", "unit": "m", "min": 0.01, "max": 0.20, "type": "float"},

    "front_sidewall_k": {"file": "data/tyres.ini", "section": "FRONT", "key": "SIDEWALL_K_MULT", "label": "フロント タイヤサイドウォール剛性比", "unit": "", "min": 0.1, "max": 10.0, "type": "float"},
    "rear_sidewall_k": {"file": "data/tyres.ini", "section": "REAR", "key": "SIDEWALL_K_MULT", "label": "リア タイヤサイドウォール剛性比", "unit": "", "min": 0.1, "max": 10.0, "type": "float"},
    "front_relaxation_length": {"file": "data/tyres.ini", "section": "FRONT", "key": "RELAXATION_LENGTH", "label": "フロント タイヤ緩和長", "unit": "m", "min": 0.01, "max": 2.0, "type": "float"},
    "rear_relaxation_length": {"file": "data/tyres.ini", "section": "REAR", "key": "RELAXATION_LENGTH", "label": "リア タイヤ緩和長", "unit": "m", "min": 0.01, "max": 2.0, "type": "float"},

    "wbcar_bottom_front_f": {"file": "data/suspensions.ini", "section": "FRONT", "key": "WBCAR_BOTTOM_FRONT", "label": "フロント ロアアーム前取付点 (X,Y,Z)", "unit": "m", "min": -10, "max": 10, "type": "vec3"},
    "wbcar_bottom_rear_f": {"file": "data/suspensions.ini", "section": "FRONT", "key": "WBCAR_BOTTOM_REAR", "label": "フロント ロアアーム後取付点 (X,Y,Z)", "unit": "m", "min": -10, "max": 10, "type": "vec3"},
    "wbtyre_bottom_f": {"file": "data/suspensions.ini", "section": "FRONT", "key": "WBTYRE_BOTTOM", "label": "フロント ロアボールジョイント (X,Y,Z)", "unit": "m", "min": -10, "max": 10, "type": "vec3"},
    "wbcar_top_front_f": {"file": "data/suspensions.ini", "section": "FRONT", "key": "WBCAR_TOP_FRONT", "label": "フロント アッパーアーム前取付点 (X,Y,Z)", "unit": "m", "min": -10, "max": 10, "type": "vec3"},
    "wbcar_top_rear_f": {"file": "data/suspensions.ini", "section": "FRONT", "key": "WBCAR_TOP_REAR", "label": "フロント アッパーアーム後取付点 (X,Y,Z)", "unit": "m", "min": -10, "max": 10, "type": "vec3"},
    "wbtyre_top_f": {"file": "data/suspensions.ini", "section": "FRONT", "key": "WBTYRE_TOP", "label": "フロント アッパーボールジョイント (X,Y,Z)", "unit": "m", "min": -10, "max": 10, "type": "vec3"},
    "wbcar_steer_f": {"file": "data/suspensions.ini", "section": "FRONT", "key": "WBCAR_STEER", "label": "フロント タイロッドシャシー側 (X,Y,Z)", "unit": "m", "min": -10, "max": 10, "type": "vec3"},
    "wbtyre_steer_f": {"file": "data/suspensions.ini", "section": "FRONT", "key": "WBTYRE_STEER", "label": "フロント タイロッドナックル側 (X,Y,Z)", "unit": "m", "min": -10, "max": 10, "type": "vec3"},

    "front_static_camber": {"file": "data/suspensions.ini", "section": "FRONT", "key": "STATIC_CAMBER", "label": "フロント 静的キャンバー角", "unit": "deg", "min": -10.0, "max": 5.0, "type": "float"},
    "rear_static_camber": {"file": "data/suspensions.ini", "section": "REAR", "key": "STATIC_CAMBER", "label": "リア 静的キャンバー角", "unit": "deg", "min": -10.0, "max": 5.0, "type": "float"},
    "front_toe_out": {"file": "data/suspensions.ini", "section": "FRONT", "key": "TOE_OUT", "label": "フロント トー角 (アウト+)", "unit": "deg", "min": -5.0, "max": 5.0, "type": "float"},
    "rear_toe_out": {"file": "data/suspensions.ini", "section": "REAR", "key": "TOE_OUT", "label": "リア トー角 (アウト+)", "unit": "deg", "min": -5.0, "max": 5.0, "type": "float"},

    "engine_limiter": {"file": "data/engine.ini", "section": "ENGINE_DATA", "key": "LIMITER", "label": "回転リミッター", "unit": "rpm", "min": 2000, "max": 20000, "type": "int"},
    "drivetrain_final": {"file": "data/drivetrain.ini", "section": "GEARS", "key": "FINAL", "label": "最終減速比 (ファイナル)", "unit": "", "min": 1.0, "max": 10.0, "type": "float"},

    "brake_max_torque": {"file": "data/brakes.ini", "section": "DATA", "key": "MAX_TORQUE", "label": "最大ブレーキトルク", "unit": "N·m", "min": 500, "max": 15000, "type": "int"},
    "brake_front_share": {"file": "data/brakes.ini", "section": "DATA", "key": "FRONT_SHARE", "label": "前輪ブレーキ配分比率", "unit": "", "min": 0.3, "max": 0.9, "type": "float"},
}

KEY_ALIASES = {
    ("data/suspensions.ini", "FRONT", "DAMP_FAST_BUMP_THRESHOLD"): ("DAMP_FAST_BUMPTHRESHOLD",),
    ("data/suspensions.ini", "REAR", "DAMP_FAST_BUMP_THRESHOLD"): ("DAMP_FAST_BUMPTHRESHOLD",),
}


def encode_preserving(text, encoding, original):
    if encoding == 'utf-8-sig' and not original.startswith(b'\xef\xbb\xbf'):
        encoding = 'utf-8'
    return text.encode(encoding)

def get_editable_parameters(car_report: dict[str, Any]) -> dict[str, Any]:
    sources = car_report.get("sources", [])
    snapshot_files = {item.get("file") for item in car_report.get("files", [])}
    results = {}
    fixed_targets = set()
    for param_id, defn in PARAM_DEFS.items():
        rel_file = defn["file"].replace("data/", "")
        target = (defn["file"], defn["section"], defn["key"])
        fixed_targets.add(target)
        src = next((s for s in sources if s.get("file") == rel_file), None)
        current_val = None
        actual_key = defn["key"]
        if src:
            sec = src.get("sections", {}).get(defn["section"], {})
            entries = sec.get(defn["key"], [])
            if not entries:
                for alias in KEY_ALIASES.get(target, ()):
                    entries = sec.get(alias, [])
                    if entries:
                        actual_key = alias
                        fixed_targets.add((defn["file"], defn["section"], alias))
                        break
            if len(entries) == 1:
                current_val = entries[0]["value"]
        results[param_id] = {
            **defn,
            "key": actual_key,
            "current_value": current_val,
            "category": describe_file(rel_file)["category"],
            "description": describe_key(actual_key),
        }

    for source in sources:
        filename = source.get("file", "")
        relative = "extension/ext_config.ini" if filename == 'ext_config.ini' else f"data/{filename}"
        if (
            not isinstance(filename, str)
            or Path(filename).name != filename
            or not filename.lower().endswith(".ini")
            or relative not in snapshot_files
        ):
            continue
        for section, keys in source.get("sections", {}).items():
            if not re.fullmatch(r"[A-Z0-9_]+", section):
                continue
            for key, entries in keys.items():
                target = (relative, section, key)
                if target in fixed_targets or not re.fullmatch(r"[A-Z0-9_]+", key) or len(entries) != 1:
                    continue
                param_id = "ini_" + hashlib.sha256(
                    f"{relative}\0{section}\0{key}".encode("utf-8")
                ).hexdigest()[:24]
                results[param_id] = {
                    "file": relative,
                    "section": section,
                    "key": key,
                    "label": f"{section} · {key}",
                    "unit": "",
                    "type": "float" if re.fullmatch(r'[+-]?(?:\d+\.?\d*|\.\d+)(?:[Ee][+-]?\d+)?', entries[0]['value']) else "text",
                    "min": -1e12,
                    "max": 1e12,
                    "current_value": entries[0]["value"],
                    "category": describe_file(filename)["category"],
                    "description": describe_key(key),
                }
    return results

def get_editable_luts(report, car=None):
    hashes = {item['file'].replace('\\', '/'): item for item in report['files']}
    results = []
    for curve in report.get('curves', []):
        relative = curve['id'].replace('\\', '/')
        if relative not in hashes:
            continue
        item = {**curve, 'file': relative, 'sha256': hashes[relative]['sha256']}
        if car:
            item['text'] = decode(read_bytes(Path(car['path']) / relative, Path(car['path'])))[0]
        results.append(item)
    return results


def preview_parameter_changes(car: dict[str, Any], report: dict[str, Any], new_values: dict[str, Any], luts=None) -> dict[str, Any]:
    car_root = Path(car["path"]).resolve()
    definitions = get_editable_parameters(report)

    # Group changes by target file
    file_changes: dict[str, list[tuple[str, str, str]]] = {}
    for param_id, new_val in new_values.items():
        if param_id not in definitions:
            raise ValueError(f"編集対象として認識されないパラメータです: {str(param_id)[:80]}")
        if new_val in (None, ""):
            continue
        defn = definitions[param_id]
        val_str = str(new_val).strip()
        try:
            if defn["type"] == "vec3":
                parts = [p.strip() for p in val_str.replace(";", "").replace(",", " ").split() if p.strip()]
                if len(parts) != 3:
                    raise ValueError("X, Y, Z の3つの数値を指定してください (例: 0.35, -0.10, 0.25)")
                v_nums = [float(p) for p in parts]
                for num in v_nums:
                    if not (-50.0 <= num <= 50.0):
                        raise ValueError("座標値は -50〜+50m の範囲で指定してください")
                val_str = f"{v_nums[0]:.4f}, {v_nums[1]:.4f}, {v_nums[2]:.4f}"
            elif defn["type"] == "text":
                if not isinstance(new_val, str):
                    raise ValueError("文字列として入力してください")
                if any(char in val_str for char in ("\r", "\n", "\0")) or len(val_str) > 4096:
                    raise ValueError("値に改行または4,096文字を超える内容は入力できません")
            else:
                val_num = float(val_str)
                if not math.isfinite(val_num) or not (defn["min"] <= val_num <= defn["max"]):
                    raise ValueError(f"{defn['label']} の値は {defn['min']}〜{defn['max']} の範囲で指定してください")
                if defn["type"] == "int":
                    val_str = str(int(round(val_num)))
                else:
                    val_str = format(val_num, '.12g')
        except ValueError as exc:
            raise ValueError(f"{defn['label']} の値が不正です: {exc}") from None

        file_changes.setdefault(defn["file"], []).append((defn["section"], defn["key"], val_str))

    patches = []
    buffers = {}
    source_hashes = {}
    for rel_path, changes in file_changes.items():
        full_path = car_root / rel_path
        if not full_path.is_file():
            raise ValueError(f"編集対象ファイルが見つかりません: {rel_path}")
        raw_bytes = read_bytes(full_path, car_root)
        expected = next((f.get('sha256') for f in report['files'] if f['file'].replace('\\', '/') == rel_path), None)
        if expected and hashlib.sha256(raw_bytes).hexdigest() != expected:
            raise ValueError('読込後にファイルが変わりました。再読込してください')
        before_text, enc = decode(raw_bytes)
        after_text = patch_ini(before_text, changes)
        if before_text != after_text:
            diff = "".join(difflib.unified_diff(
                before_text.splitlines(True),
                after_text.splitlines(True),
                fromfile=f"元/{rel_path}",
                tofile=f"変更後/{rel_path}"
            ))
            patches.append({"file": rel_path, "diff": diff})
            buffers[rel_path] = encode_preserving(after_text, enc, raw_bytes)
            source_hashes[rel_path] = hashlib.sha256(raw_bytes).hexdigest()
            if sum(len(data) for data in buffers.values()) > 32 * 1024 * 1024:
                raise ValueError("編集プレビューの合計サイズが32 MiBを超えています")

    definitions_lut = {item['file']: item for item in get_editable_luts(report)}
    if luts is not None and not isinstance(luts, dict):
        raise ValueError('LUT編集データの形式が不正です')
    for relative, text in (luts or {}).items():
        if relative not in definitions_lut or not isinstance(text, str) or len(text) > 1024 * 1024:
            raise ValueError('読込済みの2列LUTだけを編集できます（上限1 MiB）')
        points, issues = lut_points(text)
        if issues or len(points) < 2:
            raise ValueError(f'{relative}: 昇順で重複のない有限数値を2点以上入力してください。' + ' / '.join(issues[:3]))
        before = read_bytes(car_root / relative, car_root)
        if hashlib.sha256(before).hexdigest() != definitions_lut[relative]['sha256']:
            raise ValueError('LUTが読込後に変更されました。再読込してください')
        original, encoding = decode(before)
        if '\r\n' in original:
            text = text.replace('\r\n', '\n').replace('\n', '\r\n')
        if original != text:
            buffers[relative] = encode_preserving(text, encoding, before)
            source_hashes[relative] = hashlib.sha256(before).hexdigest()
            patches.append({'file': relative, 'diff': ''.join(difflib.unified_diff(original.splitlines(True), text.splitlines(True), fromfile='元/'+relative, tofile='変更後/'+relative))})
    if sum(map(len, buffers.values())) > 32 * 1024 * 1024:
        raise ValueError('編集プレビューの上限32 MiBを超えています')
    if not patches:
        raise ValueError("変更が指定されていないか、現在の値と同じです")

    return {
        "patches": patches,
        "buffers": buffers,
        "source_hashes": source_hashes,
        "car_path": str(car_root)
    }

def commit_parameter_changes(preview_result: dict[str, Any], backup_root=None) -> dict[str, Any]:
    car_root = Path(preview_result["car_path"]).resolve()
    buffers = preview_result["buffers"]
    source_hashes = preview_result.get("source_hashes", {})
    if not isinstance(buffers, dict) or not buffers or set(buffers) != set(source_hashes):
        raise ValueError("変更プレビューが不正です。差分を作り直してください")
    targets = {}
    for rel_path, data in buffers.items():
        target = car_root / rel_path
        if not target.resolve().is_relative_to(car_root) or not isinstance(data, bytes):
            raise ValueError("車両フォルダー外または不正な変更データです")
        raw = read_bytes(target, car_root)
        if hashlib.sha256(raw).hexdigest() != source_hashes[rel_path]:
            raise ValueError("プレビュー後に元データが変わりました。差分を作り直してください")
        targets[rel_path] = target

    # Back up every original before replacing any target. Unique folders never overwrite past backups.
    parent = Path(backup_root) if backup_root else car_root / 'physics_studio_backups'
    if parent.is_symlink() or parent.resolve() != parent.absolute():
        raise ValueError('バックアップ先にリンクは使えません')
    parent.mkdir(parents=True, exist_ok=True)
    backup = parent / (datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ_') + uuid4().hex[:10])
    backup.mkdir()
    originals, staged, written = {}, {}, []
    try:
        for rel_path, target in targets.items():
            original = read_bytes(target, car_root)
            if hashlib.sha256(original).hexdigest() != source_hashes[rel_path]:
                raise ValueError('元ファイルが変更されました。反映を中止します')
            originals[rel_path] = original
            saved = backup / rel_path
            saved.parent.mkdir(parents=True, exist_ok=True)
            saved.write_bytes(original)
            temp = target.with_name(target.name + '.studio-' + uuid4().hex + '.tmp')
            with temp.open('xb') as stream:
                stream.write(buffers[rel_path]); stream.flush(); os.fsync(stream.fileno())
            staged[rel_path] = temp
        manifest = {'car_path': str(car_root), 'original_hashes': source_hashes,
                    'result_hashes': {k: hashlib.sha256(v).hexdigest() for k, v in buffers.items()},
                    'patches': preview_result['patches'], 'status': 'prepared'}
        manifest_path = backup / 'manifest.json'
        manifest_path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding='utf-8')
        for rel_path, target in targets.items():
            if hashlib.sha256(read_bytes(target, car_root)).hexdigest() != source_hashes[rel_path]:
                raise ValueError('反映直前にファイルが変更されました')
            os.replace(staged[rel_path], target)
            written.append(rel_path)
            if read_bytes(target, car_root) != buffers[rel_path]:
                raise OSError('保存後の照合に失敗しました')
        manifest['status'] = 'applied'
        manifest_path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding='utf-8')
    except Exception as exc:
        failures = []
        for rel_path in reversed(written):
            try:
                target = targets[rel_path]
                temp = target.with_name(target.name + '.rollback-' + uuid4().hex + '.tmp')
                temp.write_bytes(originals[rel_path]); os.replace(temp, target)
            except OSError:
                failures.append(rel_path)
        raise ValueError(f'反映を中止しました。バックアップ: {backup}。' + (f'復元に失敗: {failures}' if failures else '変更済みファイルは元に戻しました。') + f' 原因: {exc}') from exc
    finally:
        for temp in staged.values():
            temp.unlink(missing_ok=True)
    return {
        "success": True,
        "written_files": written,
        "backup_path": str(backup),
        "message": f"{len(written)} 件の設定・LUTを反映し、保存後の一致を確認しました。次の走行セッションから確認してください。"
    }
