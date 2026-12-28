# Roadmap

The mission: close the gap between Blender and Vectorworks for live show design
and production, with open tools.

The work has four stages. The gear library comes first because the other three
read from it. Each stage starts with a design of its own, agreed before anything
is built. There are no dates here, only the order and what finishes each step.
The order can change; an [issue](https://github.com/armio/BlenderShowDesign/issues/new)
is the place to say why it should.

## Stage 1: gear library

One record of published facts gives each product a 3D model, a plan symbol and its
data. The [design](superpowers/specs/2026-12-26-gear-library-design.md) has the
reasons and the rules.

### Now: release 0.1

The first release has the library and the add-on as two downloads. It is ready
when:

- two Tomcat series are in and approved: Light Duty 12 in and Medium Duty 20.5 in,
  both plated;
- the install guide has been followed on a real screen, from the download to two
  pieces joined with Connect.

### Next: complete the truss brands

Ten brands, in this order: Tomcat, Tyler Truss, Global Truss, James Thomas
Engineering, XSF, Total Structures, Show Solutions, Applied, Prolyte, Trusst.

Many of their series can be entered with today's tooling and are on the
[task list](https://github.com/armio/BlenderShowDesign/issues?q=is%3Aissue+is%3Aopen+label%3Atask+no%3Aassignee).
Others wait for something the tooling cannot draw yet. In the order planned:

| The tooling learns | Which opens, for example |
|--------------------|--------------------------|
| bays between full frames, and plates of four corner parts | the 20.5 in plated series of Tyler Truss, XSF and Applied |
| cross tubes that alternate between top and bottom | AV Plus and the smaller T-Max series of Tyler Truss |
| two different bolt spacings on one plate | the 12 x 18 in series of XSF and Applied |
| fork and spigot ends | the fork end series of XSF |
| corner blocks with arms, and conical couplers | the corners of Prolyte and Trusst |
| triangle, ladder, pre-rig and circle truss | the rest of the ranges |

A brand is done when each of its products is approved, or recorded as blocked with
the reason. Truss is complete when all ten brands are done.

### Then: the other gear

In this order: hoists and rigging control, staging decks, lighting fixtures, LED
panels, loudspeakers, then cameras and control gear. The
[brand rankings](research/2026-12-26-brand-rankings.md) give the order of the
brands and what it rests on.

## Stage 2: paperwork

Read from the pieces in the scene: gear lists, the weight on each truss and hang
point, power totals, patch, and gear lists that a rental system can import.

Weights are sums, not a check of what a truss can carry. A qualified person must
check any rigging.

## Stage 3: drawings

Plan, elevation and section sheets to scale, with entertainment symbols and
labels, as PDF and DXF.

## Stage 4: exchange

MVR and GDTF in and out, so that a show moves between Blender, consoles and other
design programs. [BlenderDMX](https://blenderdmx.eu) does part of this already;
the work is to go alongside it, not to build it again.

## What this project does not do

- It does not calculate structures and gives no allowable loads. Nothing here says
  that a rig or a joint is safe.
- It does not aim at photoreal models. They are to size and light.
- It holds no files of makers: no CAD, no GDTF, no logos.
