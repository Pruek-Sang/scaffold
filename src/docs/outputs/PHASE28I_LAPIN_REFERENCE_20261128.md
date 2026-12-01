# Phase 28I - Lapin reference implementation adoption

Reference revision: [210b8aa830241802bfc6f93d567abf461e2dbd43](https://github.com/Ciuntuc-BIM-Studio/lapin/tree/210b8aa830241802bfc6f93d567abf461e2dbd43). Source inspected directly on 2026-11-28. MIT license, full notice below.

| Upstream file | Reuse decision |
|---|---|
| [ConcreteDesign.cs](https://github.com/Ciuntuc-BIM-Studio/lapin/blob/210b8aa830241802bfc6f93d567abf461e2dbd43/engine/src/Modules/Structure/Lapin.Analysis/Design/ConcreteDesign.cs) | Port MomentResistance and BiaxialA; retain the exact indicative rectangular stress block and symmetric reinforcement assumptions, convert metres/kN to mm/N/MPa. |
| [ConcreteMember.cs](https://github.com/Ciuntuc-BIM-Studio/lapin/blob/210b8aa830241802bfc6f93d567abf461e2dbd43/engine/src/Modules/Structure/Lapin.Analysis/Design/ConcreteMember.cs) | Biaxial interaction reference. Do not claim its nominal curvature member method, creep, shear or detailing is implemented by this section-only port. |
| [DesignCheckTests.cs](https://github.com/Ciuntuc-BIM-Studio/lapin/blob/210b8aa830241802bfc6f93d567abf461e2dbd43/engine/tests/Lapin.Engine.Tests/DesignCheckTests.cs) | Reuse its C25, 300x300, As=800 mm2, N=600 kN, 88.783 kNm hand benchmark. |
| [SteelDesign.cs](https://github.com/Ciuntuc-BIM-Studio/lapin/blob/210b8aa830241802bfc6f93d567abf461e2dbd43/engine/src/Modules/Structure/Lapin.Analysis/Design/SteelDesign.cs) | Existing SCAFFOLD steel checks retained; future comparison only. |
| [Climate.cs](https://github.com/Ciuntuc-BIM-Studio/lapin/blob/210b8aa830241802bfc6f93d567abf461e2dbd43/engine/src/Modules/Structure/Lapin.Analysis/Climate.cs), [ClimateLoads.cs](https://github.com/Ciuntuc-BIM-Studio/lapin/blob/210b8aa830241802bfc6f93d567abf461e2dbd43/engine/src/Modules/Structure/Lapin.Analysis/ClimateLoads.cs) | Useful zone-building pattern. Indicative CR 1-1-4/2012 / EN 1991-1-4, requires user site qb and terrain; not a verified Thai design basis. Not imported. |
| [Nodes.cs](https://github.com/Ciuntuc-BIM-Studio/lapin/blob/210b8aa830241802bfc6f93d567abf461e2dbd43/engine/src/Modules/Steel/Lapin.Steel/Nodes.cs), [NodeParams.cs](https://github.com/Ciuntuc-BIM-Studio/lapin/blob/210b8aa830241802bfc6f93d567abf461e2dbd43/engine/src/Modules/Steel/Lapin.Steel/NodeParams.cs), [SteelNodeTests.cs](https://github.com/Ciuntuc-BIM-Studio/lapin/blob/210b8aa830241802bfc6f93d567abf461e2dbd43/engine/tests/Lapin.Engine.Tests/SteelNodeTests.cs) | Geometry, bolts, weld data, connections/setbacks, quantities and export. Not evidence of full assembly resistance. Retain actual SCAFFOLD geometry and qualification gates. |

Do not replace the working PyNite frame/plate solver or duplicate calculations in document generators. The port is opt-in, lives in the existing civil calculator, and is replayed from actual upper column cages and midsection actions in the existing coupled frame pipeline. The reference algorithm uses gross concrete stress block and symmetric two-layer reinforcement; this does not independently validate code applicability or cover all failure modes. Existing documents remain display-only. Lower column cages, full member stability, cracking, second-order effects, floor loads, shear/torsion, development, splice, foundation and wind basis remain open. No rating or construction approval.

No .NET SDK was available on this device; the upstream C# suite was not executed. The port is checked against the published reference hand calculation and SCAFFOLD tests.

## Upstream copyright and permission notice

MIT License

Copyright (c) 2026 Ciuntuc BIM Studio S.R.L.

Permission is hereby granted, free of charge, to any person obtaining a copy
of this software and associated documentation files (the "Software"), to deal
in the Software without restriction, including without limitation the rights
to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
copies of the Software, and to permit persons to whom the Software is
furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in all
copies or substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
SOFTWARE.
