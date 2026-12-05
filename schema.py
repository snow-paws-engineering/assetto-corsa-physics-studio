"""Human-readable, deliberately conservative descriptions for AC configuration."""
CATEGORIES = {
    "general": {"title": "ジェネラル", "description": "車重・重心に関わる基礎値、慣性、表示・接触形状。"},
    "tyres": {"title": "タイヤ", "description": "前後・コンパウンド別のグリップ、荷重依存、寸法、温度と摩耗。"},
    "suspension": {"title": "サスペンション", "description": "形式と取付位置、ばね・ダンパー・スタビライザー。"},
    "powertrain": {"title": "パワートレイン", "description": "エンジン・ギア・駆動方式、電動補助と回生に関わる設定。"},
    "aero": {"title": "空力", "description": "翼・車体の揚力と抗力、迎角・地上高との関係。"},
    "controls": {"title": "ブレーキ・制御", "description": "制動配分、ABS・TCS等の装備と制御設定。"},
    "other": {"title": "その他・未分類", "description": "解釈辞書に未登録の設定や、複数カテゴリにまたがる拡張設定。"},
}
FILES = {
    "car.ini": ("general", "車両の基本情報", "拡張物理の宣言、車重、慣性ボックス、表示位置等を設定します。慣性ボックスの数値は慣性モーメントそのものではありません。"),
    "colliders.ini": ("general", "車体の接触形状", "車体が地面等と接触するときの形状と位置。外観の3D形状とは別です。"),
    "setup.ini": ("general", "セットアップ項目", "車両セットアップ画面に出す調整項目や範囲。実際の走行時選択値は別途確認が必要です。"),
    "tyres.ini": ("tyres", "タイヤの物理設定", "前後・コンパウンドごとの寸法、グリップ係数、荷重感度、熱・摩耗LUTとCSP拡張キー。基本モデル版と熱モデル版は別に扱います。"),
    "suspensions.ini": ("suspension", "サスペンション", "DWB・STRUT・AXLE等の形式、幾何、ばね、ダンパーを定義します。座標は基準と符号の確認が必要です。"),
    "engine.ini": ("powertrain", "エンジン", "トルクLUT、回転数制限、ターボや応答に関する設定。LUTの名前だけで出力単位を判断せず、参照キーを確認します。"),
    "drivetrain.ini": ("powertrain", "駆動系", "駆動方式、変速比、最終減速比、クラッチやデファレンシャル。"),
    "ers.ini": ("powertrain", "ERS", "電動補助・回生に関する車種固有の設定。ファイルがあるだけで汎用HEV/PHEV機構に対応するとは限りません。"),
    "kers.ini": ("powertrain", "KERS", "運動エネルギー回収・放出に関わる設定とトルク曲線。"),
    "aero.ini": ("aero", "空力要素", "WINGセクションごとの車体・翼、迎角や地上高に対応するCL/CDのLUT。車両全体の揚抗力は姿勢等にも依存します。"),
    "brakes.ini": ("controls", "ブレーキ", "最大制動トルク、前後配分、ハンドブレーキ等の制動設定。"),
    "electronics.ini": ("controls", "電子制御", "ABS・TCS等の搭載・作動と、参照する制御LUT。走行中の介入は未確認です。"),
    "ext_config.ini": ("other", "CSP拡張設定", "描画・車両拡張等が混在します。includeと上書き優先順位はこの版では未解決です。"),
}
KEYS = {
    "VERSION": "このセクションの形式・モデル版。別ファイルのVERSIONとは意味が異なります。",
    "REQUIRED_VERSION": "車両が要求するCSPの数値ビルドID。",
    "TOTALMASS": "車両質量の設定値。燃料や追加質量を含む実走行状態とは区別します。",
    "INERTIA": "慣性ボックスの3辺。単位m。kg·m²の慣性モーメントではありません。",
    "GRAPHICS_OFFSET": "見た目のモデルの位置補正。物理重心そのものではありません。",
    "CG_LOCATION": "前後重量配分に関係する重心位置の設定。比率値。",
    "WHEELBASE": "ホイールベース。単位m。",
    "TYPE": "このセクションの構造形式。駆動方式やサスペンション形式等。",
    "WIDTH": "タイヤでは幅、その他の設定では対象物の幅。適用モデルに注意。",
    "RADIUS": "無荷重時のタイヤ半径。単位m。",
    "RIM_RADIUS": "タイヤ設定のリム半径。単位m。",
    "RATE": "タイヤの垂直ばね定数。単位N/m。",
    "DAMP": "タイヤの粘性減衰係数。単位N·s/m。",
    "FZ0": "荷重依存係数の基準となる垂直荷重。単位N。",
    "DY_REF": "基準荷重での横方向グリップ係数。温度等の影響を含む実効μとは区別。",
    "DX_REF": "基準荷重での縦方向グリップ係数。温度等の影響を含む実効μとは区別。",
    "LS_EXPY": "横方向の荷重感度に関わる指数。",
    "LS_EXPX": "縦方向の荷重感度に関わる指数。",
    "FRICTION_LIMIT_ANGLE": "横グリップの限界角に関わる設定。近似画面ではピーク角の仮定として使用。",
    "FALLOFF_LEVEL": "限界を超えたときのグリップ低下に関わる係数。",
    "FALLOFF_SPEED": "限界後のグリップ低下の進み方に関わる係数。",
    "RELAXATION_LENGTH": "タイヤの過渡応答に関わる緩和長。単位m。",
    "PERFORMANCE_CURVE": "タイヤでは温度に応じたグリップ倍率LUT。",
    "WEAR_CURVE": "摩耗指標に応じたグリップ倍率LUT。横軸の意味はモデルに依存。",
    "POWER_CURVE": "エンジンのトルクLUTへの参照。名前にpowerがあっても出力軸を馬力と解釈しません。",
    "TORQUE_CURVE": "トルク曲線LUTへの参照。",
    "LUT_AOA_CL": "迎角と揚力係数CLの関係。",
    "LUT_AOA_CD": "迎角と抗力係数CDの関係。",
    "LUT_GH_CL": "地上高による揚力側の補正LUT。",
    "LUT_GH_CD": "地上高による抗力側の補正LUT。",
    "CL_GAIN": "この空力要素の揚力側ゲイン。",
    "CD_GAIN": "この空力要素の抗力側ゲイン。",
    "SPRING_RATE": "サスペンションのばね定数。単位N/m。取付比の影響に注意。",
    "DAMP_BUMP": "ダンパー圧縮側の減衰設定。",
    "DAMP_REBOUND": "ダンパー伸び側の減衰設定。",
    "STATIC_CAMBER": "静止時のキャンバー角設定。単位deg（通常ネガティブが負値）。",
    "TOE_OUT": "静止時のトー角設定。単位deg（トーアウトが正、トーインが負）。",
    "TRACK": "サスペンションのトレッド幅。単位m。",
    "BASEY": "車高基準となるハブ/シャシー相対垂直高さ。単位m。",
    "ROD_LENGTH": "プッシュロッドまたはサスペンションロッド長調整。単位m。",
    "HUB_MASS": "ハブ・ブレーキ・アップライト等のバネ下質量。単位kg。",
    "WBCAR_BOTTOM_FRONT": "ロアアーム前側シャシー取付点 (x, y, z)。",
    "WBCAR_BOTTOM_REAR": "ロアアーム後側シャシー取付点 (x, y, z)。",
    "WBTYRE_BOTTOM": "ロアアームナックル側ボールジョイント (x, y, z)。",
    "WBCAR_TOP_FRONT": "アッパーアーム前側シャシー取付点 (x, y, z)。",
    "WBCAR_TOP_REAR": "アッパーアーム後側シャシー取付点 (x, y, z)。",
    "WBTYRE_TOP": "アッパーアームナックル側ボールジョイント (x, y, z)。",
    "STRUT_CAR": "ストラットのアッパーマウント シャシー側取付点 (x, y, z)。",
    "STRUT_TYRE": "ストラットとナックルの結合点 (x, y, z)。",
    "WBCAR_STEER": "ステアリングタイロッド シャシー側取付点 (x, y, z)。",
    "WBTYRE_STEER": "ステアリングタイロッド ナックル側取付点 (x, y, z)。",
    "COUNT": "このセクションで定義する要素数。GEARSでは前進ギア数。",
    "FINAL": "最終減速比。",
    "LIMITER": "エンジンの回転リミット。単位rpm。",
    "MAX_TORQUE": "ブレーキ等、そのセクションの最大トルク設定。",
    "FRONT_SHARE": "前輪側のブレーキ配分比率。",
    "LATERAL_RAYS": "接地判定の横方向追加レイ数。片側あたり。0は中央1本。",
    "LONGITUDINAL_RAYS": "接地判定の前後方向追加レイ数。片側あたり。",
    "MAX_RAY_ANGLE": "接地判定レイの角度範囲。片側あたりの度数。",
    "SMOOTH_LOAD_SENS": "荷重感度LUTの補間方法に関わるCSP設定。",
}


def describe_file(filename):
    category, title, description = FILES.get(filename.lower(), ("other", "未登録の設定ファイル", "説明辞書に未登録です。原文と参照LUTを確認してください。"))
    return {"category": category, "title": title, "description": description}


def describe_key(key):
    if key in KEYS:
        return KEYS[key]
    if key.startswith("GEAR_"):
        return "この段の変速比。"
    return "説明未登録。原文を保持しています。"


def curve_axes(filename, key):
    if filename == "tyres.ini":
        if key in ("PERFORMANCE_CURVE", "FALLOFF_LEVEL_CURVE", "FALLOFF_SPEED_CURVE"):
            return "温度 (°C)", {"PERFORMANCE_CURVE": "グリップ倍率", "FALLOFF_LEVEL_CURVE": "限界後係数", "FALLOFF_SPEED_CURVE": "低下係数"}[key]
        if key == "WEAR_CURVE":
            return "摩耗指標（モデルに依存）", "グリップ倍率"
        if key == "CAMBER_SPRING_MULT":
            return "キャンバー (deg)", "ばね定数の倍率"
    if filename in ("engine.ini", "ers.ini", "kers.ini") and key in ("POWER_CURVE", "TORQUE_CURVE"):
        return "回転数 (rpm)", "トルク (N·m)"
    if filename == "aero.ini":
        return {"LUT_AOA_CL": ("迎角 (deg)", "揚力係数 CL"), "LUT_AOA_CD": ("迎角 (deg)", "抗力係数 CD"),
                "LUT_GH_CL": ("地上高 (m)", "揚力補正"), "LUT_GH_CD": ("地上高 (m)", "抗力補正")}.get(key, ("入力値（単位未確定）", "出力値（単位未確定）"))
    return "入力値（単位未確定）", "出力値（単位未確定）"
