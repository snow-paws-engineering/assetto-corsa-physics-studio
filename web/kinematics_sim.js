'use strict';
/**
 * Real-time Suspension Kinematics, Spring/Damper Dynamics, and FFB Force Simulator.
 * Runs 100% in browser JS for instant 60fps feedback on slider/input changes.
 */

window.KinematicsSim = (function() {
  function vSub(a, b) { return [a[0] - b[0], a[1] - b[1], a[2] - b[2]]; }
  function vAdd(a, b) { return [a[0] + b[0], a[1] + b[1], a[2] + b[2]]; }
  function vScale(a, s) { return [a[0] * s, a[1] * s, a[2] * s]; }
  function vDot(a, b) { return a[0] * b[0] + a[1] * b[1] + a[2] * b[2]; }
  function vCross(a, b) { return [a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0]]; }
  function vLen(a) { return Math.sqrt(Math.max(0, vDot(a, a))); }
  function vNorm(a) { const l = vLen(a); return l > 1e-9 ? [a[0] / l, a[1] / l, a[2] / l] : [0, 0, 0]; }

  function solveTrig(a, b, c) {
    const r = Math.sqrt(a * a + b * b);
    if (r < 1e-9) return 0.0;
    let val = c / r;
    if (Math.abs(val) > 1.0) {
      if (Math.abs(val) < 1.0001) val = Math.sign(val);
      else return null;
    }
    const alpha = Math.atan2(b, a);
    const delta = Math.acos(val);
    const s1 = Math.atan2(Math.sin(alpha + delta), Math.cos(alpha + delta));
    const s2 = Math.atan2(Math.sin(alpha - delta), Math.cos(alpha - delta));
    return Math.abs(s1) <= Math.abs(s2) ? s1 : s2;
  }

  function solveDWB(geo, strokeM) {
    const alb1 = geo.wbcar_bottom_front, alb2 = geo.wbcar_bottom_rear, plb0 = geo.wbtyre_bottom;
    const uLa = vNorm(vSub(alb1, alb2));
    const pProjLa = vAdd(alb2, vScale(uLa, vDot(vSub(plb0, alb2), uLa)));
    const rLa0 = vSub(plb0, pProjLa);
    const RLa = vLen(rLa0);
    if (RLa < 1e-4) return null;
    const vLa0 = vNorm(vCross(uLa, rLa0));

    const targetY = plb0[1] + strokeM;
    const thetaLa = solveTrig(rLa0[1], vLa0[1] * RLa, targetY - pProjLa[1]);
    if (thetaLa === null) return null;

    const plb = vAdd(pProjLa, vAdd(vScale(rLa0, Math.cos(thetaLa)), vScale(vLa0, RLa * Math.sin(thetaLa))));

    const aub1 = geo.wbcar_top_front, aub2 = geo.wbcar_top_rear, pub0 = geo.wbtyre_top;
    const uUa = vNorm(vSub(aub1, aub2));
    const pProjUa = vAdd(aub2, vScale(uUa, vDot(vSub(pub0, aub2), uUa)));
    const rUa0 = vSub(pub0, pProjUa);
    const RUa = vLen(rUa0);
    if (RUa < 1e-4) return null;
    const vUa0 = vNorm(vCross(uUa, rUa0));

    const Lk = vLen(vSub(pub0, plb0));
    const dP = vSub(pProjUa, plb);
    const aUa = 2.0 * vDot(dP, rUa0);
    const bUa = 2.0 * vDot(dP, vScale(vUa0, RUa));
    const cUa = Lk * Lk - vDot(dP, dP) - RUa * RUa;
    const phiUa = solveTrig(aUa, bUa, cUa);
    if (phiUa === null) return null;

    const pub = vAdd(pProjUa, vAdd(vScale(rUa0, Math.cos(phiUa)), vScale(vUa0, RUa * Math.sin(phiUa))));
    const kp = vNorm(vSub(pub, plb));
    const kp0 = vNorm(vSub(pub0, plb0));

    let steerAngleRad = 0.0;
    if (geo.wbcar_steer && geo.wbtyre_steer) {
      const scar = geo.wbcar_steer, pst0 = geo.wbtyre_steer;
      const Ltr = vLen(vSub(pst0, scar));
      const h0 = vDot(vSub(pst0, plb0), kp0);
      const radVec0 = vSub(vSub(pst0, plb0), vScale(kp0, h0));
      const Rst = vLen(radVec0);
      const rotAxis = vCross(kp0, kp);
      const sinA = vLen(rotAxis), cosA = vDot(kp0, kp);
      let radAligned = radVec0;
      if (sinA > 1e-6) {
        const uRot = vNorm(rotAxis);
        radAligned = vAdd(
          vScale(radVec0, cosA),
          vAdd(vScale(vCross(uRot, radVec0), sinA), vScale(uRot, vDot(uRot, radVec0) * (1.0 - cosA)))
        );
      }
      const pAxis = vAdd(plb, vScale(kp, h0));
      const vSt = vCross(kp, radAligned);
      const dSt = vSub(pAxis, scar);
      const aSt = 2.0 * vDot(dSt, radAligned);
      const bSt = 2.0 * vDot(dSt, vSt);
      const cSt = Ltr * Ltr - vDot(dSt, dSt) - Rst * Rst;
      const solPsi = solveTrig(aSt, bSt, cSt);
      if (solPsi !== null) steerAngleRad = solPsi;
    }

    const mid0 = vScale(vAdd(plb0, pub0), 0.5);
    const mid = vScale(vAdd(plb, pub), 0.5);
    const hubX = geo.hub0[0] + (mid[0] - mid0[0]);

    const kpiRad = Math.atan2(kp[0], kp[1]);
    const kpi0Rad = Math.atan2(kp0[0], kp0[1]);
    const camberChangeRad = (kpi0Rad - kpiRad);
    const casterRad = Math.atan2(kp[2], kp[1]);
    const toeRad = (geo.toe_out * Math.PI / 180.0) + steerAngleRad * Math.cos(casterRad);

    const camberDeg = geo.static_camber + (camberChangeRad * 180.0 / Math.PI);
    const toeDeg = toeRad * 180.0 / Math.PI;
    const trackDeltaMm = (hubX - geo.hub0[0]) * 1000.0;

    // Roll center
    const dxLa = plb[0] - pProjLa[0], dyLa = plb[1] - pProjLa[1];
    const dxUa = pub[0] - pProjUa[0], dyUa = pub[1] - pProjUa[1];
    let rchMm = null;
    if (Math.abs(dxLa) > 1e-5 && Math.abs(dxUa) > 1e-5) {
      const mLa = dyLa / dxLa, mUa = dyUa / dxUa;
      if (Math.abs(mLa - mUa) > 1e-5) {
        const xIc = (pProjUa[1] - pProjLa[1] + mLa * pProjLa[0] - mUa * pProjUa[0]) / (mLa - mUa);
        const yIc = mLa * (xIc - pProjLa[0]) + pProjLa[1];
        if (Math.abs(xIc - hubX) > 1e-4) {
          const mIc = (yIc - geo.basey) / (xIc - hubX);
          rchMm = (geo.basey - mIc * hubX) * 1000.0;
        }
      }
    }

    return {
      camber_deg: camberDeg,
      toe_deg: toeDeg,
      track_delta_mm: trackDeltaMm,
      roll_center_y_mm: rchMm,
      caster_deg: casterRad * 180.0 / Math.PI,
      kpi_deg: kpiRad * 180.0 / Math.PI,
    };
  }

  function simulate(geo, strokeMinMm, strokeMaxMm, steps) {
    const ptsCamber = [], ptsToe = [], ptsTrack = [], ptsRC = [];
    const stepSize = (strokeMaxMm - strokeMinMm) / Math.max(1, steps - 1);
    let staticRes = null;

    for (let i = 0; i < steps; i++) {
      const sMm = strokeMinMm + i * stepSize;
      const sol = solveDWB(geo, sMm / 1000.0);
      if (!sol) continue;
      ptsCamber.push([Number(sMm.toFixed(1)), Number(sol.camber_deg.toFixed(3))]);
      ptsToe.push([Number(sMm.toFixed(1)), Number(sol.toe_deg.toFixed(3))]);
      ptsTrack.push([Number(sMm.toFixed(1)), Number(sol.track_delta_mm.toFixed(3))]);
      if (sol.roll_center_y_mm !== null) {
        ptsRC.push([Number(sMm.toFixed(1)), Number(sol.roll_center_y_mm.toFixed(1))]);
      }
      if (Math.abs(sMm) < 1e-3) staticRes = sol;
    }
    if (!staticRes) staticRes = solveDWB(geo, 0.0) || {};

    // Spring travel is extended to show both stop engagement points.
    const ptsSpringTotal = [], ptsSpringMain = [], ptsSpringBump = [], ptsSpringBumpStop = [], ptsSpringReboundStop = [];
    const insertedPacker = Math.max(0, Math.min(geo.packer_inserted || 0, geo.packer_range || 0));
    const bsBumpMm = Math.max(0, geo.bumpstop_up * 1000.0 - insertedPacker * 1000.0);
    const bsRebMm = Math.max(0, geo.bumpstop_dn * 1000.0);
    const springMinMm = Math.min(strokeMinMm, -(bsRebMm * 1.25 + 5.0));
    const springMaxMm = Math.max(strokeMaxMm, bsBumpMm * 1.25 + 5.0);
    const springStepSize = (springMaxMm - springMinMm) / Math.max(1, steps - 1);

    for (let i = 0; i < steps; i++) {
      const sMm = springMinMm + i * springStepSize;
      const sM = sMm / 1000.0;
      const fMain = geo.spring_rate * sM + (geo.prog_spring_rate || 0) * sM * Math.abs(sM);
      let fBump = 0.0;
      let fRebound = 0.0;
      if (sMm > bsBumpMm) {
        fBump = geo.bump_stop_rate * ((sMm - bsBumpMm) / 1000.0);
      } else if (sMm < -bsRebMm) {
        fRebound = geo.bump_stop_rate * ((-sMm - bsRebMm) / 1000.0);
      }
      ptsSpringMain.push([Number(sMm.toFixed(1)), Number(fMain.toFixed(1))]);
      ptsSpringBumpStop.push([Number(sMm.toFixed(1)), Number(fBump.toFixed(1))]);
      ptsSpringReboundStop.push([Number(sMm.toFixed(1)), Number(fRebound.toFixed(1))]);
      ptsSpringBump.push([Number(sMm.toFixed(1)), Number((fBump + fRebound).toFixed(1))]);
      ptsSpringTotal.push([Number(sMm.toFixed(1)), Number((fMain + fBump + fRebound).toFixed(1))]);
    }

    // Damper curve
    const ptsDamper = [];
    const maxV = 1.0;
    for (let i = 0; i < steps; i++) {
      const v = -maxV + i * (2.0 * maxV) / (steps - 1);
      let f = 0.0;
      if (v >= 0) {
        if (v <= geo.damp_fast_bump_thresh) f = geo.damp_bump * v;
        else f = geo.damp_bump * geo.damp_fast_bump_thresh + geo.damp_fast_bump * (v - geo.damp_fast_bump_thresh);
      } else {
        const av = Math.abs(v);
        if (av <= geo.damp_fast_reb_thresh) f = -geo.damp_rebound * av;
        else f = -(geo.damp_rebound * geo.damp_fast_reb_thresh + geo.damp_fast_rebound * (av - geo.damp_fast_reb_thresh));
      }
      ptsDamper.push([Number(v.toFixed(3)), Number(f.toFixed(1))]);
    }

    // FFB Torque curve vs Slip Angle (deg)
    const ptsFfb = [], ptsFy = [], ptsSat = [];
    const casterRad = (staticRes.caster_deg || 5.0) * Math.PI / 180.0;
    const rWheel = 0.32;
    const mechTrail = rWheel * Math.sin(casterRad); // Mechanical trail (m)
    const pneuTrail0 = 0.035; // Peak pneumatic trail at low slip (m)
    const fz = 3500.0; // Typical 1-wheel load (N)
    const mu = 1.15;
    const alphaPeakDeg = 8.0;

    for (let i = 0; i <= 40; i++) {
      const alphaDeg = i * 0.5; // 0 to 20 deg
      const q = alphaDeg / alphaPeakDeg;
      // Tyre lateral force Fy
      const fy = mu * fz * Math.sin(Math.min(Math.PI / 2, q * Math.PI / 2));
      // Pneumatic trail falls off as slip increases
      const pneuTrail = pneuTrail0 * Math.max(0, Math.cos(Math.min(Math.PI / 2, q * Math.PI / 2)));
      // SAT Mz (Nm)
      const mz = fy * pneuTrail;
      // Total steering rack moment / FFB (Nm at wheel)
      const steerTorque = fy * (mechTrail + pneuTrail) * (geo.ffb_gain || 1.0);

      ptsFy.push([alphaDeg, Number(fy.toFixed(1))]);
      ptsSat.push([alphaDeg, Number(mz.toFixed(2))]);
      ptsFfb.push([alphaDeg, Number(steerTorque.toFixed(2))]);
    }

    return {
      static: staticRes,
      curves: {
        camber: ptsCamber,
        toe: ptsToe,
        track_delta: ptsTrack,
        roll_center: ptsRC,
        spring_total: ptsSpringTotal,
        spring_main: ptsSpringMain,
        spring_bump: ptsSpringBump,
        spring_bump_stop: ptsSpringBumpStop,
        spring_rebound_stop: ptsSpringReboundStop,
        damper: ptsDamper,
        ffb: ptsFfb,
        sat: ptsSat,
        fy: ptsFy
      }
    };
  }

  return { simulate };
})();
