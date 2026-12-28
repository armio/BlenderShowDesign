# Installing the gear library and the add-on

You need Blender 5.2 or newer. You download two files:

- the library, `bsd-library-` followed by a version number and `.zip`;
- the add-on, `bsd_gear-` followed by a version number and `.zip`.

## Add the library

1. Unzip the library into a folder of its own, in a place where it can stay.
2. In Blender, open **Edit > Preferences > Asset Libraries**.
3. Click **+** (**Add Asset Library**). If Blender asks which kind, choose
   **Add Local Asset Library**.
4. Choose the folder you unzipped. It is the one that holds
   `blender_assets.cats.txt`.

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
  - **Weight** — the weight recorded for the item, in kilograms.
  - **Power** — the electrical power recorded for the item, in watts.
  - **Finish** — the finish recorded for the item, such as its colour or coating.
  - **Connection** — the kind of connection the item makes, where one is recorded.
  - **Connections** — the names of the item's connection points. A straight has `end_a` and `end_b`, its two ends. A corner block has the names of its faces, such as `+x` or `-z`, so `+x` is the name of a face here, not a direction after a name.
  - **Joint hardware** — the hardware recorded for joining the item to another item.
  - **Estimated** — the parts of the record that were estimated rather than taken from a published source, listed by their internal names (explained below).
  - **Not published** — the values the maker does not publish, where that is recorded.
  - **Not recorded** — the values that are not in the record yet.
  - **Source** — where the record's information came from, shown once for each source.
  - **Load document** — the maker's document with the load figures, named in the row, with a button that opens that document in the web browser, shown when the record has one. Nothing is loaded into Blender, and the project itself gives no load figures.
  - **Notice** — a warning about the selected item, shown at the end when there is one.

  The names the **Estimated** row can show mean:

  - `extent` — the item's overall extent.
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
  - `extent_default` — the centre of a corner block, taken as the middle where the record gives no extent.
  - `end_plate` — the plate at the end of the item.
  - `end_plate_bar` — the bar on the end plate.
  - `bolt_centres` — the distance between the centres of the bolt holes.
  - `bolt_centres_vertical` — the vertical spacing when the bolt holes on chamfered side plates form a rectangle.
  - `bolt_hole` — a bolt hole.
  - `cross_od` — the diameter of the cross tubes and end frames.
  - `diagonal_run` — the distance that a diagonal runs along the truss.

  Every model is simplified. Frame and brace layouts are marked as estimates.
  Braces and uprights use the recorded brace diameter. A corner block has
  a frame drawn as twelve round tubes of the chord diameter. Where the record
  gives a cross tube diameter, the cross tubes on faces without diagonals and
  the round end frames of a straight use it.

  On straights with inset, chamfered plates the four chords are open at both
  ends. The standard mesh uses the recorded chord wall thickness. The braces
  and rectangular end members fit around the chord openings. Side uprights
  also fit around cross tubes of the same diameter as the chords. Plates
  may stand vertically or run across the top and bottom. Where present,
  rear flanges follow their inner edges. Small edge radii are omitted.

  The standard mesh of a straight with welded receivers also has open
  chords. Each receiver has a tapered bore, one or two recessed bands and
  a pin hole running diagonally inwards. The bore taper, ring profiles and
  shoulder are approximate. Loose connectors, pins and clips are omitted.
  The plan shows the top tube of each end frame. Snapping uses the nominal
  length and places the end faces together. It omits any assembly gap.

  All other tubes are solid with closed ends. The simple mesh always uses
  solid chords.

  The panel boundaries can start further in than the end frames when the
  record gives a brace inset. Otherwise they start at the frame centres.
  Panels are evenly spaced unless the record gives individual panel
  boundaries. With opposed diagonals the first brace rises on one side
  and falls on the other. Otherwise both sides start by rising unless
  the record gives a downward start. On a series with alternating
  cross tubes, each tube joins the two peaks or the two valleys at that point.
  Other series have pairs of cross tubes at every bend, every second bend
  from the start, or every third bend counting outwards from a pair in the
  middle. The plan symbol shows only the top tubes. A diagonal runs from corner to
  corner of its panel unless the record gives a run centred in the panel.
  A measured run can extend into the next panel at the chord axis. Braces inside the truss are drawn only where the record
  gives their places, and the bracing of a corner block is not drawn at all.
  Connection plates are drawn where the record gives a plate thickness, and the
  frame stands behind them. The plate is a ring or two bars, with holes where
  the record gives their centres and size. Where a recess is recorded, the
  bars follow the round ends of the chords and step down towards the opening.
  On these straights, flat returns along the sides and rectangular members
  across the opening replace the round end frame. Their depth is estimated
  from the cross tube diameter. The plan symbol keeps the bar footprints.
  Bars without a recess or chamfer are rectangular. Welds and bolts are omitted.
  The chords of a model stop behind a plate
  that covers their ends. In a corner block every tube of the model
  runs to a face of the block or stops behind a plate, so tube ends show on the
  sides without a plate. Which tubes of a maker's block run through, and which
  stop between them, is not drawn. Where plates are drawn and a block is larger
  on a side without a connection than the section of the truss that joins it,
  the tubes across on that side stand in line with the chords of that truss, and
  the tubes along that direction run on to the face. What a piece lists as
  estimated is not the maker's figure, and its record says what the figure rests
  on. Every other size and weight of the record is one the maker printed. A
  number of brace panels may have been counted on the maker's drawing or
  picture; the notes of the piece then say so.
- **Selection Summary** counts the selected pieces and totals their weight and
  power.
- **Connect** moves selected pieces onto open ends of other pieces. Two ends
  count as a match only when both name the same maker and the same connection
  system. **Allow mismatch** lets a piece snap to another end, with a warning.

  Turn a piece roughly the way it should sit before you connect it. A joint has
  two positions for truss that is not square, and for truss whose connection
  plates have bars on two sides only, which meet bar on bar. Other square truss
  has four. Of those positions, Connect takes the one that tips the piece least
  from the way you placed it: a piece placed upright stays as upright as the
  joint allows, and a piece with four positions placed on its side stays on its
  side. A piece with two positions can only sit the way up of the end it goes
  to, or the other way up. Where the end of the piece, or the end it goes to,
  stands within 20° of the vertical, no side is up, and Connect takes the
  position that turns the piece least. A piece with four positions copied from
  the other slope of a roof leans the wrong way for the new slope: turn it to
  the new slope before you connect it, or it can end a quarter turn out. Connect
  does not know which positions the maker allows.
- **Standard** and **Simple** switch between the full and the simple model. In
  Simple a straight is its chords alone and a corner block is a plain box, so
  corner blocks with different connections look alike. The inspector's
  **Connections** row tells them apart.
- **Refresh Selected** and **Refresh All** bring pieces up to the newest
  version in the installed library, without moving them.

A material you give a placed piece belongs to that piece. It is kept when you
switch detail or refresh.

## Use a newer library

1. Remove the old library folder and unzip the newer one in its place.
2. Save and reopen any scene that is open.

## Limits of this version

- Pieces joined into one object count as one piece.
- A piece with an Array, Mirror or Geometry Nodes modifier, a piece whose
  parent instances it on its vertices or faces, and a piece inside an instanced
  collection are flagged in the summary. The weight may be incomplete.
- The summary does not see gear that another object places with its Geometry
  Nodes or with a particle system.
- Connect does not remove animation. A piece with location keyframes moves
  back at the next frame change. Remove the keyframes before you connect it.
- Connect moves each selected piece on its own, onto the nearest open end of a
  piece that is not selected. Pieces selected together are not joined to each
  other. Select only the piece or pieces you want moved. Selecting two pieces of
  a chain that is already joined can pull it apart. **Undo** brings it back.
- The add-on cannot change a piece that was linked, or linked and given a
  library override. Make it local first, with **Object > Relations > Make
  Local**.

## Rigging

Weights are totals of catalog figures. A qualified person must check any rigging.
