# Installing the gear library and the add-on

You need Blender 5.2 or newer. You download two files:

- the library, `bsd-library-` followed by a version number and `.zip`;
- the add-on, `bsd_gear-` followed by a version number and `.zip`.

## Add the library

1. Unzip the library into a folder of its own, in a place where it can stay.
2. In Blender, open **Edit > Preferences > Asset Libraries**.
3. Click **+** (**Add Asset Library**). If Blender asks which kind, choose
   **Add Local Asset Library**.
4. Open the folder you unzipped, so that you see `LICENSES` and `truss` in it,
   and confirm. This window lists folders only, no files. The library gets the
   name of the folder.

## Install the add-on

Do not unzip this file.

1. Open **Edit > Preferences > Get Extensions**.
2. Open the menu with the small arrow at the top right.
3. Choose **Install from Disk...** and select the add-on zip.

The add-on is in the 3D Viewport. Press **N** to open the sidebar, then click
the **Show Design** tab.

## Place gear

Open an **Asset Browser**, choose the library you added, and drag a piece into
the 3D Viewport.

The name of a piece starts with its length or its kind of corner, then the
brand and the series: `10 ft straight, Tomcat Light Duty 12 in Plated`. Blender
shortens long names under the pictures. Rest the pointer on a picture to read
the whole name, or pick a series in the list on the left.

Leave the import method on **Follow Asset or Preferences**. You find it in the
Asset Browser under **Import Settings > Import Method**. Every piece then
arrives with Pack:

- it is an ordinary object that you can move;
- its mesh is stored once in the scene file and shared by all copies;
- the scene still opens on a computer where the library is not installed.

**Append** also works. It gives each copy its own mesh.

**Link** gives pieces that cannot be moved, connected, switched or refreshed.

## The tools

- **Inspector** shows what is recorded about the active piece. It also has one
  button for each finish that piece is offered in. A button sets that finish on
  the selected pieces that are offered in it. The finish is recorded on the
  piece; it does not change how the piece looks.

    The inspector's rows appear in the order below, and a row is left out when the record has nothing to show in it:

  - **Name** — the name of the selected item.
  - **Brand** — the brand recorded for the item.
  - **Series** — the product series recorded for the item.
  - **ID** — the item's identifier in the library.
  - **Revision** — the revision of the item's record.
  - **Record status** — how far the record has got, where `draft` and `checked` are earlier stages and `approved` means the project owner reviewed the record, which says nothing about whether the item is safe to use.
  - **Part numbers** — the part numbers recorded for the item, each with its label where one is recorded.
  - **Size** — the size recorded for the item.
  - **Weight** — the weight recorded for the item, in kilograms and pounds. The word `estimated` follows a weight that is not the maker's figure (explained below).
  - **Power** — the electrical power recorded for the item, in watts.
  - **Finish** — the finish recorded for the item, such as its colour or coating.
  - **Connection** — the kind of connection the item makes, where one is recorded.
  - **Connections** — the names of the item's connection points. A straight has `end_a` and `end_b`, or `fork` and `tongue`, its two ends. A corner block has the names of its faces, such as `+x` or `-z`, so `+x` is the name of a face here, not a direction after a name.
  - **Joint hardware** — the hardware recorded for joining the item to another item.
  - **Estimated** — the parts of the record that were estimated rather than taken from a published source, listed by their internal names (explained below).
  - **Not published** — the values the maker does not publish, where that is recorded.
  - **Not recorded** — the values that the maker prints and the record leaves out on purpose, where that is so.
  - **Source** — one row for each document that the record of the piece's series lists as a source; a figure of the piece need not come from each of them.
  - **Load document** — the maker's document with the load figures, named in the row, with a button that opens that document in the web browser, shown when the record has one. Nothing is loaded into Blender, and the project itself gives no load figures.
  - **Notice** — a warning about the selected item, shown at the end when there is one.

  Some of the names the **Estimated** row can show mean:

  - `weight` — the item's weight.
  - `extent` — the distance from the centre of a corner block to a face; the block's outside size is never an estimate.
  - `power` — the item's electrical power.
  - `frame_layout` — how the item's frame is laid out.
  - `chord_od` — the outside diameter of a chord, one of the main tubes.
  - `chord_wall` — the wall thickness of a chord.
  - `brace_od` — the outside diameter of a brace, one of the smaller tubes between the chords.
  - `brace_wall` — the wall thickness of a brace.
  - `brace_pitch` — the spacing of the braces.
  - `brace_panels` — the number of brace panels.
  - `diagonal_faces` — the faces that have diagonals.
  - `section_braces` — the places of the braces inside the truss.
  - `side_braces` — the places of the braces in the sides of a corner block.
  - `extent_default` — the centre of a corner block, taken as the middle where the record gives no extent.
  - `end_plate` — the thickness of the plate at the end of the item.
  - `end_plate_bar` — the width of a bar of the end plate, or the reach of a corner part.
  - `end_plate_recess` — how far the inner part of each bar stops short of the top and bottom of the section.
  - `end_plate_inset` — the gap between the plate's bars and the edge of the section.
  - `end_plate_height` — the span of the plate's bars.
  - `end_plate_chamfer` — the cut at the outer corners of the plate's bars.
  - `end_plate_return` — the depth of the flanges behind the inner edges of the plate's bars, or of the strips behind the long edges of the corner parts.
  - `end_frame_depth` — the depth of an end frame along the truss.
  - `end_frame_width` — the width of a member of an end frame.
  - `block_frame_depth` — the depth of a frame in a corner block, where it differs from the straights'.
  - `block_frame_width` — the width of a frame member in a corner block, where it differs from the straights'.
  - `block_end_chamfer` — the cut at the outer corners of the bars between the tube ends of a corner block.
  - `bolt_centres` — the distance between the centres of the bolt holes.
  - `bolt_centres_vertical` — the vertical distance between them, where it is not the horizontal one.
  - `bolt_centres_inner` — the same distance for the inner holes of a plate with two holes in each corner.
  - `bolt_hole` — the diameter of a bolt hole.
  - `cross_od` — the diameter of the cross tubes, of the full frames inside a
    straight, and of the end frames where those are round.
  - `diagonal_run` — the distance that a diagonal runs along the truss, for the
    whole series.
  - `brace_inset` — the distance from each end to the first brace panel.
  - `panel_nodes` — the places where the brace panels meet.
  - `panel_run` — the distance that each diagonal runs along the truss,
    measured for this piece.
  - `bay_top_od` — the diameter of the members across the top between two full frames.
  - `bay_bottom_od` — the diameter of the members across the bottom between two full frames.
  - `diagonal_foot` — the distance of a diagonal's foot from a full frame.
  - `receiver_profile` — the shape of a receiver, the socket at the end of a chord.
  - `receiver_length` — the length of a receiver.
  - `receiver_od` — the outside diameter of a receiver.
  - `receiver_bore` — the diameter of a receiver's opening.
  - `pin_offset` — the distance from the end of the truss to the middle of the pin hole.
  - `pin_hole` — the diameter of the pin hole on the outside.
  - `pin_exit` — the diameter of the pin hole on the inside.
  - `end_insert_profile` — the bevels at the mouth and back of a chord insert.

  Every other name is a field of the record; `docs/catalog-format.md` of the
  project explains it.

  Every model is simplified. Frame and brace layouts are marked as estimates.
  Diagonals, braces inside the truss and uprights that belong to no frame have
  the recorded brace diameter, unless the record gives the top and bottom
  diagonals or the braces inside a diameter of their own. The round end frames,
  and on a straight without bays the cross tubes on faces without diagonals,
  have the cross tube diameter where the record gives one, and the brace
  diameter where it does not. Where the ties at the top and bottom between two
  full frames differ, the thinner one has its own diameter where the record
  gives one, and the brace diameter where it does not. The full frames and the
  members inside bays, which only some straights have, are described further
  down. A corner block has a frame drawn as twelve round tubes of the chord
  diameter, except where its plates are inset and chamfered.

  A corner block with inset, chamfered plates has four open tubes running
  through it, a frame of flat members at each end of them, and two bars with
  cut corners and a rear flange on each side with a connection. On the sides
  along the tubes, and on the top and bottom, the bars lie on the tubes.

  On straights with inset, chamfered plates the four chords are open at both
  ends. The standard mesh uses the recorded chord wall thickness. The braces
  and rectangular end members fit around the chord openings. Side uprights
  also fit around cross tubes of the same diameter as the chords. Plates
  may stand vertically or run across the top and bottom. Where present,
  rear flanges follow their inner edges. Small edge radii are omitted.
  Where the record gives hollow inserts, the standard mesh shows their
  exposed lips and the gap between each insert and the chord wall.
  The bevels at the mouth and back of the insert are estimated at 1 mm
  or smaller where space is limited.

  The standard mesh of a straight with welded receivers also has open
  chords. Each receiver has a tapered bore, up to two recessed bands and
  a pin hole. The pin usually runs diagonally inwards. Some receivers
  take vertical pins at the top and horizontal pins at the bottom.
  Where available, measured axial
  distances and radii guide the shape of the bore, bands and shoulder.
  These profiles are estimates. The model omits welds, hidden clearance
  between insert and chord, loose connectors, pins and clips. A recorded
  frame inset locates the end frames even without section braces.
  A length with its own measured end fitting uses that wall thickness,
  frame position and receiver shape in place of the series dimensions.
  The plan shows the top tube of each end frame. Snapping uses the nominal
  length and places the end faces together. It omits any assembly gap.

  Where the record says that the plate is four corner parts and gives a chord
  wall, the standard mesh shows open tube ends too. The four chords of a
  straight are open from end to end, and the other members are cut to fit
  around them. In a corner block whose record says along which direction the
  tubes run through, those tubes are open from face to face, and the other
  tubes end on their outside.

  All other tubes are solid with closed ends, also where the maker's part shows
  an open one. The simple mesh of a straight always uses solid chords. Where the
  receivers stand proud of the chord, both detail levels and the plan show wider
  ends on the same chord centres.

  Tubes and bolt holes are drawn with flat sides, not smooth. A tube of the
  full model has from 8 to about 500 sides. The thin tubes of some series have
  8, as do many bolt holes. Blender's Line Art modifier draws every edge
  sharper than its **Crease Threshold**, so at the default of 140° it draws
  lines along these 8-sided tubes and holes. Set the threshold to 130° to leave
  those lines out. Edges at a right angle are still drawn, such as the outline
  of a plate and the rim of a bolt hole; the short lines across a plate's
  thickness at a cut corner go too.

  Line Art can leave out outlines where the camera looks square, or nearly
  square, at a piece, whatever the threshold. Turn the camera a little, both
  sideways and up or down, and check the drawing.

  A measured bend radius gives one continuous rod on each face. The rod curves
  around the recorded bend centres, touching the inner sides of the chords. A
  final half bend can end parallel to the last chord. The plan follows the
  centreline of the upper rod.

  Panels normally divide the distance between the frame centres evenly. The
  panel boundaries can start further in than the end frames when the series
  gives a brace inset, and the record can give individual panel boundaries. When
  opposite faces match, the first brace can rise or fall on both sides. With
  opposed diagonals it rises on one side and falls on the other. With rotated
  diagonals the zigzag repeats in quarter turns around the truss. Each diagonal
  can have its own measured span, with gaps or overlaps along the chord. On
  straights with diagonals on the sides only, both sides start by rising unless
  the record gives a downward start. Alternating cross tubes join the two peaks
  or the two valleys at each bend. Where a series has diagonals on the sides only
  and no bays, pairs of cross tubes can stand at every bend, every second bend
  from the start, or every second, third or fourth bend counting outwards from
  the middle. With every fourth bend there is no pair in the middle itself. A
  record can also place pairs independently of the bends or specify no
  pairs between the end frames. The plan symbol shows only the top tubes.

  Without individual spans a diagonal runs from corner to corner of its panel
  unless the record gives a run centred in the panel, or the distance of a
  diagonal's foot from a full frame. A measured run can extend into the next
  panel at the chord axis. Braces inside the truss are drawn only where the
  record gives their places. Of the bracing of a corner block, only braces in its
  sides are drawn, and only where the record gives their places.

  Where the record divides a straight into bays, a full frame stands at every
  bay boundary, and the bays are all equally long. A full frame inside the
  straight is always made of round tubes of the cross tube diameter, or of the
  brace diameter where the record gives none, whatever shape the maker's are.
  It is like the end frames only where those are round. The members across the
  top and the bottom inside a bay are drawn only where the record gives their
  diameters, at those diameters. Where the record says how far a diagonal's
  foot stands from a frame, it stands that far from it at every frame, instead
  of in the corner of its panel.

  Connection plates are drawn where the record gives a plate thickness, and the
  frame stands behind them. The plate is a ring, two bars or four corner parts.
  A plate that is a ring or two bars has holes where the record gives their
  centres and size. Where a recess is recorded, the bars follow the round ends
  of the chords and step down towards the opening. On these straights, flat
  returns along the sides and rectangular members across the opening replace the
  round end frame. Their depth is estimated from the cross tube diameter. The
  returns at the inner edges have their own depth where the record gives one.
  The plan symbol keeps the bar footprints. Bars without a recess or chamfer are
  rectangular and reach the edges of the section, also where the maker's stop
  short of them, have cut corners or a leg turned back into the truss. Round end
  frames stay round where the maker's are flat-faced. Welds, bolts and other
  joint hardware are omitted, as are lettering, labels and stickers.

  Where the record says that the plate is four corner parts, the plate is
  drawn as four flat parts, one in each corner of the section, each with its
  corner cut clear of the chord, and with the bolt holes where the record
  gives their centres and size. Where the record gives a depth for them, a
  strip that deep stands behind the long edge of each part, as thick as the
  plate and one solid with it. Its ends run into the frame tubes, and are cut
  round them only where such a tube is open. A maker's strips are cut round
  every frame tube. The two holes of a corner part are drawn side by side, in
  a level row on every upright face and in a row along y on +z and -z,
  whichever way the maker turns them.

  The chords of a model stop behind a plate that covers their ends. A maker's
  chords may run on beside the bars to the end of the truss, or to the face of a
  corner block, and show there as open tube ends; of plates with bars, the model
  shows that only with inset, chamfered ones, on straights and corner blocks.

  The chords of a straight run on to its end between the four corner parts, as
  round tubes, open where the record gives a chord wall and closed where it does
  not. In a corner block the tubes stop behind such a plate as behind any other,
  unless the record says along which direction the tubes of the block run
  through. Then those are drawn on to the face at both ends, between the parts
  where there is a plate, as round tubes whose ends show, open or closed in the
  same way. In a corner block whose record does not say it, every tube runs to a
  face of the block or stops behind a plate, so tube ends show on the sides
  without a plate. Where the record says it, every other tube ends at the
  through tubes it meets, on their outside where they are open and inside them
  where they are closed, as a maker welds it to their sides, and no end of it
  shows; only on a side without a connection where the block is larger than the
  section of the truss that joins it do the tubes along that direction still run
  on to the face. Which tubes of a maker's block run through, and which stop
  between them, is drawn only at a plate of four corner parts or of inset,
  chamfered bars, and only where the record says it. With such bars the four
  tubes along that direction are the only tubes, beside the frames at their ends
  and any braces. Where plates are drawn and a block is larger on a side
  without a connection than the section of the truss that joins it, the tubes
  across on that side stand in line with the chords of that truss.

  What a piece lists as estimated is not the maker's figure, and its record says
  what the figure rests on. Every other size and weight of the record rests on
  one the maker printed. The record keeps sizes in millimetres and weights in
  kilograms. Where the figure it gives as published is in other units, they are
  worked out from that figure, so kilograms worked out from pounds need not be a
  figure the maker printed. Where the record also gives a second figure that the
  maker prints beside it, the contact sheet of the series (in
  `docs/contact-sheets` of the project) shows both. That second figure can be
  rounded, so it need not agree with the one the record keeps. A number of brace
  panels may have been counted on the maker's drawing or picture; the notes of
  the piece then say so.

  Where a maker prints no total weight for a piece, its weight can be worked
  out from the weight per foot or metre that the maker prints, and is then
  listed as estimated. Such a weight is not exact. On pieces of one maker that
  prints both figures, it was up to 10 % too light and up to about 7 % too heavy.
- **Selection Summary** counts the selected pieces and totals their weight and
  power. The total includes estimated weights, and the summary says how many
  of the pieces have one.
- **Connect** moves selected pieces onto open ends of other pieces. Two ends
  count as a match only when both name the same maker and the same connection
  system. **Allow mismatch** lets a piece snap to another end, with a warning.
  A fork joins only a tongue, also with **Allow mismatch** on.

  Turn a piece roughly the way it should sit before you connect it. Some joints
  have one position only, because one side has to stay where it is: on a piece
  with stacking feet, stacking blocks or castors; on truss with ladder rungs or
  with sockets for legs or wheels; on forks whose pins lie across the truss or
  whose cross tubes alternate; on truss that its record does not divide into
  bays, with a full frame at every second bend of the diagonals and, between
  those frames, a thinner tie at the top than at the bottom; and on receivers
  with vertical pins at the top and horizontal pins at the bottom, or with
  diagonal pins whose wide openings face upwards on all four chords. Otherwise
  a joint has two positions for other fork ends, for receivers whose pins are
  all horizontal, for truss whose connection plates have bars on two sides
  only, which meet bar on bar, and for any other truss that is not square.
  Other square truss has four. Where each row of its plates has a second, inner
  pair of bolt holes, the inner holes of the two plates meet in two of the four
  positions only: the same way up as the end the piece goes to, and the other
  way up. The outer ones meet in all four. Of those positions, Connect takes
  the one that tips the piece least from the way you placed it: a piece placed
  upright stays as upright as the joint allows, and a piece with four positions
  placed on its side stays on its side. A piece with two positions can only sit
  the way up of the end it goes to, or the other way up. Where the end of the
  piece, or the end it goes to, stands within 20° of the vertical, no side is
  up, and Connect takes the position that turns the piece least. A piece with
  four positions copied from the other slope of a roof leans the wrong way for
  the new slope: turn it to the new slope before you connect it, or it can end
  a quarter turn out. Connect does not know which positions the maker allows.
- **Standard** and **Simple** switch between the full and the simple model. In
  Simple a straight without fork ends, stacking feet or blocks, a centre rail
  or castors is its four chords alone, drawn as square bars set on edge. Other
  straights keep more: their fork ends, stacking feet and blocks, castors and
  centre rail where they have them, the end rails of a cable ladder, and on
  truss with leg sockets the sockets, posts, cross tubes and side bumpers. Seen
  from its end, a bar is as thick from corner to corner as the round tube of
  the full model and stands nowhere outside it, so a chord can look thinner. A
  corner block is a plain box, so corner blocks with different connections look
  alike. The inspector's **Connections** row tells them apart. Both need the
  library installed.
- **Refresh Selected** and **Refresh All** bring pieces up to the newest
  version in the installed library, without moving them.

A material you give a placed piece belongs to that piece. It is kept when you
switch detail or refresh.

## Use a newer library

1. Remove the old library folder and unzip the newer one in its place.
2. Save and reopen any scene that is open.

## Limits of this version

- Pieces joined into one object count as one piece.
- A weight marked as estimated is not exact: it can be 10 % too light, or more.
  The totals include it.
- A piece with an Array, Mirror or Geometry Nodes modifier, a piece whose
  parent instances it on its vertices or faces, and a piece inside an instanced
  collection are flagged in the summary. The weight may be incomplete.
- The summary does not see gear that another object places with its Geometry
  Nodes or with a particle system.
- Connect does not remove animation. A piece with location keyframes moves
  back at the next frame change. Remove the keyframes before you connect it.
- Connect moves each selected piece on its own, onto the nearest open end that
  matches, of a piece that is not selected. Pieces selected together are not
  joined to each other. Select only the piece or pieces you want moved. Selecting two pieces of
  a chain that is already joined can pull it apart. **Undo** brings it back.
- The add-on cannot change a piece that was linked, or linked and given a
  library override. Make it local first, with **Object > Relations > Make
  Local**.

## Rigging

Weights are totals of catalog figures. A qualified person must check any rigging.
