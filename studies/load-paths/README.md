# Pressure, wind direction, and roof load footprint

This study generates manuscript Figure 9 with the three production solvers from the 3D Structural Studio. It compares cable recruitment and deck compliance in two bridge interpretations, tests orthogonal wind superposition in Loop Towers, and locates first loss of net tension for two Pavilion load footprints.

[Figure 9 (PDF)](figures/load_paths.pdf) · [Preview (PNG)](figures/load_paths.png) · [Numerical tables and solver records](data/)

## Reproduce the figure

Run the following commands from this directory. The solver sweep and data reduction use Node.js and the Python standard library. The recorded sweep used Node.js 26.3.0. The plotting script declares its Matplotlib and NumPy dependencies for uv.

~~~sh
python3 run_sweep.py
python3 analyze.py
uv run --python 3.12 --script plot_figure.py
~~~

The first command starts a fresh solver process for each state. The second compares displacement vectors and member axial forces with the Studio benchmarks and writes the CSV tables. The third renders the vector figure and its PNG preview. With the archived data present, the last command alone reproduces the plots.

## Models and measurements

- **Twin-Arch Web Bridge.** H0 is the original dense web. H3 uses the archived direct-hanger geometry, cable rest lengths and main-span load distribution. Each nominal 80 MPa model is solved from 0 to 10 kPa in 0.5 kPa increments. A third H0 series calibrates its reference prestress until its zero-pressure midspan rise matches H3 within 0.01 mm. The matched variable is the mean rise of the two midspan deck nodes. Applied pressure follows the H0–H3 study convention. The peak deck increment is the maximum Euclidean norm of the change in displacement from the series-specific zero-pressure state over the 54 deck nodes. Midspan compliance uses the mean downward movement of the two midspan nodes per kPa over 0–2.5 and 7.5–10 kPa. The native solver classifies a cable as taut when its axial force exceeds 0.0001 N. The recruitment map shows the half-kPa interval with the largest absolute H0–H3 difference in midspan slope. It displays original side 0 in elevation at the undeformed coordinates. The whole-bridge counts include both sides.
- **Loop Towers.** A fixed 6.24 MN horizontal resultant rotates from positive x toward positive z in 15° increments under 79.832 MN of gravity. Superposition combines the gravity field with the cosine- and sine-weighted increments from the two positive-axis wind solutions. The diagram reports the peak horizontal translation and the maximum horizontal vector error over nodes. The point at 360° repeats 0° to close the angle sweep.
- **Woven-Wing Pavilion.** Full-roof pressure and pressure on faces with positive-x centroids yield equal downward forces at every comparison. The pressure grid spans 0–600 Pa in 25 Pa increments of full-roof-equivalent pressure. The prescribed initial tension is 18 kN. At each load, the minimum is taken over all prestressed net members. A sign change brackets first loss of tension. A new solve at the interpolated load verifies the crossing to within 1 N. The figure shows each load path up to this crossing in the Studio's initial-tension tangent formulation. The support-reaction share is the sum of vertical incremental reactions at positive-x supports divided by the total downward force.

## Archived outputs

| File | Contents |
| --- | --- |
| data/run.json | Studio source revision, Node version, parameter controls and midspan-rise calibration. |
| data/fields.jsonl.gz | 141 solver records. Each line contains one state with nodal translations in m, member axial forces and support reactions in N, applied forces and convergence diagnostics. Array indices follow the corresponding Studio model IDs. The archive contains 63 bridge states, 24 wind directions and two tower controls, and 50 roof grid states and two zero-tension checks. |
| data/bridge.csv | Pressure, prestress, signed midspan displacement, peak deck displacement increment, taut-cable counts, Euler indicator and vertical reaction. |
| data/deck_profiles.csv | Signed vertical displacement at each deck node, including x coordinate and deck edge. |
| data/wind.csv | Solved and superposed peak horizontal translations, maximum nodal vector error, and taut-cable count by wind direction. |
| data/roof.csv | Uniform-equivalent and applied pressure, total force, minimum net tension, member attaining that minimum, peak translation and positive-x reaction share. The onset_check flag identifies the two directly recalculated threshold loads. |
| data/metrics.json | Bridge interval slopes and member IDs changing state, wind extrema, roof tension thresholds, reaction shares and seven baseline comparisons. |
| figures/load_paths.pdf and figures/load_paths.png | Manuscript figure and preview. |
