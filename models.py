"""Explicit illustrative pure-slip model, NOT an AC/CSP tyre implementation."""
import math


def bounded(value, name, low, high):
    try:
        value = float(value)
    except (TypeError, ValueError):
        raise ValueError(f"{name}は数値で指定してください") from None
    if not math.isfinite(value) or not low <= value <= high:
        raise ValueError(f"{name}は{low}〜{high}の範囲で指定してください")
    return value


def shape(slip, peak, level, speed):
    q = abs(slip) / peak
    force = math.sin(q * math.pi / 2) if q <= 1 else level + (1 - level) * math.exp(-speed * (q - 1))
    return math.copysign(force, slip)


def tyre_preview(report, compound_id, load, peak_ratio):
    load = bounded(load, "垂直荷重", 100, 50000)
    peak_ratio = bounded(peak_ratio, "縦方向ピークスリップ率", .005, .5)
    compound = next((c for c in report["compounds"] if c["id"] == compound_id), None)
    if not compound:
        raise ValueError("コンパウンドを選び直してください")
    series = {key: [] for key in ("fy", "muy", "fx", "mux", "load_y", "load_x")}
    unavailable, assumptions, parameters = [], [], []
    for side, label in [("front", "前輪"), ("rear", "後輪")]:
        raw = compound[side]
        for direction, ref_key, exp_key in [("y", "DY_REF", "LS_EXPY"), ("x", "DX_REF", "LS_EXPX")]:
            try:
                fz0 = bounded(raw.get("FZ0"), "FZ0", 1, 100000)
                mu_ref = bounded(raw.get(ref_key), ref_key, .001, 10)
                exponent = bounded(raw.get(exp_key), exp_key, .01, 2)
                angle = bounded(raw.get("FRICTION_LIMIT_ANGLE"), "FRICTION_LIMIT_ANGLE", .1, 45) if direction == "y" else None
                level = bounded(raw.get("FALLOFF_LEVEL") or .8, "FALLOFF_LEVEL", 0, 1)
                speed = bounded(raw.get("FALLOFF_SPEED") or 1.5, "FALLOFF_SPEED", .01, 100)
            except ValueError as exc:
                unavailable.append(f"{label}・{'横' if direction == 'y' else '縦'}方向: {exc}。曲線は生成しません。")
                continue
            if raw.get("FALLOFF_LEVEL") is None or raw.get("FALLOFF_SPEED") is None:
                assumptions.append(f"{label}: 未指定の低下形状は係数0.8、速度係数1.5で補完（明示値は優先）")
            mu_peak = mu_ref * (load / fz0) ** (exponent - 1)
            limit, peak = (20, angle) if direction == "y" else (30, peak_ratio * 100)
            mu_points = []
            for index in range(161):
                slip = -limit + index * limit * 2 / 160
                mu_points.append([round(slip, 6), mu_peak * shape(slip, peak, level, speed)])
            force_key = "fy" if direction == "y" else "fx"
            mu_key = "muy" if direction == "y" else "mux"
            series[force_key].append({"label": label, "points": [[x, y * load] for x, y in mu_points]})
            series[mu_key].append({"label": label, "points": mu_points})
            # Positive loads relative to each axle's reference load.
            series["load_" + direction].append({"label": label, "points": [[fz0 * scale / 10, mu_ref * fz0 * (scale / 10) ** exponent] for scale in range(2, 26)]})
            parameters.append({"side": label, "direction": direction, "fz0": fz0, "mu_ref": mu_ref, "exponent": exponent, "mu_peak": mu_peak, "peak_slip": peak})
    return {"series": series, "parameters": parameters, "unavailable": unavailable,
            "load": load, "peak_ratio": peak_ratio,
            "assumptions": list(dict.fromkeys(assumptions)),
            "model": "説明用の純スリップ近似 v1（AC/CSP内部モデルとは別）",
            "formula": "μpeak = μref × (Fz/Fz0)^(n−1)、F = μpeak × Fz × S(q)。q≤1: S=sin(πq/2)、q>1: S=L+(1−L)exp(−v(q−1))。符号はスリップに合わせます。",
            "limitations": "横のピーク角はFRICTION_LIMIT_ANGLEを仮定。縦のピーク率は画面入力値。温度・摩耗・内圧・キャンバー・速度・過渡応答・複合スリップの補正は含めません。設定LUTは別のグラフで表示します。"}
