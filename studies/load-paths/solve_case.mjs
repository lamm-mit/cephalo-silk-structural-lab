// Run one equilibrium state in a fresh process using the Studio's production solvers.
import fs from 'node:fs';
import {createModel, defaults as bridgeDefaults} from '../../cases/bridge/model.mjs';
import {solve as solveBridge} from '../../public/cases/bridge/solver.mjs';
import {makeModel as makeTowers, defaults as towerDefaults} from '../../public/cases/loop-towers/model.js';
import {solve as solveTowers} from '../../public/cases/loop-towers/solver.js';
import {makeModel as makeRoof} from '../../public/cases/pavilion/model.js';
import {solve as solveRoof} from '../../public/cases/pavilion/solver.js';

const [series, valueText, stressText] = process.argv.slice(2);
const value = Number(valueText);
const norm = vector => Math.hypot(...vector);
const sumForces = rows => [0, 1, 2].map(k => rows.reduce((s, row) => s + row.force[k], 0));

function bridge() {
  const pressure = value;
  const prestress = Number(stressText ?? bridgeDefaults.cablePrestress);
  let model;
  if (series === 'h3') {
    model = JSON.parse(fs.readFileSync(new URL('../../public/research/evidence/H0_H3/models/H3/model.v1.json', import.meta.url)));
    const scale = pressure / model.settings.pressure;
    model.loads = scale === 0 ? [] : model.loads.map(load => ({
      ...load, force: load.force.map(f => f * scale), moment: load.moment.map(m => m * scale),
    }));
  } else {
    model = createModel({...bridgeDefaults, cablePrestress: prestress, pressure,
                         loadCase: pressure === 0 ? 'none' : 'uniform'});
  }
  const result = solveBridge(model);
  const deck = model.topology.deck.flat();
  const middles = model.topology.deck.map(side => side.find(id => model.nodes[id].position[0] === 0));
  if (middles.some(id => id === undefined)) throw Error('Missing midspan station');
  return {
    pressure_kPa: pressure, reference_prestress_MPa: prestress,
    converged: result.residualNorm_N < (pressure === 0 ? result.initialEquilibriumTolerance_N : result.loadEquilibriumTolerance_N),
    residual_relative: result.relativeResidual, residual_N: result.residualNorm_N,
    applied_N: result.totalLoad, reactions: result.reactions,
    u_m: result.nodes.map(n => n.displacement), axial_N: result.members.map(m => m.axialForce),
    deck_ids: deck, midspan_ids: middles, taut_ids: result.members.filter(m => m.status === 'taut').map(m => m.member),
    cable_count: result.cables.total, max_euler: Math.max(...result.members.map(m => m.eulerIndicator)),
    max_deck_total_mm: result.maxDeckDisplacement * 1000,
  };
}

function towers() {
  const model = makeTowers();
  const angle = value * Math.PI / 180;
  const cosine = Math.abs(Math.cos(angle)) < 1e-14 ? 0 : Math.cos(angle);
  const sine = Math.abs(Math.sin(angle)) < 1e-14 ? 0 : Math.sin(angle);
  let loadCase = 'gravity';
  if (series === 'tower-depth-control') loadCase = 'depth';
  if (series === 'tower-wind') {
    loadCase = 'wind';
    for (const load of model.loads.filter(load => load.case === 'wind')) {
      const magnitude = load.force[0];
      load.force = [magnitude * cosine, 0, magnitude * sine];
    }
  }
  const result = solveTowers(model, {...towerDefaults, case: loadCase});
  const cables = model.members.filter(m => m.type === 'tension-only');
  return {
    angle_deg: series === 'tower-wind' ? value : null,
    converged: result.converged, residual_relative: result.relativeResidual,
    applied_N: result.applied, reactions: result.reactions,
    u_m: model.nodes.map((_, i) => result.u.slice(3*i, 3*i+3)), axial_N: result.force,
    taut_ids: cables.filter(m => result.active[m.id]).map(m => m.id), cable_count: cables.length,
    max_total_mm: result.maxDisplacement * 1000,
  };
}

function pavilion() {
  const model = makeRoof();
  const half = series === 'roof-half';
  let areaFull = 0, areaHalf = 0;
  for (const face of model.faces) {
    const [a, b, c] = face.map(i => model.nodes[i].position);
    const area = Math.abs((b[0]-a[0])*(c[2]-a[2]) - (c[0]-a[0])*(b[2]-a[2])) / 2;
    areaFull += area;
    if (a[0] + b[0] + c[0] > 0) areaHalf += area;
  }
  const pressure = value * (half ? areaFull / areaHalf : 1);
  const result = solveRoof(model, {pressure, loadCase: half ? 'Asymmetric' : 'Gravity'});
  const net = model.members.filter(m => m.type === 'prestressed_bar');
  const minimum = net.reduce((min, m) => result.axial[m.id] < result.axial[min.id] ? m : min);
  return {
    pressure_equiv_Pa: value, pressure_applied_Pa: pressure, loaded_area_m2: half ? areaHalf : areaFull,
    converged: result.converged, residual_relative: result.relativeResidual,
    applied_N: result.totalLoad, reactions: result.reactions, u_m: result.displacements, axial_N: result.axial,
    min_net_kN: result.axial[minimum.id]/1000, min_net_id: minimum.id, negative_net_count: result.slack,
    max_total_mm: result.maxDisplacement * 1000,
  };
}

let record;
if (['h0', 'h3', 'h0-matched'].includes(series)) record = bridge();
else if (['tower-gravity', 'tower-wind', 'tower-depth-control'].includes(series)) record = towers();
else if (['roof-full', 'roof-half'].includes(series)) record = pavilion();
else throw Error('Unknown series: ' + series);
const reactions = sumForces(record.reactions);
record.force_imbalance_N = norm(reactions.map((f, i) => f + record.applied_N[i]));
record.force_imbalance_relative = record.force_imbalance_N / Math.max(1, norm(record.applied_N));
if (!record.converged) throw Error('Equilibrium did not converge: ' + series + ' ' + value);
if (!record.u_m.every(u => u.every(Number.isFinite)) || !record.axial_N.every(Number.isFinite))
  throw Error('Nonfinite mechanical output');
console.log(JSON.stringify({series, ...record}));
