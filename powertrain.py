"""Powertrain analyzer: Power (PS/kW), Turbo boost dynamics, and Gear ratio diagrams.
Pure Python standard library implementation.
"""
from __future__ import annotations

import math
import re
from typing import Any

def _parse_float(raw: str | None, default: float = 0.0) -> float:
    if not raw:
        return default
    try:
        return float(raw.split(";")[0].strip())
    except ValueError:
        return default

def analyze_powertrain(car_report: dict[str, Any]) -> dict[str, Any]:
    sources = car_report.get("sources", [])
    curves = car_report.get("curves", [])

    # 1. Torque & Power
    # Find base torque curve from engine.ini POWER_CURVE or power.lut
    torque_pts = []
    power_curve_meta = None
    for c in curves:
        if c.get("key") in ("POWER_CURVE", "TORQUE_CURVE") or "power.lut" in c.get("name", "").lower():
            torque_pts = c.get("points", [])
            power_curve_meta = c
            break

    engine_source = next((s for s in sources if s.get("file") == "engine.ini"), None)
    drivetrain_source = next((s for s in sources if s.get("file") == "drivetrain.ini"), None)
    tyres_source = next((s for s in sources if s.get("file") == "tyres.ini"), None)

    engine_sections = engine_source.get("sections", {}) if engine_source else {}
    drivetrain_sections = drivetrain_source.get("sections", {}) if drivetrain_source else {}
    tyres_sections = tyres_source.get("sections", {}) if tyres_source else {}

    limiter = _parse_float(engine_sections.get("ENGINE_DATA", {}).get("LIMITER", [{}])[0].get("value") if engine_sections.get("ENGINE_DATA", {}).get("LIMITER") else None, 7000.0)

    # Calculate Power curve (kW and PS)
    power_ps_pts = []
    power_kw_pts = []
    peak_torque = {"rpm": 0.0, "value": 0.0}
    peak_power = {"rpm": 0.0, "ps": 0.0, "kw": 0.0}

    for pt in torque_pts:
        rpm, torque = pt[0], pt[1]
        kw = (torque * 2.0 * math.pi * rpm) / 60000.0 if rpm > 0 else 0.0
        ps = kw * 1.35962
        power_kw_pts.append([rpm, round(kw, 1)])
        power_ps_pts.append([rpm, round(ps, 1)])
        if torque > peak_torque["value"]:
            peak_torque = {"rpm": rpm, "value": round(torque, 1)}
        if ps > peak_power["ps"]:
            peak_power = {"rpm": rpm, "ps": round(ps, 1), "kw": round(kw, 1)}

    # 2. Turbo Boost and Turbo-Augmented Torque
    turbos = []
    for sec_name, keys in engine_sections.items():
        if re.match(r"^TURBO_\d+$", sec_name):
            max_boost = _parse_float(keys.get("MAX_BOOST", [{}])[0].get("value"), 1.0)
            wastegate = _parse_float(keys.get("WASTEGATE", [{}])[0].get("value"), max_boost)
            ref_rpm = _parse_float(keys.get("REFERENCE_RPM", [{}])[0].get("value"), 3000.0)
            gamma = _parse_float(keys.get("GAMMA", [{}])[0].get("value"), 2.0)
            turbos.append({
                "name": sec_name,
                "max_boost": max_boost,
                "wastegate": wastegate,
                "ref_rpm": ref_rpm,
                "gamma": gamma
            })

    turbo_boost_pts = []
    turbo_torque_pts = []
    turbo_power_pts = []
    turbo_peak_torque = {"rpm": 0.0, "value": 0.0}
    turbo_peak_power = {"rpm": 0.0, "ps": 0.0, "kw": 0.0}
    turbo_individual_curves = {}
    has_turbo = len(turbos) > 0

    if has_turbo and torque_pts:
        for pt in torque_pts:
            rpm, torque = pt[0], pt[1]
            boost = 0.0
            for tb in turbos:
                q = rpm / max(100.0, tb["ref_rpm"])
                turbo_boost = 0.0 if rpm <= 0 else tb["wastegate"] * min(1.0, q ** tb["gamma"])
                turbo_boost = min(turbo_boost, tb["max_boost"])
                boost += turbo_boost

                points = turbo_individual_curves.setdefault(tb["name"], [])
                points.append([rpm, round(turbo_boost, 3)])
            boosted_torque = torque * (1.0 + boost)
            boosted_kw = (boosted_torque * 2.0 * math.pi * rpm) / 60000.0 if rpm > 0 else 0.0
            boosted_ps = boosted_kw * 1.35962

            turbo_boost_pts.append([rpm, round(boost, 3)])
            turbo_torque_pts.append([rpm, round(boosted_torque, 1)])
            turbo_power_pts.append([rpm, round(boosted_ps, 1)])

            if boosted_torque > turbo_peak_torque["value"]:
                turbo_peak_torque = {"rpm": rpm, "value": round(boosted_torque, 1)}
            if boosted_ps > turbo_peak_power["ps"]:
                turbo_peak_power = {"rpm": rpm, "ps": round(boosted_ps, 1), "kw": round(boosted_kw, 1)}

    # 3. Gear Ratio and Speed vs RPM Diagram
    gears_sec = drivetrain_sections.get("GEARS", {})
    gear_count = int(_parse_float(gears_sec.get("COUNT", [{}])[0].get("value"), 0))
    gear_ratios = []
    for g in range(1, gear_count + 1):
        ratio = _parse_float(gears_sec.get(f"GEAR_{g}", [{}])[0].get("value"), 0.0)
        if ratio > 0:
            gear_ratios.append({"gear": g, "ratio": ratio})

    final_ratio = _parse_float(drivetrain_sections.get("GEARS", {}).get("FINAL", [{}])[0].get("value") or drivetrain_sections.get("TRACTION", {}).get("FINAL", [{}])[0].get("value"), 3.5)

    tyre_radius = 0.32
    front_tyre = tyres_sections.get("FRONT", {}) or tyres_sections.get("FRONT_0", {})
    if "RADIUS" in front_tyre:
        tyre_radius = _parse_float(front_tyre["RADIUS"][0]["value"], 0.32)

    gear_speed_curves = []
    for g_info in gear_ratios:
        g_num = g_info["gear"]
        ratio = g_info["ratio"]
        total_ratio = ratio * final_ratio
        pts = []
        for rpm in range(1000, int(limiter) + 200, 200):
            # v = (2 * pi * R * rpm) / (60 * total_ratio) * 3.6 km/h
            speed_kmh = (2.0 * math.pi * tyre_radius * rpm) / (60.0 * total_ratio) * 3.6
            pts.append([round(speed_kmh, 1), rpm])
        top_speed_at_limiter = (2.0 * math.pi * tyre_radius * limiter) / (60.0 * total_ratio) * 3.6
        gear_speed_curves.append({
            "gear": g_num,
            "label": f"{g_num}速 (比 {ratio:.3f})",
            "top_speed": round(top_speed_at_limiter, 1),
            "points": pts
        })

    traction_section = drivetrain_sections.get("TRACTION", {})
    awd_sections = {}
    for section_name in ("AWD", "AWD2"):
        if section_name in drivetrain_sections:
            awd_sections[section_name] = {
                k: v[0].get("value") if v else None
                for k, v in drivetrain_sections[section_name].items()
            }

    controller_sources = [
        s for s in sources
        if s.get("file", "").lower().startswith("ctrl_") and s.get("file", "").lower().endswith(".ini")
    ]
    controllers = []
    for ctrl_source in controller_sources:
        for section_name, keys in ctrl_source.get("sections", {}).items():
            if not re.match(r"^CONTROLLER_\d+$", section_name, re.I):
                continue
            values = {
                k: v[0].get("value") if v else None
                for k, v in keys.items()
            }
            inline_luts = []
            lut_refs = []
            for key, raw in values.items():
                if raw and "|" in raw and "=" in raw:
                    points = []
                    for pair in raw.strip("|").split("|"):
                        if "=" not in pair:
                            continue
                        x_raw, y_raw = pair.split("=", 1)
                        try:
                            points.append([float(x_raw.strip()), float(y_raw.split(";")[0].strip())])
                        except ValueError:
                            continue
                    if points:
                        inline_luts.append({"key": key, "points": points})
                elif raw:
                    low = raw.lower()
                    if low.endswith(".lut") or "lut" in key.lower():
                        lut_refs.append({"key": key, "value": raw.split(";")[0].strip()})

            controllers.append({
                "name": section_name,
                "source": ctrl_source.get("file"),
                "values": values,
                "inline_luts": inline_luts,
                "lut_refs": lut_refs,
                "combination": values.get("COMBINE")
                    or values.get("COMBINATION")
                    or values.get("MODE")
                    or values.get("OP")
                    or "",
            })

    awd = {
        "available": bool(awd_sections or controllers),
        "drive_type": traction_section.get("TYPE", [{}])[0].get("value") if traction_section else None,
        "sections": awd_sections,
        "controllers": sorted(controllers, key=lambda c: c["name"]),
    }

    return {
        "available": bool(torque_pts or gear_ratios),
        "limiter": limiter,
        "peak_torque": peak_torque,
        "peak_power": peak_power,
        "turbo_peak_torque": turbo_peak_torque if has_turbo else None,
        "turbo_peak_power": turbo_peak_power if has_turbo else None,
        "curves": {
            "torque": torque_pts,
            "power_ps": power_ps_pts,
            "power_kw": power_kw_pts,
            "turbo_boost": turbo_boost_pts,
            "turbo_torque": turbo_torque_pts,
            "turbo_power_ps": turbo_power_pts,
            "turbo_individual_boost": turbo_individual_curves,
        },
        "has_turbo": has_turbo,
        "turbos": turbos,
        "awd": awd,
        "gears": {
            "count": len(gear_ratios),
            "final": final_ratio,
            "tyre_radius": tyre_radius,
            "curves": gear_speed_curves
        }
    }
