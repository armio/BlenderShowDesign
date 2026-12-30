# Roadmap

The mission: close the gap between Blender and Vectorworks for live show design
and production, with open tools.

The aim is the full suite for a show: rigging, staging, lighting, LED and video,
audio, power and cable, and the documents that come from them. The work has ten
stages. The gear library comes first because all the others read from it. It keeps
growing while they are built: the tools for a kind of gear can start as soon as its
first brands are in. Each stage starts with a design of its own, agreed before
anything is built. There are no dates here, only the order and what finishes each step.
The order can change; an [issue](https://github.com/armio/BlenderShowDesign/issues/new)
is the place to say why it should.

## Stage 1: gear library

One record of published facts gives each product a 3D model, a plan symbol and its
data. The [design](superpowers/specs/2026-12-26-gear-library-design.md) has the
reasons and the rules.

### Now: release 0.1

The first release has the library and the add-on as two downloads. It is ready
when:

- two Tomcat series are in: Light Duty 12 in and Medium Duty 20.5 in, both
  plated. Done, with 21 approved products;
- the install guide has been followed on a real screen, from the download to two
  pieces joined with Connect. So far it was followed in a Blender window on
  Linux, on a virtual screen.
  [Windows](https://github.com/armio/BlenderShowDesign/issues/37) and
  [macOS](https://github.com/armio/BlenderShowDesign/issues/38) are open.

### Next: complete the truss brands

Ten brands, in this order: Tomcat, Tyler Truss, Global Truss, James Thomas
Engineering, XSF, Total Structures, Show Solutions, Applied, Prolyte, Trusst.

Many of their series can be entered with today's tooling. Among them are the
20.5 in plated series of Tyler Truss, XSF and Applied, and AV Plus and the
smaller T-Max series of Tyler Truss. The open tasks are on the
[task list](https://github.com/armio/BlenderShowDesign/issues?q=is%3Aissue+is%3Aopen+label%3Atask+no%3Aassignee).
Others wait for something the tooling cannot draw yet. In the order planned:

| The tooling learns | Which opens, for example |
|--------------------|--------------------------|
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

## Stages 2 to 7: the design tools

Each of these ends with something to use on a show: the gear, the tool that lays it
out, its list and its plan view.

### Stage 2: rigging

Truss runs from real pieces, hoists and hang points with their numbers, trim
heights, and the weight of everything that hangs from each truss.

Weights are sums, not a check of what a truss, a hoist or a point can carry. A
qualified person must check any rigging.

### Stage 3: staging

Stages and risers from the decks a maker sells: size and height in, decks, legs,
stairs, rails and skirts out, with the count of every part.

### Stage 4: lighting

Fixtures placed on truss and other positions, with unit numbers, channels, patch,
focus, colour and accessories. Out of it come the light plot, the instrument
schedule and the patch list.

Showing live DMX from a console in the scene stays with
[BlenderDMX](https://blenderdmx.eu), which does that already. Neither it nor this
project is a console.

### Stage 5: LED and video

Walls from real panels, flat or curved, by size or by rows and columns. Out of them
come resolution, weight, power, the panel count, the data and power runs, and a
pixel map for the people who make the content. Screens and projectors follow.

### Stage 6: audio

Line arrays with the angle of each box, subwoofers, fills and monitors, with trim
heights, weight, and lines that show where each box points.

Sound levels, and what an array frame can carry, stay with the makers' own
programs. This stage gives those programs the geometry and brings their result back
where they allow it.

### Stage 7: power and cable

Circuits, distribution and phase balance from the published power of each piece,
and cable runs with their lengths and lists. A qualified electrician must check any
power plan.

## Stages 8 to 10: documents and exchange

### Stage 8: paperwork

The lists of all stages as one set for the whole show, always read from the pieces
in the scene, and gear lists that a rental system can import.

### Stage 9: drawings

Plan, elevation and section sheets to scale, with entertainment symbols and labels,
as PDF and DXF.

### Stage 10: exchange

MVR and GDTF in and out, so that a show moves between Blender, consoles and other
design programs. BlenderDMX does part of this already; the work is to go alongside
it, not to build it again. MVR 1.6 has no type of its own for loudspeakers or
cables, so those need another way until it does.

## Not in the plan yet

Audience seating, drape, and signal flow and rack drawings. If you need one of them,
open an [issue](https://github.com/armio/BlenderShowDesign/issues/new) and say what
for.

## What this project does not do

- It does not calculate structures and gives no allowable loads. Nothing here says
  that a rig or a joint is safe.
- It does not aim at photoreal models. They are to size and light.
- It holds no files of makers: no CAD, no GDTF, no logos.
