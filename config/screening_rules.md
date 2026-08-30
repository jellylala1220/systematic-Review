# Screening Rules

## Core include

Include as core evidence when a record makes a methodological contribution to
BPR, VDF, link performance function, or assignment-compatible link travel time
function development.

Core A: original method contribution

- proposes a new function form;
- derives a new link performance, delay, impedance, or VDF relationship;
- modifies the mathematical structure of BPR/VDF functions;
- introduces a new model family for estimating or correcting such functions;
- compares function forms in a way that changes method understanding.

Core B: methodological calibration / validation contribution

- calibrates, recalibrates, estimates, or validates BPR/VDF parameters;
- tests transferability of parameters or function forms across places, road
  types, traffic regimes, or data sources;
- evaluates different functions, calibration procedures, or assignment-compatible
  delay formulations;
- develops environment-specific adaptations such as heavy vehicles, signalised
  arterials, interrupted flow, connected/autonomous vehicles, weather, or
  stochastic capacity.

## Contextual only

Use as contextual evidence, not core synthesis:

- BPR origin and historical sources;
- manuals, HCM-style guidance, textbooks, and modelling guidance reports;
- review papers and survey papers;
- broad traffic assignment or planning studies that explain background but do
  not develop, calibrate, or validate a function.

## Exclude

Exclude from core and candidate extraction when the record is mainly about:

- ordinary link travel time prediction, ETA, or route travel time forecasting
  without a BPR/VDF/link-performance-function contribution;
- using a default BPR/VDF only as an input in traffic assignment, route choice,
  network design, pricing, EV charging, emissions, accessibility, or resilience
  analysis;
- public transport, bus, rail, air, maritime, pedestrian, or non-road travel
  time unless a road link performance function is developed;
- traffic flow, speed, or congestion prediction without a link performance or
  volume-delay function object.

## Decision authority

Automated labels are advisory only. Final decisions must be recorded in
`human_decision` with a short reason.
