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
  piece; it does not change how the piece looks. The **Source** rows name every
  document that the record of the piece's series lists as a source; a figure of
  the piece need not come from each of them.

  Every model is simplified. The layout and the member sizes of frame and
  bracing are listed as estimated on every piece: every brace, upright and cross
  member of a straight is drawn at the brace diameter of the record, and the
  frame of a corner block as twelve round tubes of the chord diameter, whatever
  the maker draws. Where the record gives a diameter for the cross tubes, the
  cross tubes of the faces without diagonals and the end frames of a straight
  are drawn at it instead, as round tubes whatever shape the maker's are. Every
  tube of a model is solid and has flat closed ends. A wall thickness in the
  record is not drawn, and a tube end that shows open on the maker's part shows
  closed on the model. The panels of a straight are spaced evenly between its
  end frames, wherever the maker's uprights stand. The first diagonal of a face
  leans the same way on every piece, whichever way the maker's first diagonal
  leans. A diagonal runs from corner to corner of its panel unless the record
  says how far it runs along the truss; then it is drawn that long, in the
  middle of its panel. Where the record divides a straight into bays, a full
  frame stands at every bay boundary, made of round tubes like the end frames
  and as thick as they are, whatever shape the maker's are, and the bays are all
  equally long. The members across the top and the bottom inside a bay are drawn
  only where the record gives their diameters, at those diameters. Where the
  record says how far a diagonal's foot stands from a frame, it stands that far
  from it at every frame, instead of in the corner of its panel. Braces inside
  the truss are drawn only where the record gives their places, and the bracing
  of a corner block is not drawn at all. Connection plates are drawn where the
  record gives a plate thickness, and the frame stands behind them. Where the
  record also says on which two sides the bars of the plate are, the plate is
  drawn as those two bars, plain and flat, reaching to the edges of the section,
  with the bolt holes where the record gives their centres and size. Where it
  says that the plate is four corner parts, the plate is drawn as four flat
  parts, one in each corner of the section, each with its corner cut clear of
  the chord, and with the bolt holes where the record gives their centres and
  size. Otherwise it is a plain ring, whatever shape the maker's plate has. A
  maker's bars may stop short of the edges of the section, have cut corners or a
  leg turned back into the truss: none of that is drawn, and neither are welds
  and bolts. A strip along the long edge of a maker's corner part is not drawn
  either. The two holes of a corner part are drawn side by side, in a level row
  on every upright face and in a row along y on +z and -z, whichever way the
  maker turns them. The chords of a model stop behind a plate that covers their
  ends. A maker's chords may run on to the end of the truss, or to the face of a
  corner block, beside the bars and show there as open tube ends; the model does
  not show that. The chords of a straight run on to its end between the four
  corner parts, as closed round tubes. In a corner block the tubes stop behind
  such a plate as behind any other, unless the record says along which direction
  the tubes of the block run through. Then those are drawn on to the face at
  both ends, between the parts where there is a plate, as closed round tubes
  whose ends show, and the others end inside them. In a corner block whose
  record does not say it, every tube runs to a face of the block or stops behind
  a plate, so tube ends show on the sides without a plate. Where the record says
  it, every other tube ends inside the through tubes it meets, as a maker welds
  it to their sides, and no end of it shows; only on a side without a connection
  where the block is larger than the section of the truss that joins it do the
  tubes along that direction still run on to the face. Which tubes of a maker's
  block run through, and which stop between them, is drawn only at a plate of
  four corner parts, and only where the record says it. Where plates are drawn
  and a block is larger on a side without a connection than the section of the
  truss that joins it, the tubes across on that side stand in line with the
  chords of that truss, and the tubes along that direction run on to the face.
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
- **Selection Summary** counts the selected pieces and totals their weight and
  power.
- **Connect** moves selected pieces onto open ends of other pieces. Two ends
  count as a match only when both name the same maker and the same connection
  system. **Allow mismatch** lets a piece snap to another end, with a warning.

  Turn a piece roughly the way it should sit before you connect it. A joint has
  two positions for truss that is not square, and for truss whose connection
  plates have bars on two sides only, which meet bar on bar. Other square truss
  has four. Where each row of its plates has a second, inner pair of bolt holes,
  the inner holes of the two plates meet in two of the four positions only: the
  same way up as the end the piece goes to, and the other way up. The outer ones
  meet in all four. Of those positions, Connect takes the one that tips the
  piece least from the way you placed it: a piece placed upright stays as
  upright as the joint allows, and a piece with four positions placed on its
  side stays on its side. A piece with two positions can only sit the way up of
  the end it goes to, or the other way up. Where the end of the piece, or the
  end it goes to, stands within 20° of the vertical, no side is up, and Connect
  takes the position that turns the piece least. A piece with four positions
  copied from the other slope of a roof leans the wrong way for the new slope:
  turn it to the new slope before you connect it, or it can end a quarter turn
  out. Connect does not know which positions the maker allows. - **Standard**
  and **Simple** switch between the full and the simple model. In Simple a
  straight is its chords alone, drawn as square bars set on edge. Seen from its
  end, a bar is as thick from corner to corner as the round tube of the full
  model and stands nowhere outside it, so a chord can look thinner. A corner
  block is a plain box, so corner blocks with different connections look alike.
  The inspector's **Connections** row tells them apart.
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
