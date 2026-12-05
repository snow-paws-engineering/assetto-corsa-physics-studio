"""Read-only Assetto Corsa data inspection. No game code is loaded or executed."""
from __future__ import annotations

import hashlib
import json
import math
import re
from pathlib import Path
from schema import CATEGORIES, describe_file, describe_key, curve_axes

MAX_FILE = 4 * 1024 * 1024
MAX_CARS = 5000
MAX_LUT_POINTS = 20000


def read_bytes(path: Path, boundary: Path) -> bytes:
    if not path.resolve().is_relative_to(boundary.resolve()):
        raise ValueError("車両フォルダー外の参照は読み取りません")
    if path.stat().st_size > MAX_FILE:
        raise ValueError("ファイルが読込上限4 MiBを超えています")
    with path.open("rb") as stream:
        data = stream.read(MAX_FILE + 1)
    if len(data) > MAX_FILE:
        raise ValueError("ファイルが読込上限4 MiBを超えています")
    return data


def decode(data: bytes) -> tuple[str, str]:
    encodings = ["utf-16"] if data.startswith((b"\xff\xfe", b"\xfe\xff")) else ["utf-8-sig", "cp932", "cp1252"]
    for encoding in encodings:
        try:
            return data.decode(encoding), encoding
        except UnicodeError:
            pass
    raise ValueError("文字コードを解釈できません")


class Ini:
    def __init__(self, text: str):
        self.sections: dict[str, dict[str, list[dict]]] = {}
        self.issues: list[str] = []
        section = None
        for number, raw in enumerate(text.splitlines(), 1):
            line = raw.strip()
            if not line or line.startswith((";", "#", "//")):
                continue
            # Physics INI comments; CSP INIpp expressions are retained as raw values.
            line = line.split(";", 1)[0].strip()
            if line.startswith("[") and line.endswith("]"):
                section = line[1:-1].strip().upper()
                if not section:
                    self.issues.append(f"{number}行: 空のセクション")
                    section = None
                else:
                    if section in self.sections:
                        self.issues.append(f"{number}行: セクション [{section}] が重複")
                    self.sections.setdefault(section, {})
            elif "=" in line and section:
                key, value = line.split("=", 1)
                key = key.strip().upper()
                if not key:
                    self.issues.append(f"{number}行: 空のキー")
                    continue
                entries = self.sections[section].setdefault(key, [])
                entries.append({"value": value.strip(), "line": number})
                if len(entries) > 1:
                    self.issues.append(f"{number}行: [{section}] {key} が重複。有効値は未確定")
            else:
                self.issues.append(f"{number}行: 解釈できない行")

    def entry(self, section: str, key: str) -> dict | None:
        values = self.sections.get(section.upper(), {}).get(key.upper(), [])
        return values[0] if len(values) == 1 else None

    def get(self, section: str, key: str) -> str | None:
        entry = self.entry(section, key)
        return entry["value"] if entry else None


def integer(value: str | None) -> int | None:
    if value and re.fullmatch(r"\d{1,10}", value):
        return int(value)
    return None


def lut_points(text: str) -> tuple[list, list]:
    points, issues = [], []
    for number, raw in enumerate(text.splitlines(), 1):
        line = raw.split(";", 1)[0].split("//", 1)[0].strip()
        if not line or line.startswith("#"):
            continue
        try:
            columns = line.split("|")
            if len(columns) != 2:
                raise ValueError()
            x, y = map(float, columns)
            if not (math.isfinite(x) and math.isfinite(y)):
                raise ValueError()
            if len(points) >= MAX_LUT_POINTS:
                issues.append("点数が上限20,000を超えたため読込を停止")
                break
            points.append([x, y])
        except ValueError:
            if len(issues) < 30:
                issues.append(f"{number}行: 数値2列のLUTとして解釈できません")
    if any(points[i][0] >= points[i + 1][0] for i in range(len(points) - 1)):
        issues.append("X軸の重複または非昇順があります。点列は原文順で表示")
    if not points:
        issues.append("有効な点がありません")
    return points, issues


def catalog(folder: str) -> tuple[Path, list[dict]]:
    path = Path(folder).expanduser().resolve()
    if not path.is_dir():
        raise ValueError("指定したフォルダーがありません")
    if (path / "content" / "cars").is_dir():
        root, candidates = path / "content" / "cars", None
    elif (path / "data").is_dir() or (path / "data.acd").is_file():
        root, candidates = path, [path]
    else:
        root, candidates = path, None
    root = root.resolve()
    cars = []
    if candidates is None:
        candidates = []
        for child in root.iterdir():
            if child.is_symlink() or not child.is_dir() or not child.resolve().is_relative_to(root):
                continue
            if (child / "data").is_dir() or (child / "data.acd").is_file():
                candidates.append(child)
                if len(candidates) > MAX_CARS:
                    raise ValueError("車両数が上限5,000を超えています。対象を絞ってください")
    for child in candidates:
        name, brand, ui_issue = child.name, "", None
        try:
            ui_path = child / "ui" / "ui_car.json"
            if ui_path.is_file():
                value = json.loads(decode(read_bytes(ui_path, child))[0])
                if not isinstance(value, dict):
                    raise ValueError("UI JSONの形式が不正です")
                name = str(value.get("name") or child.name)[:200]
                brand = str(value.get("brand") or "")[:100]
        except (OSError, ValueError, UnicodeError) as exc:
            ui_issue = str(exc)
        cars.append({"id": child.name, "name": name, "brand": brand,
                     "path": str(child), "unpacked": (child / "data").is_dir(),
                     "packed": (child / "data.acd").is_file(), "ui_issue": ui_issue})
    if not cars:
        raise ValueError("車両が見つかりません。AC本体、content/cars、または車両フォルダーを選択してください")
    return root, sorted(cars, key=lambda car: car["name"].casefold())


TYRE_KEYS = ["NAME", "SHORT_NAME", "WIDTH", "RADIUS", "RIM_RADIUS", "RATE", "DAMP", "PRESSURE_STATIC",
             "PRESSURE_IDEAL", "FZ0", "DX_REF", "DY_REF", "LS_EXPX", "LS_EXPY", "RELAXATION_LENGTH",
             "FRICTION_LIMIT_ANGLE", "FALLOFF_LEVEL", "FALLOFF_SPEED", "SIDEWALL_K_MULT", "SIDEWALL_K_MULT_X"]
FEATURE_KEYS = ["LATERAL_RAYS", "LONGITUDINAL_RAYS", "MAX_RAY_ANGLE", "SMOOTH_LOAD_SENS",
                "PRACTICAL_TEMP_RATIO", "USE_RELAX_LENGTH_ON_FORCE", "SIDEWALL_LOSS_FACTOR_Z",
                "SIDEWALL_K_MULT", "SIDEWALL_K_MULT_X", "ROLLING_RADIUS_MULT", "FALLOFF_LEVEL_CURVE",
                "FALLOFF_SPEED_CURVE", "CAMBER_SPRING_MULT"]


def inspect_car(car: dict, csp_id: int | None = None) -> dict:
    root = Path(car["path"]).resolve()
    documents, snapshots, diagnostics, curves = {}, [], [], []

    def diagnostic(code, level, message, source="", line=None):
        diagnostics.append({"code": code, "level": level, "message": message, "source": source, "line": line})

    def load(relative: str) -> str | None:
        path = root / relative
        if not path.is_file():
            return None
        try:
            data = read_bytes(path, root)
            text, encoding = decode(data)
            snapshots.append({"file": relative, "sha256": hashlib.sha256(data).hexdigest(), "bytes": len(data), "encoding": encoding})
            return text
        except (OSError, ValueError) as exc:
            diagnostic("READ-001", "error", str(exc), relative)
            return None

    names = ["car.ini", "tyres.ini", "engine.ini", "drivetrain.ini", "brakes.ini", "electronics.ini", "ers.ini", "kers.ini", "suspensions.ini", "aero.ini"]
    data_dir = root / "data"
    if data_dir.is_dir() and data_dir.resolve().is_relative_to(root):
        extras = sorted(p.name for p in data_dir.glob("*.ini") if p.name not in names)
        names += extras[:100]
        if len(extras) > 100:
            diagnostic("INI-002", "warning", "追加INIが100件を超えたため、それ以降は未解析です")
    for name in names:
        relative = "data/" + name
        text = load(relative)
        if text is not None:
            ini = documents[name] = Ini(text)
            for issue in ini.issues[:30]:
                diagnostic("INI-001", "warning", issue, relative)
    # Inspect CSP config as an additional source only; do not infer override precedence.
    extension = load("extension/ext_config.ini")
    if extension is not None:
        documents["ext_config.ini"] = Ini(extension)
        diagnostic("CONFIG-001", "info", "拡張設定を検出。有効値の上書き・include解決はこの版では未対応です", "extension/ext_config.ini")

    packed, unpacked = (root / "data.acd").is_file(), (root / "data").is_dir()
    if packed:
        diagnostic("ACD-001", "warning", "data.acdを検出。この版では展開・復号しません。ACD内部は未診断です", "data.acd")
    if packed and unpacked:
        diagnostic("DATA-001", "warning", "dataとdata.acdが共存。画面はdataの解析結果で、ゲームで使われる有効値は未確定です")
    if car.get("ui_issue"):
        diagnostic("UI-001", "warning", car["ui_issue"], "ui/ui_car.json")
    for filename in ["car.ini", "tyres.ini"]:
        if filename not in documents:
            diagnostic("DATA-002", "warning", f"{filename}を読めないため、このファイルに依存する診断は不明です", "data/" + filename)

    cini = documents.get("car.ini", Ini(""))
    version = cini.get("HEADER", "VERSION")
    if version is None:
        declaration = "不明"
    elif re.fullmatch(r"extended-[12]|extendedV2-[12]", version, re.I):
        declaration = "明示あり"
    elif re.fullmatch(r"\d+", version):
        declaration = "明示なし"
    else:
        declaration = "不明"
        diagnostic("EP-001", "warning", "既知のVERSION形式ではありません。原文を保持します", "data/car.ini")
    required_raw = cini.get("_EXTENSION", "REQUIRED_VERSION")
    required = integer(required_raw)
    if required_raw is not None and required is None:
        diagnostic("EP-002", "warning", "REQUIRED_VERSIONを整数IDとして読めません", "data/car.ini")
    if csp_id is None:
        environment = "未確認"
    elif required is not None and csp_id < required:
        environment = "必要ID未満"
        diagnostic("ENV-002", "error", f"入力CSP ID {csp_id} は必要ID {required} 未満です", "data/car.ini")
    elif required is not None:
        environment = "必要ID以上（機能別未確認）"
    else:
        environment = "必要IDの指定なし"
    diagnostic("ENV-001", "info", "CSP IDは手入力情報です。CSPの稼働、機能別対応、走行中の動作は確認していません")
    if declaration == "明示なし":
        diagnostic("EP-003", "info", "車両データに既知の拡張宣言はありません。実行環境での効果の有無は断定しません", "data/car.ini")

    script = root / "data" / "script.lua"
    if script.is_file():
        load("data/script.lua")
        diagnostic("SCRIPT-001", "info", "物理スクリプトを検出。内容は実行せず、既存制御との適合は未確認です", "data/script.lua")

    refs_seen = set()
    curve_files = {}
    for filename, ini in documents.items():
        prefix = "extension/" if filename == "ext_config.ini" else "data/"
        for section, keys in ini.sections.items():
            for key, entries in keys.items():
                for entry in entries:
                    value = entry["value"]
                    if key.startswith("INCLUDE") or section.startswith("INCLUDE"):
                        diagnostic("INCLUDE-001", "warning", "includeは未解決です。静的な有効値は確定できません", prefix + filename, entry["line"])
                    # Only standalone references. INIpp expressions and inline LUTs are never evaluated.
                    if not re.search(r"\.(?:lut|2dlut)$", value, re.I):
                        continue
                    ref_key = (prefix, value)
                    reference = {"source": prefix + filename, "section": section, "key": key,
                                 "line": entry["line"], "category": describe_file(filename)["category"],
                                 "description": describe_key(key), "ambiguous": len(entries) != 1}
                    reference["x_label"], reference["y_label"] = curve_axes(filename, key)
                    if ref_key in refs_seen:
                        if ref_key in curve_files:
                            curve_files[ref_key]["references"].append(reference)
                        continue
                    refs_seen.add(ref_key)
                    if len(refs_seen) > 150:
                        diagnostic("REF-002", "warning", "参照が150件を超えたため、それ以降は未解析です")
                        break
                    ref = Path(prefix) / value.replace("\\", "/")
                    if Path(value).is_absolute() or re.search(r"[:<>|?*]", value) or ".." in ref.parts:
                        diagnostic("REF-001", "error", f"車両内の安全な参照として読めません: {value[:180]}", prefix + filename, entry["line"])
                        continue
                    if not (root / ref).is_file():
                        diagnostic("REF-001", "error", f"参照先がありません: {value[:180]}", prefix + filename, entry["line"])
                        continue
                    curve_text = load(str(ref))
                    if curve_text is None:
                        continue
                    if value.lower().endswith(".2dlut"):
                        diagnostic("LUT-002", "warning", "2D LUTを検出。ファイルの取得とハッシュのみ対応し、グラフ化は未対応です", str(ref))
                        continue
                    points, issues = lut_points(curve_text)
                    for issue in issues:
                        diagnostic("LUT-001", "warning", issue, str(ref))
                    x_label, y_label = "入力値（単位未確定）", "出力値（単位未確定）"
                    if key == "PERFORMANCE_CURVE" and filename == "tyres.ini":
                        x_label, y_label = "温度 (°C)", "グリップ倍率"
                    elif key == "WEAR_CURVE" and filename == "tyres.ini":
                        x_label, y_label = "摩耗指標（車両モデルに依存）", "グリップ倍率"
                    elif key in ("POWER_CURVE", "TORQUE_CURVE") and filename in ("engine.ini", "ers.ini", "kers.ini"):
                        x_label, y_label = "回転数 (rpm)", "トルク (N·m)"
                    x_label, y_label = curve_axes(filename, key)
                    curve = {"id": str(ref), "name": value, "source": prefix + filename,
                                   "section": section, "key": key, "line": entry["line"], "points": points,
                                   "issues": issues, "x_label": x_label, "y_label": y_label,
                                   "references": [reference]}
                    curves.append(curve)
                    curve_files[ref_key] = curve

    tyres = documents.get("tyres.ini", Ini(""))
    ids = sorted({int(match[1] or 0) for section in tyres.sections
                  if (match := re.fullmatch(r"(?:FRONT|REAR)(?:_(\d+))?", section))})
    compounds, features = [], []
    for compound_id in ids:
        # AC's base set is FRONT/REAR, additional sets normally start at _1.
        suffix = "" if compound_id == 0 else f"_{compound_id}"
        front, rear = "FRONT" + suffix, "REAR" + suffix
        for name in (front, rear):
            if name not in tyres.sections:
                diagnostic("TYRE-001", "warning", f"[{name}]がありません", "data/tyres.ini")
        name = tyres.get(front, "NAME") or tyres.get(rear, "NAME") or f"Compound {compound_id}"
        compounds.append({"id": compound_id, "name": name, "front_section": front, "rear_section": rear,
                          "front": {key: tyres.get(front, key) for key in TYRE_KEYS},
                          "rear": {key: tyres.get(rear, key) for key in TYRE_KEYS}})
    if ids and any(value != index for index, value in enumerate(ids)):
        diagnostic("TYRE-003", "warning", "コンパウンド番号に欠番があります。原文番号を保持します", "data/tyres.ini")
    if "FRONT_0" in tyres.sections or "REAR_0" in tyres.sections:
        diagnostic("TYRE-004", "warning", "_0付きセクションを検出。基本セットとの対応が未確定です", "data/tyres.ini")
    for section, keys in tyres.sections.items():
        for key in FEATURE_KEYS:
            entry = tyres.entry(section, key)
            if entry:
                features.append({"section": section, "key": key, **entry})
    thermal = tyres.get("THERMAL_MODEL", "VERSION")
    if thermal == "4":
        diagnostic("TYRE-005", "warning", "熱モデルV4指定。実験的機能のため、対象CSP版と対応項目の確認が必要です", "data/tyres.ini")
    if any(k.startswith("THERMAL_") for k in tyres.sections) and thermal is None:
        thermal = "明示なし（旧形式の熱設定あり）"

    engine = documents.get("engine.ini", Ini(""))
    drive = documents.get("drivetrain.ini", Ini(""))
    vehicle = {"mass": cini.get("BASIC", "TOTALMASS"), "inertia": cini.get("BASIC", "INERTIA"),
               "drive": drive.get("TRACTION", "TYPE"), "gears": drive.get("GEARS", "COUNT"),
               "limiter": engine.get("ENGINE_DATA", "LIMITER"),
               "electric": [name for name in ["ers.ini", "kers.ini"] if name in documents]}
    sources = [{"file": filename, "sections": ini.sections, **describe_file(filename),
                "key_descriptions": {key: describe_key(key) for keys in ini.sections.values() for key in keys}}
               for filename, ini in documents.items()]
    return {"car": car, "scope": "dataフォルダーの静的解析", "declaration": declaration,
            "version": version, "required_id": required_raw, "csp_id": csp_id,
            "environment": environment, "runtime": "未実施", "tyre_version": tyres.get("HEADER", "VERSION"),
            "thermal_version": thermal, "compounds": compounds, "features": features,
            "curves": curves, "diagnostics": diagnostics, "files": snapshots, "vehicle": vehicle,
            "sources": sources, "categories": CATEGORIES}
