"""Suspension kinematics analyzer for Assetto Corsa geometries (DWB and STRUT).
Pure Python standard library implementation.
Calculates camber, toe, track width change, roll center height vs stroke.
"""
from __future__ import annotations

import math
from typing import Any

def _parse_vec3(raw: str | None) -> tuple[float, float, float] | None:
    if not raw:
        return None
    clean = raw.split(";")[0].replace(",", " ").strip()
    parts = clean.split()
    if len(parts) >= 3:
        try:
            return (float(parts[0]), float(parts[1]), float(parts[2]))
        except ValueError:
            return None
    return None

def _parse_float(raw: str | None, default: float = 0.0) -> float:
    if not raw:
        return default
    clean = raw.split(";")[0].strip()
    try:
        return float(clean)
    except ValueError:
        return default

def _v_sub(a: tuple[float, float, float], b: tuple[float, float, float]) -> tuple[float, float, float]:
    return (a[0] - b[0], a[1] - b[1], a[2] - b[2])

def _v_add(a: tuple[float, float, float], b: tuple[float, float, float]) -> tuple[float, float, float]:
    return (a[0] + b[0], a[1] + b[1], a[2] + b[2])

def _v_scale(a: tuple[float, float, float], s: float) -> tuple[float, float, float]:
    return (a[0] * s, a[1] * s, a[2] * s)

def _v_dot(a: tuple[float, float, float], b: tuple[float, float, float]) -> float:
    return a[0] * b[0] + a[1] * b[1] + a[2] * b[2]

def _v_cross(a: tuple[float, float, float], b: tuple[float, float, float]) -> tuple[float, float, float]:
    return (a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0])

def _v_len(a: tuple[float, float, float]) -> float:
    return math.sqrt(max(0.0, _v_dot(a, a)))

def _v_norm(a: tuple[float, float, float]) -> tuple[float, float, float]:
    l = _v_len(a)
    return (a[0] / l, a[1] / l, a[2] / l) if l > 1e-9 else (0.0, 0.0, 0.0)

def _solve_trig(a: float, b: float, c: float) -> float | None:
    """Solve A*cos(phi) + B*sin(phi) = C for phi near 0."""
    r = math.sqrt(a * a + b * b)
    if r < 1e-9:
        return 0.0
    val = c / r
    if abs(val) > 1.0:
        # Clamp slightly if numerical tolerance
        if abs(val) < 1.0001:
            val = math.copysign(1.0, val)
        else:
            return None
    alpha = math.atan2(b, a)
    delta = math.acos(val)
    sol1 = alpha + delta
    sol2 = alpha - delta
    # Normalize to [-pi, pi]
    s1 = math.atan2(math.sin(sol1), math.cos(sol1))
    s2 = math.atan2(math.sin(sol2), math.cos(sol2))
    return s1 if abs(s1) <= abs(s2) else s2

class SuspensionGeometry:
    def __init__(self, section_name: str, data: dict[str, str], car_ini_basic: dict[str, str] | None = None):
        self.section = section_name
        self.sus_type = (data.get("TYPE") or "DWB").upper()
        self.track = _parse_float(data.get("TRACK"), 1.5)
        self.basey = _parse_float(data.get("BASEY"), -0.1)
        self.rod_length = _parse_float(data.get("ROD_LENGTH"), 0.0)
        self.static_camber = _parse_float(data.get("STATIC_CAMBER"), 0.0)
        self.toe_out = _parse_float(data.get("TOE_OUT"), 0.0)
        self.spring_rate = _parse_float(data.get("SPRING_RATE"), 50000.0)
        self.prog_spring_rate = _parse_float(data.get("PROGRESSIVE_SPRING_RATE"), 0.0)
        self.bump_stop_rate = _parse_float(data.get("BUMP_STOP_RATE"), 40000.0)
        self.bumpstop_up = _parse_float(data.get("BUMPSTOP_UP"), 0.045)
        self.bumpstop_dn = _parse_float(data.get("BUMPSTOP_DN"), 0.040)
        self.packer_range = _parse_float(data.get("PACKER_RANGE"), 0.0)
        self.hub_mass = _parse_float(data.get("HUB_MASS"), 0.0)
        self.rim_offset = _parse_float(data.get("RIM_OFFSET"), 0.0)

        self.damp_bump = _parse_float(data.get("DAMP_BUMP"), 3000.0)
        self.damp_fast_bump = _parse_float(data.get("DAMP_FAST_BUMP"), self.damp_bump * 0.6)
        self.damp_fast_bump_thresh = _parse_float(
            data.get("DAMP_FAST_BUMP_THRESHOLD")
            if data.get("DAMP_FAST_BUMP_THRESHOLD") is not None
            else data.get("DAMP_FAST_BUMPTHRESHOLD"),
            0.10,
        )

        self.damp_rebound = _parse_float(data.get("DAMP_REBOUND"), 5000.0)
        self.damp_fast_rebound = _parse_float(data.get("DAMP_FAST_REBOUND"), self.damp_rebound * 0.6)
        self.damp_fast_rebound_thresh = _parse_float(
            data.get("DAMP_FAST_REBOUND_THRESHOLD")
            if data.get("DAMP_FAST_REBOUND_THRESHOLD") is not None
            else data.get("DAMP_FAST_REBOUNDTHRESHOLD"),
            0.10,
        )

        # Hardpoints
        self.wbcar_bottom_front = _parse_vec3(data.get("WBCAR_BOTTOM_FRONT"))
        self.wbcar_bottom_rear = _parse_vec3(data.get("WBCAR_BOTTOM_REAR"))
        self.wbtyre_bottom = _parse_vec3(data.get("WBTYRE_BOTTOM"))

        self.wbcar_top_front = _parse_vec3(data.get("WBCAR_TOP_FRONT"))
        self.wbcar_top_rear = _parse_vec3(data.get("WBCAR_TOP_REAR"))
        self.wbtyre_top = _parse_vec3(data.get("WBTYRE_TOP"))

        self.strut_car = _parse_vec3(data.get("STRUT_CAR"))
        self.strut_tyre = _parse_vec3(data.get("STRUT_TYRE"))

        self.wbcar_steer = _parse_vec3(data.get("WBCAR_STEER"))
        self.wbtyre_steer = _parse_vec3(data.get("WBTYRE_STEER"))

        # Inferred hub center at static state
        half_track = self.track / 2.0
        hub_z = 0.0
        if self.wbtyre_bottom:
            hub_z = self.wbtyre_bottom[2]
        self.hub0 = (half_track, 0.0, hub_z)

    def validate(self) -> tuple[bool, str]:
        if not (self.wbcar_bottom_front and self.wbcar_bottom_rear and self.wbtyre_bottom):
            return False, f"{self.section}: ロアアームのハードポイント (WBCAR_BOTTOM_FRONT, WBCAR_BOTTOM_REAR, WBTYRE_BOTTOM) が不足しています"
        if self.sus_type == "DWB":
            if not (self.wbcar_top_front and self.wbcar_top_rear and self.wbtyre_top):
                return False, f"{self.section}: DWBのアッパーアームのハードポイント (WBCAR_TOP_FRONT, WBCAR_TOP_REAR, WBTYRE_TOP) が不足しています"
        elif self.sus_type == "STRUT":
            if not self.strut_car:
                return False, f"{self.section}: STRUTのアッパーマウント (STRUT_CAR) が不足しています"
        else:
            return False, f"{self.section}: サスペンション形式 '{self.sus_type}' は現在幾何解析未対応です (DWB, STRUTに対応)"
        return True, "OK"

    def analyze_stroke_range(self, stroke_min_mm: float = -50.0, stroke_max_mm: float = 50.0, steps: int = 41) -> dict[str, Any]:
        valid, msg = self.validate()
        if not valid:
            return {"valid": False, "error": msg, "section": self.section, "type": self.sus_type}

        points_camber = []
        points_toe = []
        points_track = []
        points_roll_center = []

        step_size = (stroke_max_mm - stroke_min_mm) / max(1, steps - 1)
        static_metrics = None

        for i in range(steps):
            stroke_mm = stroke_min_mm + i * step_size
            stroke_m = stroke_mm / 1000.0
            sol = self._solve_kinematics(stroke_m)
            if sol is None:
                continue

            points_camber.append([round(stroke_mm, 2), round(sol["camber_deg"], 4)])
            points_toe.append([round(stroke_mm, 2), round(sol["toe_deg"], 4)])
            points_track.append([round(stroke_mm, 2), round(sol["track_delta_mm"], 4)])
            if sol["roll_center_y_mm"] is not None:
                points_roll_center.append([round(stroke_mm, 2), round(sol["roll_center_y_mm"], 2)])

            if abs(stroke_mm) < 1e-4:
                static_metrics = sol

        if static_metrics is None and points_camber:
            # Fallback to zero stroke
            sol0 = self._solve_kinematics(0.0)
            static_metrics = sol0 or {}

        spring_min_mm = min(stroke_min_mm, -(self.bumpstop_dn * 1250.0 + 5.0))
        spring_max_mm = max(stroke_max_mm, self.bumpstop_up * 1250.0 + 5.0)
        spring_curves = self._calc_spring_curve(spring_min_mm, spring_max_mm, steps)
        damper_curves = self._calc_damper_curve()

        return {
            "valid": True,
            "section": self.section,
            "type": self.sus_type,
            "track": self.track,
            "spring_rate": self.spring_rate,
            "prog_spring_rate": self.prog_spring_rate,
            "bump_stop_rate": self.bump_stop_rate,
            "hub_mass": self.hub_mass,
            "rim_offset": self.rim_offset,
            "damp_bump": self.damp_bump,
            "damp_fast_bump": self.damp_fast_bump,
            "damp_fast_bump_thresh": self.damp_fast_bump_thresh,
            "damp_rebound": self.damp_rebound,
            "damp_fast_rebound": self.damp_fast_rebound,
            "damp_fast_rebound_thresh": self.damp_fast_rebound_thresh,
            "bumpstop_up_mm": round(self.bumpstop_up * 1000.0, 1),
            "bumpstop_dn_mm": round(self.bumpstop_dn * 1000.0, 1),
            "packer_range_mm": round(self.packer_range * 1000.0, 1),
            "spring_stroke_range_mm": [round(spring_min_mm, 1), round(spring_max_mm, 1)],
            "static": {
                "camber_deg": round(static_metrics.get("camber_deg", 0.0), 3) if static_metrics else 0.0,
                "toe_deg": round(static_metrics.get("toe_deg", 0.0), 3) if static_metrics else 0.0,
                "caster_deg": round(static_metrics.get("caster_deg", 0.0), 2) if static_metrics else 0.0,
                "kpi_deg": round(static_metrics.get("kpi_deg", 0.0), 2) if static_metrics else 0.0,
                "scrub_radius_mm": round(static_metrics.get("scrub_radius_mm", 0.0), 1) if static_metrics else 0.0,
                "roll_center_height_mm": round(static_metrics.get("roll_center_y_mm", 0.0), 1) if (static_metrics and static_metrics.get("roll_center_y_mm") is not None) else None,
            },
            "curves": {
                "camber": points_camber,
                "toe": points_toe,
                "track_delta": points_track,
                "roll_center": points_roll_center,
                "spring_force": spring_curves["total"],
                "spring_main": spring_curves["main"],
                "spring_bumpstop": spring_curves["bumpstop"],
                "spring_bump_stop": spring_curves["bump_stop"],
                "spring_rebound_stop": spring_curves["rebound_stop"],
                "damper_force": damper_curves,
            }
        }

    def _calc_spring_curve(self, stroke_min_mm: float, stroke_max_mm: float, steps: int = 41) -> dict[str, list]:
        """Calculate Spring and Bumpstop Reaction Force vs Stroke [mm]."""
        pts_total, pts_main, pts_bs, pts_bump, pts_rebound = [], [], [], [], []
        step_size = (stroke_max_mm - stroke_min_mm) / max(1, steps - 1)
        # Bumpstop clearance in mm
        bs_clearance_bump = max(0.0, self.bumpstop_up * 1000.0)
        bs_clearance_reb = max(0.0, self.bumpstop_dn * 1000.0)

        for i in range(steps):
            s_mm = stroke_min_mm + i * step_size
            s_m = s_mm / 1000.0

            # Main spring force relative to 1G (s=0)
            f_main = self.spring_rate * s_m + math.copysign(self.prog_spring_rate * (s_m ** 2), s_m)

            f_bump = 0.0
            f_rebound = 0.0
            if s_mm > bs_clearance_bump:
                over = (s_mm - bs_clearance_bump) / 1000.0
                f_bump = self.bump_stop_rate * over
            elif s_mm < -bs_clearance_reb:
                over = (-s_mm - bs_clearance_reb) / 1000.0
                f_rebound = self.bump_stop_rate * over

            f_stop = f_bump + f_rebound
            f_total = f_main + f_stop
            pts_main.append([round(s_mm, 2), round(f_main, 1)])
            pts_bs.append([round(s_mm, 2), round(f_stop, 1)])
            pts_total.append([round(s_mm, 2), round(f_total, 1)])
            pts_bump.append([round(s_mm, 2), round(f_bump, 1)])
            pts_rebound.append([round(s_mm, 2), round(f_rebound, 1)])

        return {
            "total": pts_total,
            "main": pts_main,
            "bumpstop": pts_bs,
            "bump_stop": pts_bump,
            "rebound_stop": pts_rebound,
        }

    def _calc_damper_curve(self, max_vel: float = 1.0, steps: int = 41) -> list:
        """Calculate Damper Force [N] vs Piston Velocity [m/s]."""
        pts = []
        step_size = (2.0 * max_vel) / max(1, steps - 1)
        for i in range(steps):
            v = -max_vel + i * step_size
            if v >= 0:
                # Bump (compression)
                if v <= self.damp_fast_bump_thresh:
                    f = self.damp_bump * v
                else:
                    f = self.damp_bump * self.damp_fast_bump_thresh + self.damp_fast_bump * (v - self.damp_fast_bump_thresh)
            else:
                # Rebound (extension)
                abs_v = abs(v)
                if abs_v <= self.damp_fast_rebound_thresh:
                    f = -self.damp_rebound * abs_v
                else:
                    f = -(self.damp_rebound * self.damp_fast_rebound_thresh + self.damp_fast_rebound * (abs_v - self.damp_fast_rebound_thresh))
            pts.append([round(v, 3), round(f, 1)])
        return pts

    def _solve_kinematics(self, stroke_m: float) -> dict[str, Any] | None:
        """Calculate upright kinematics at vertical stroke_m (positive = bump/upward)."""
        if self.sus_type == "DWB":
            return self._solve_dwb(stroke_m)
        elif self.sus_type == "STRUT":
            return self._solve_strut(stroke_m)
        return None

    def _solve_dwb(self, stroke_m: float) -> dict[str, Any] | None:
        # Lower arm hinge
        alb1, alb2 = self.wbcar_bottom_front, self.wbcar_bottom_rear
        plb0 = self.wbtyre_bottom
        u_la = _v_norm(_v_sub(alb1, alb2))

        # Center of rotation on lower arm hinge
        p_proj_la = _v_add(alb2, _v_scale(u_la, _v_dot(_v_sub(plb0, alb2), u_la)))
        r_la0 = _v_sub(plb0, p_proj_la)
        R_la = _v_len(r_la0)
        if R_la < 1e-4:
            return None
        v_la0 = _v_norm(_v_cross(u_la, r_la0))

        # Rotate lower arm to achieve target bump stroke at lower balljoint
        # plb(theta) = p_proj_la + r_la0 * cos(theta) + v_la0 * R_la * sin(theta)
        # Target y: plb0[1] + stroke_m
        target_y = plb0[1] + stroke_m
        c_la = target_y - p_proj_la[1]
        a_la = r_la0[1]
        b_la = v_la0[1] * R_la
        theta_la = _solve_trig(a_la, b_la, c_la)
        if theta_la is None:
            return None

        plb = _v_add(p_proj_la, _v_add(_v_scale(r_la0, math.cos(theta_la)), _v_scale(v_la0, R_la * math.sin(theta_la))))

        # Upper arm hinge
        aub1, aub2 = self.wbcar_top_front, self.wbcar_top_rear
        pub0 = self.wbtyre_top
        u_ua = _v_norm(_v_sub(aub1, aub2))
        p_proj_ua = _v_add(aub2, _v_scale(u_ua, _v_dot(_v_sub(pub0, aub2), u_ua)))
        r_ua0 = _v_sub(pub0, p_proj_ua)
        R_ua = _v_len(r_ua0)
        if R_ua < 1e-4:
            return None
        v_ua0 = _v_norm(_v_cross(u_ua, r_ua0))

        # Knuckle length constraint: ||pub - plb||^2 = Lk^2
        Lk = _v_len(_v_sub(pub0, plb0))
        # pub(phi) = p_proj_ua + r_ua0*cos(phi) + v_ua0*R_ua*sin(phi)
        # ||pub(phi) - plb||^2 = Lk^2
        d_p = _v_sub(p_proj_ua, plb)
        a_ua = 2.0 * _v_dot(d_p, r_ua0)
        b_ua = 2.0 * _v_dot(d_p, _v_scale(v_ua0, R_ua))
        c_ua = Lk * Lk - _v_dot(d_p, d_p) - R_ua * R_ua
        phi_ua = _solve_trig(a_ua, b_ua, c_ua)
        if phi_ua is None:
            return None

        pub = _v_add(p_proj_ua, _v_add(_v_scale(r_ua0, math.cos(phi_ua)), _v_scale(v_ua0, R_ua * math.sin(phi_ua))))

        # Kingpin axis
        kp = _v_norm(_v_sub(pub, plb))
        kp0 = _v_norm(_v_sub(pub0, plb0))

        # Tie-rod / Steer constraint (Bump steer)
        steer_angle_rad = 0.0
        if self.wbcar_steer and self.wbtyre_steer:
            scar = self.wbcar_steer
            pst0 = self.wbtyre_steer
            L_tr = _v_len(_v_sub(pst0, scar))
            # Knuckle orientation without steer rotation: align kp0 to kp
            # Steer arm point rotation around kp axis
            # Project pst0 onto kp0
            h0 = _v_dot(_v_sub(pst0, plb0), kp0)
            rad_vec0 = _v_sub(_v_sub(pst0, plb0), _v_scale(kp0, h0))
            R_st = _v_len(rad_vec0)

            # Align initial knuckle frame
            # Local perpendicular basis on kp:
            # e1 = norm(pub - plb - ...)
            # Let's define knuckle base normal n_k0 = norm(r_la0)
            rot_axis = _v_cross(kp0, kp)
            sin_a = _v_len(rot_axis)
            cos_a = _v_dot(kp0, kp)

            if sin_a > 1e-6:
                u_rot = _v_norm(rot_axis)
                # Rodrigues rotation of rad_vec0
                rad_vec_aligned = _v_add(
                    _v_scale(rad_vec0, cos_a),
                    _v_add(_v_scale(_v_cross(u_rot, rad_vec0), sin_a),
                           _v_scale(u_rot, _v_dot(u_rot, rad_vec0) * (1.0 - cos_a)))
                )
            else:
                rad_vec_aligned = rad_vec0

            # Point on kp axis at height h0 from plb
            p_axis = _v_add(plb, _v_scale(kp, h0))
            # Rotation around kp: pst(psi) = p_axis + rad_vec_aligned * cos(psi) + (kp x rad_vec_aligned) * sin(psi)
            v_st = _v_cross(kp, rad_vec_aligned)
            d_st = _v_sub(p_axis, scar)
            a_st = 2.0 * _v_dot(d_st, rad_vec_aligned)
            b_st = 2.0 * _v_dot(d_st, v_st)
            c_st = L_tr * L_tr - _v_dot(d_st, d_st) - R_st * R_st
            sol_psi = _solve_trig(a_st, b_st, c_st)
            if sol_psi is not None:
                steer_angle_rad = sol_psi

        # Spindle / Wheel normal vectors
        # Upright coordinate system
        # Hub position: attached rigidly to knuckle relative to plb and pub
        mid_ball = _v_scale(_v_add(plb, pub), 0.5)
        mid_ball0 = _v_scale(_v_add(plb0, pub0), 0.5)
        hub_delta = _v_sub(mid_ball, mid_ball0)
        hub = _v_add(self.hub0, hub_delta)

        # Camber angle: inclination of kingpin in front view + steer induced camber + static camber
        # Front view (X-Y plane):
        # Kingpin angle in front view:
        kpi_rad = math.atan2(kp[0], kp[1])
        kpi0_rad = math.atan2(kp0[0], kp0[1])
        camber_change_rad = (kpi0_rad - kpi_rad)

        # Caster angle in side view (Y-Z plane):
        caster_rad = math.atan2(kp[2], kp[1])

        # Toe angle: steer rotation psi projected onto top view (X-Z plane)
        toe_rad = math.radians(self.toe_out) + steer_angle_rad * math.cos(caster_rad)

        camber_deg = self.static_camber + math.degrees(camber_change_rad)
        toe_deg = math.degrees(toe_rad)
        track_delta_mm = (hub[0] - self.hub0[0]) * 1000.0

        # Roll Center Height (2D front view intersection)
        rch_mm = self._calc_roll_center_dwb(plb, pub, p_proj_la, p_proj_ua, hub[0])

        # Scrub radius: intersection of kingpin with ground (y = -R_wheel = basey)
        # plb + kp * t where y = ground
        ground_y = self.basey
        scrub_radius_mm = 0.0
        if abs(kp[1]) > 1e-4:
            t_ground = (ground_y - plb[1]) / kp[1]
            x_ground = plb[0] + kp[0] * t_ground
            scrub_radius_mm = (self.hub0[0] - x_ground) * 1000.0

        return {
            "camber_deg": camber_deg,
            "toe_deg": toe_deg,
            "track_delta_mm": track_delta_mm,
            "roll_center_y_mm": rch_mm,
            "caster_deg": math.degrees(caster_rad),
            "kpi_deg": math.degrees(kpi_rad),
            "scrub_radius_mm": scrub_radius_mm,
        }

    def _solve_strut(self, stroke_m: float) -> dict[str, Any] | None:
        # Lower arm
        alb1, alb2 = self.wbcar_bottom_front, self.wbcar_bottom_rear
        plb0 = self.wbtyre_bottom
        u_la = _v_norm(_v_sub(alb1, alb2))
        p_proj_la = _v_add(alb2, _v_scale(u_la, _v_dot(_v_sub(plb0, alb2), u_la)))
        r_la0 = _v_sub(plb0, p_proj_la)
        R_la = _v_len(r_la0)
        if R_la < 1e-4:
            return None
        v_la0 = _v_norm(_v_cross(u_la, r_la0))

        target_y = plb0[1] + stroke_m
        c_la = target_y - p_proj_la[1]
        a_la = r_la0[1]
        b_la = v_la0[1] * R_la
        theta_la = _solve_trig(a_la, b_la, c_la)
        if theta_la is None:
            return None

        plb = _v_add(p_proj_la, _v_add(_v_scale(r_la0, math.cos(theta_la)), _v_scale(v_la0, R_la * math.sin(theta_la))))

        # Strut top mount is fixed
        stop = self.strut_car
        kp = _v_norm(_v_sub(stop, plb))
        kp0 = _v_norm(_v_sub(stop, plb0))

        steer_angle_rad = 0.0
        if self.wbcar_steer and self.wbtyre_steer:
            scar = self.wbcar_steer
            pst0 = self.wbtyre_steer
            L_tr = _v_len(_v_sub(pst0, scar))
            h0 = _v_dot(_v_sub(pst0, plb0), kp0)
            rad_vec0 = _v_sub(_v_sub(pst0, plb0), _v_scale(kp0, h0))
            R_st = _v_len(rad_vec0)

            rot_axis = _v_cross(kp0, kp)
            sin_a = _v_len(rot_axis)
            cos_a = _v_dot(kp0, kp)
            if sin_a > 1e-6:
                u_rot = _v_norm(rot_axis)
                rad_vec_aligned = _v_add(
                    _v_scale(rad_vec0, cos_a),
                    _v_add(_v_scale(_v_cross(u_rot, rad_vec0), sin_a),
                           _v_scale(u_rot, _v_dot(u_rot, rad_vec0) * (1.0 - cos_a)))
                )
            else:
                rad_vec_aligned = rad_vec0

            p_axis = _v_add(plb, _v_scale(kp, h0))
            v_st = _v_cross(kp, rad_vec_aligned)
            d_st = _v_sub(p_axis, scar)
            a_st = 2.0 * _v_dot(d_st, rad_vec_aligned)
            b_st = 2.0 * _v_dot(d_st, v_st)
            c_st = L_tr * L_tr - _v_dot(d_st, d_st) - R_st * R_st
            sol_psi = _solve_trig(a_st, b_st, c_st)
            if sol_psi is not None:
                steer_angle_rad = sol_psi

        kpi_rad = math.atan2(kp[0], kp[1])
        kpi0_rad = math.atan2(kp0[0], kp0[1])
        camber_change_rad = (kpi0_rad - kpi_rad)
        caster_rad = math.atan2(kp[2], kp[1])

        toe_rad = math.radians(self.toe_out) + steer_angle_rad * math.cos(caster_rad)
        camber_deg = self.static_camber + math.degrees(camber_change_rad)
        toe_deg = math.degrees(toe_rad)

        hub_x = self.hub0[0] + (plb[0] - plb0[0])
        track_delta_mm = (hub_x - self.hub0[0]) * 1000.0

        rch_mm = self._calc_roll_center_strut(plb, stop, p_proj_la, hub_x)

        ground_y = self.basey
        scrub_radius_mm = 0.0
        if abs(kp[1]) > 1e-4:
            t_ground = (ground_y - plb[1]) / kp[1]
            x_ground = plb[0] + kp[0] * t_ground
            scrub_radius_mm = (self.hub0[0] - x_ground) * 1000.0

        return {
            "camber_deg": camber_deg,
            "toe_deg": toe_deg,
            "track_delta_mm": track_delta_mm,
            "roll_center_y_mm": rch_mm,
            "caster_deg": math.degrees(caster_rad),
            "kpi_deg": math.degrees(kpi_rad),
            "scrub_radius_mm": scrub_radius_mm,
        }

    def _calc_roll_center_dwb(self, plb, pub, pla, pua, hub_x: float) -> float | None:
        """2D front view intersection for DWB."""
        # Lower arm line: pla -> plb: y - pla_y = m_la * (x - pla_x)
        dx_la = plb[0] - pla[0]
        dy_la = plb[1] - pla[1]
        # Upper arm line: pua -> pub: y - pua_y = m_ua * (x - pua_x)
        dx_ua = pub[0] - pua[0]
        dy_ua = pub[1] - pua[1]

        if abs(dx_la) < 1e-5 or abs(dx_ua) < 1e-5:
            return None
        m_la = dy_la / dx_la
        m_ua = dy_ua / dx_ua

        if abs(m_la - m_ua) < 1e-5:
            # Parallel arms
            return None

        # Intersection (x_ic, y_ic)
        # y_ic = m_la * (x_ic - pla[0]) + pla[1] = m_ua * (x_ic - pua[0]) + pua[1]
        x_ic = (pua[1] - pla[1] + m_la * pla[0] - m_ua * pua[0]) / (m_la - m_ua)
        y_ic = m_la * (x_ic - pla[0]) + pla[1]

        # Line from Contact Patch (hub_x, basey) to IC
        cp_x = hub_x
        cp_y = self.basey
        if abs(x_ic - cp_x) < 1e-4:
            return None
        m_ic = (y_ic - cp_y) / (x_ic - cp_x)
        # Intersect with center line x = 0
        rch = cp_y - m_ic * cp_x
        return rch * 1000.0

    def _calc_roll_center_strut(self, plb, stop, pla, hub_x: float) -> float | None:
        """2D front view intersection for Strut."""
        dx_la = plb[0] - pla[0]
        dy_la = plb[1] - pla[1]
        if abs(dx_la) < 1e-5:
            return None
        m_la = dy_la / dx_la

        # Strut axis: plb -> stop
        dx_s = stop[0] - plb[0]
        dy_s = stop[1] - plb[1]
        if abs(dy_s) < 1e-5:
            return None
        # Perpendicular line to strut at top mount: slope = -dx_s / dy_s
        m_ua = -dx_s / dy_s

        if abs(m_la - m_ua) < 1e-5:
            return None

        x_ic = (stop[1] - pla[1] + m_la * pla[0] - m_ua * stop[0]) / (m_la - m_ua)
        y_ic = m_la * (x_ic - pla[0]) + pla[1]

        cp_x = hub_x
        cp_y = self.basey
        if abs(x_ic - cp_x) < 1e-4:
            return None
        m_ic = (y_ic - cp_y) / (x_ic - cp_x)
        rch = cp_y - m_ic * cp_x
        return rch * 1000.0


def analyze_car_suspension(car_report: dict[str, Any], stroke_min_mm: float = -50.0, stroke_max_mm: float = 50.0) -> dict[str, Any]:
    """Inspect car's suspensions.ini and calculate kinematics for FRONT and REAR."""
    sources = car_report.get("sources", [])
    sus_source = next((s for s in sources if s.get("file") == "suspensions.ini"), None)
    if not sus_source:
        return {"available": False, "error": "suspensions.ini が見つかりません"}

    sections = sus_source.get("sections", {})
    results = {}
    for side in ("FRONT", "REAR"):
        if side not in sections:
            continue
        data = {k: v[0]["value"] for k, v in sections[side].items() if v}
        geo = SuspensionGeometry(side, data)
        results[side] = geo.analyze_stroke_range(stroke_min_mm, stroke_max_mm)

    if not results:
        return {"available": False, "error": "FRONTまたはREARのサスペンションセクションが見つかりません"}

    basic = sus_source.get("sections", {}).get("BASIC", {})
    basic_data = {k: v[0]["value"] for k, v in basic.items() if v}
    wheelbase = _parse_float(basic_data.get("WHEELBASE"), float("nan"))
    if "CG_LOCATION" in basic_data:
        cg_location = _parse_float(basic_data.get("CG_LOCATION"), float("nan"))
    else:
        car_ini = next((s for s in sources if s.get("file") == "car.ini"), None)
        car_basic = car_ini.get("sections", {}).get("BASIC", {}) if car_ini else {}
        car_cg = car_basic.get("CG_LOCATION", [])
        cg_location = _parse_float(car_cg[0].get("value") if car_cg else None, float("nan"))

    vehicle_front_track = results.get("FRONT", {}).get("track", 0.0)
    vehicle_rear_track = results.get("REAR", {}).get("track", 0.0)
    arb = sus_source.get("sections", {}).get("ARB", {})
    car_ini = next((s for s in sources if s.get("file") == "car.ini"), None)
    car_basic = car_ini.get("sections", {}).get("BASIC", {}) if car_ini else {}
    mass_entry = car_basic.get("TOTALMASS", [])
    total_mass = _parse_float(mass_entry[0].get("value") if mass_entry else None, float("nan"))
    arb_front = _parse_float(arb.get("FRONT", [{}])[0].get("value") if arb.get("FRONT") else None, float("nan"))
    arb_rear = _parse_float(arb.get("REAR", [{}])[0].get("value") if arb.get("REAR") else None, float("nan"))

    return {
        "available": True,
        "stroke_range": [stroke_min_mm, stroke_max_mm],
        "axles": results,
        "general": {
            "wheelbase_m": round(wheelbase, 3) if math.isfinite(wheelbase) else None,
            "total_mass_kg": round(total_mass, 1) if math.isfinite(total_mass) else None,
            "cg_location": round(cg_location, 3) if math.isfinite(cg_location) else None,
            "front_weight_pct": round(cg_location * 100.0, 1) if math.isfinite(cg_location) and 0 <= cg_location <= 1 else None,
            "rear_weight_pct": round((1.0 - cg_location) * 100.0, 1) if math.isfinite(cg_location) and 0 <= cg_location <= 1 else None,
            "front_track_m": round(vehicle_front_track, 3),
            "rear_track_m": round(vehicle_rear_track, 3),
            "arb_front": round(arb_front, 2) if math.isfinite(arb_front) else None,
            "arb_rear": round(arb_rear, 2) if math.isfinite(arb_rear) else None,
        }
    }
