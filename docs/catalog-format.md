# The format of a record

One file holds one series: `catalog/<category>/<brand_id>/<series>.toml`. It is
a plain text file in the TOML format. A line is `key = value`. Text stands in
quotes, numbers and `true` or `false` do not, a list stands in `[ ]` and a
small table in `{ }`, on one line. A `#` starts a comment.

The format is made for truss. Only box truss gets a model today.

How to add a series, step by step, is in [CONTRIBUTING.md](../CONTRIBUTING.md).

## Starter file

A whole series with one straight. The maker and every figure are invented. Save
it as `catalog/truss/example/sq333.toml` and `validate` accepts it as it is.
Then change the folder, the file name, the IDs and every value.

```toml
schema = 1

[series]
id = "example.sq333"
brand = "Example"                      # spelled as in catalog/rankings.toml, if it is listed there
brand_id = "example"                   # the folder name
name = "Square 333"
category = "truss"                     # the folder above that
profile = "box"
connection_system = "example-plate-333"  # our short name for what joins to what, with the size in it
connection_system_published = "Plated" # the maker's own name for it
cross_section_reference = "outside"    # width and height are outside sizes
width = { mm = 333.0, published = "333 mm", source = "ds", page = "1" }
height = { mm = 333.0, published = "333 mm", source = "ds", page = "1" }
chord_od = { mm = 44.0, published = "44 mm", source = "ds", page = "1" }
chord_wall = { mm = 3.0, estimated = true, basis = "measured on the end view of the drawing, ds page 1; no wall is printed" }
brace_od = { mm = 18.0, published = "18 mm", source = "ds", page = "1" }
diagonal_faces = "all"
load_document = { source = "ds", page = "2" }   # where the load tables are; never the figures

[[source]]
key = "ds"
url = "https://example.invalid/square-333.pdf"
title = "Square 333 data sheet"
edition = "2030-01"
retrieved = "2030-02-01"               # the day you read it
access = "open"

[[product]]
id = "example.sq333.1500"
kind = "straight"
name = "1.5 m straight"
part_numbers = ["EX-1500"]
length = { mm = 1500.0, published = "1.5 m", source = "ds", page = "1" }
weight = { kg = 12.5, published = "12.5 kg", published_alt = "27.6 lbs", source = "ds", page = "1" }
brace_panels = 3                       # counted on the drawing
status = "draft"
status_reason = "new entry, waiting for a second reader"
rev = 1
notes = "Brace panels counted on the drawing on page 1."
```

Fuller examples:

- [`tests/fixtures/catalog/truss/test/box.toml`](../tests/fixtures/catalog/truss/test/box.toml),
  invented, with a corner block;
- [`catalog/truss/tomcat/ld12-plated.toml`](../catalog/truss/tomcat/ld12-plated.toml),
  a real series.

## The file

| Key | What it is | Needed | Value |
|-----|------------|--------|-------|
| `schema` | the version of this format | yes | the integer `1` |
| `series` | the table `[series]`, facts shared by all pieces | yes | one table |
| `source` | a `[[source]]` table for each document | yes, for any published figure | tables |
| `product` | a `[[product]]` table for each piece | one for each piece | tables |

A key that is not in this reference is an error.

## A quantity

A size or a weight is a small table. It holds the SI value and where that value
comes from.

A figure the maker prints:

```toml
weight = { kg = 12.5, published = "12.5 kg", published_alt = "27.6 lbs", source = "ds", page = "1" }
```

A figure that had to be measured or worked out:

```toml
chord_wall = { mm = 3.0, estimated = true, basis = "measured on the end view, ds page 1; no wall is printed" }
```

| Key | What it is | Needed | Value |
|-----|------------|--------|-------|
| `mm` | a length in millimetres | the one the quantity calls for | number above zero |
| `kg` | a weight in kilograms | the one the quantity calls for | number above zero |
| `w` | power in watts | the one the quantity calls for | number above zero |
| `published` | the figure exactly as the maker prints it; for commas, points and spaces in it, see below | unless estimated | text: a number and a unit |
| `published_alt` | a second figure the maker prints for the same thing | no | text: a number and a unit |
| `source` | the `key` of the document | unless estimated | text |
| `page` | where in the document | unless estimated | text, in quotes: `"1"`; for a web page, the heading or part number where the figure stands |
| `estimated` | the value is not the maker's figure | if so | `true`; `false` when left out |
| `basis` | what an estimate rests on | if estimated | text |

An estimated quantity has no `published` or `published_alt`.

**The text of a figure** is one number and one unit, such as `"1.5 m"`,
`"1,234 mm"`, `"17 3/8 in"`, `"1' 6\""` or `"44 lbs"`. The units are `mm`,
`cm`, `m`, `in`, `inch`, `inches`, `"`, `ft`, `foot`, `feet`, `'`, `kg`, `kgs`,
`lb`, `lbs` and `W`. The marks `′` and `’` also mean feet, and `″` and `”`
mean inches. Leave out words such as "approx". An
inch mark inside the quotes needs a backslash before it: write `"17\""` where
the maker prints 17". Without it `validate` says that it cannot read the file.

Keep a decimal comma when the maker gives exactly two decimal places,
as in `"0,37 m"` or `"1,50 kg"`. With one or three decimals after a comma,
write a point instead: `"1.5 kg"` where the maker prints 1,5 kg. A comma before
a group of three digits separates thousands, so `"1,500 mm"` means 1500 mm.
Where the maker separates thousands with a point or a space, as in 2.000 mm or
2 000 mm, leave the mark out: `"2000 mm"`.

**The SI value must agree with the text.** `published` may differ from the value
by 0.05 mm, 0.005 kg or 0.5 W at most. Convert with 1 in = 25.4 mm,
1 ft = 304.8 mm and 1 lb = 0.45359237 kg, and write kilograms with three
decimals: `100 lbs` is `45.359`. If `validate` says that the value does not
match the published figure, first see that commas, points and spaces are written
as said above. Then work the value out again with these numbers; do not change
the figure itself.

`published_alt` may differ a little from the value, because makers round it. One
step is 1 in its last printed digit: 1 kg for `4 kg`, 0.1 lb for `9.3 lbs`. More
than half a step gives a warning, a whole step or more an error.

If `validate` reports an error here, first see that the figure with the finer
step is in `published`: of 9.3 lbs and 4 kg that is `9.3 lbs`. If the error stays,
leave `published_alt` out. Say in `notes` what is printed, and name the
disagreement in `status_reason`.

This is for one figure printed in two units. If two documents or two pages give
different figures and you cannot tell which is right, list a product's fact as
`not_recorded` instead, with a note, see [What is missing](#what-is-missing). A
series has no `not_recorded`: ask in the issue or the pull request which figure
to enter.

## Names that are never changed

Choose these with care. If in doubt, ask in the issue first.

A product ID has 40 characters at most, with the brand, the series and both
points. Count your longest one before you make the folder. If it is too long, ask
in the issue which part to shorten.

- `brand_id`: first look for the maker in the folders under `catalog/`, then in
  the open pull requests, where **Files changed** shows the folder after
  `catalog/truss/`. Use the one you find, such as `tyler` for Tyler Truss. For a
  maker in neither place, write its whole name in lowercase with a hyphen for
  each space, such as `example-truss`; ask in the issue before you use anything
  shorter. If [`rankings.toml`](../catalog/rankings.toml) spells the maker
  another way for another kind of gear, ask first too.
- The series, which is also the file name: the maker's short name of the series
  in lowercase. Add the size, and the connection where the maker sells more than
  one, only if the short name does not show them already. Examples are `h30v`,
  `ld12-plated` and `standard12-bolt`. Pieces with another section or another
  connection are another series.
- The last part of a product `id`: the maker's whole part number in lowercase.
  Leave out only a beginning that stands for the maker or repeats the name of
  the series. Write `-plus` for `+` and a hyphen for any other sign. Most series
  in the catalog do so: `prolyte.h30v.l025` is part number H30V-L025,
  `tomcat.ld12-guardian-plus.1212-c6g-plus` is TC 1212-C6G+ and
  `applied.ap12-plated.11-12-030` is 11-12-030. If the maker prints no part
  number for a straight, use its length in millimetres, such as `1500`; for
  another piece, ask.
- `connection_system`: give two series the same name only where the maker says
  that they join. Otherwise give each its own name, with the size in it, such as
  `standard-bolt-12` and `standard-bolt-16`.

## `[series]`

In "Needed", "yes" means that `validate` reports an error without it, and "warns"
that it reports a warning. See [What is missing](#what-is-missing) for the way
round both.

| Key | What it is | Needed | Value |
|-----|------------|--------|-------|
| `id` | the ID of the series | yes | `brand_id.series`, lowercase letters, digits, hyphens |
| `brand` | the maker's name | yes | text without `/` or `:`; spelled as in [`rankings.toml`](../catalog/rankings.toml) if listed there; a listed name with a `/` cannot be entered yet, so ask first; one brand has one `brand_id` in the whole catalog, whatever its capital letters |
| `brand_id` | the brand in IDs and folder names | yes | lowercase letters, digits, hyphens; the file's folder; one `brand_id` has one `brand` name, spelled the same in every file |
| `name` | the name of the series | yes | text without `/` or `:` |
| `category` | the kind of gear | yes | the folder above `brand_id`; a table name of `rankings.toml` |
| `profile` | the shape of the section | yes | `box`, `triangle`, `ladder`, `pre-rig` or `other` |
| `connection_system` | our short name for what joins to what | yes | lowercase letters, digits, hyphens |
| `connection_system_published` | the maker's own name for it | yes | text |
| `joint_hardware` | what a joint takes | no | text |
| `finishes` | the finishes offered | no | list of text |
| `cross_section_reference` | what `width` and `height` measure | yes | `outside`, or `centres` for chord centre to chord centre |
| `width` | width of the section | yes | quantity in `mm`, never estimated; for a box, the outside width is at least twice `chord_od` |
| `height` | height of the section | yes | quantity in `mm`, never estimated; for a box, the outside height is at least twice `chord_od` |
| `chord_od` | outside diameter of a chord | yes, for a box | quantity in `mm`; not estimated with `centres` |
| `chord_wall` | wall of a chord | warns, for a box | quantity in `mm`; with `corners`, below half of `chord_od`, and it opens the tube ends (see Corner parts below) |
| `brace_od` | diameter of a brace | yes, for a box | quantity in `mm`; with receivers, and with `corners` and `chord_wall`, not above `chord_od` |
| `brace_wall` | wall of a brace | no | quantity in `mm` |
| `brace_pitch` | length of one brace panel along the truss, that is, of one diagonal | no | quantity in `mm` |
| `brace_verticals` | straight members across the faces that have diagonals | no; not with `frame_every` | `true` or `false` |
| `diagonal_faces` | which faces have diagonals | warns, for a box | `all`, `all-opposed`, `sides` or `top-bottom` |
| `cross_tubes` | arrangement of cross tubes on a straight | optional with `diagonal_faces = "sides"`; not with `frame_every` | `alternating`, `paired-every-second` or `paired-every-third` |
| `diagonal_run` | how far a diagonal runs along the truss | no; not with `frame_every` | quantity in `mm` |
| `brace_inset` | distance along x from each end to the nearest panel boundary | no, straights only; not with `frame_every` | quantity in `mm`, above zero and below half the length of every straight |
| `frame_every` | number of brace panels from one full frame to the next, where full frames divide a straight into bays | no | whole number, 2 or more; `brace_panels` is a multiple of it; a panel is longer than a cross tube is thick (`cross_od`, else `brace_od`) |
| `bay_top_od` | diameter of the members across the top inside a bay | no; needs `frame_every` and `diagonal_faces = "sides"` | quantity in `mm`, not above `chord_od`; the drawn tube stands clear of the end frames, the full frames and the next member (see below) |
| `bay_bottom_od` | the same across the bottom | no; needs `frame_every` and `diagonal_faces = "sides"` | quantity in `mm`, with the same limits as `bay_top_od` |
| `diagonal_foot` | distance along the truss from a frame to the foot of a diagonal, centre line to centre line | no; needs `frame_every` | quantity in `mm`, shorter than a panel |
| `cross_od` | diameter of cross tubes, of the full frames inside a straight, and of end frames where those are round | no | quantity in `mm`, not above `chord_od` |
| `receiver_rings` | recessed bands that identify the welded receiver | with receivers | 1 or 2 |
| `receiver_length` | depth from the end face to the chord | with receivers | quantity in `mm` |
| `receiver_od` | outside diameter over the lands | with receivers | quantity in `mm`, up to `chord_od` |
| `receiver_bore` | clear diameter at the mouth | with receivers | quantity in `mm`, below `receiver_od` and at most the chord bore |
| `pin_offset` | distance along x from the end face to the pin axis | with receivers | quantity in `mm` |
| `pin_hole` | diameter of the outer opening for the pin | with receivers | quantity in `mm`, up to half `receiver_bore` |
| `pin_exit` | diameter of the opening facing the centre of the truss | with receivers | quantity in `mm`, up to `pin_hole` |
| `end_plate` | thickness of a connection plate; without it no plate is drawn | no | quantity in `mm`, less than half the length of every straight, and less than half the size of a block on each axis that has a way |
| `end_plate_bars` | on which sides of the section the plate has bars; `all`, or leaving it out, gives a closed ring; `corners` is a plate of four separate parts, one in each corner | no; needs `end_plate` | `all`, `sides`, `top-bottom` or `corners` |
| `end_plate_bar` | width of one bar; for `corners`, how far a part reaches along the sides of the section from its corner | with `corners`; needs `end_plate` | quantity in `mm`, not above half the section; for `corners`, above (1 + √2) / 2, about 1.21, times `chord_od` |
| `end_plate_recess` | how far the inner flat part of each side bar stops short of the top and bottom of the section | optional with `end_plate`, `end_plate_bars = "sides"` and `chord_od` | quantity in `mm`, above zero and below half of `chord_od` |
| `end_plate_inset` | gap from the section boundary to the outer edge of each bar | with chamfered plates | quantity in `mm` |
| `end_plate_height` | full span of each bar along its long edge, centred on the section | with chamfered plates | quantity in `mm`, up to the section dimension along the bar |
| `end_plate_chamfer` | length cut off along each edge at the two outer corners of each bar | with chamfered plates | quantity in `mm` |
| `end_plate_return` | depth of the flange behind the inner edge of each bar; with `corners`, of the strip behind the long edge of each corner part | required for chamfered side bars; optional for chamfered horizontal bars, with `end_plate_recess` and with `corners` | quantity in `mm`; with `corners`, at most 0.84 × `chord_od` in a block, see Corner parts below |
| `end_frame_depth` | depth of each rectangular end frame member along the truss | with chamfered plates | quantity in `mm` |
| `end_frame_width` | width of a frame member seen end on | with chamfered plates | quantity in `mm`, up to `chord_od` |
| `end_frame_alignment` | frame members flush with the outside of the section or centred on the chords | with chamfered plates | `outside` or `centres` |
| `block_frame_depth` | depth of a frame member along the through tubes of a block, where it is not `end_frame_depth` | no; needs chamfered plates; blocks alone | quantity in `mm` |
| `block_frame_width` | width of a frame member of a block seen end on, where it is not `end_frame_width` | no; needs chamfered plates; blocks alone | quantity in `mm`, up to `chord_od` |
| `block_end_chamfer` | the corner cut of the bars between the ends of the through tubes of a block, where it is not `end_plate_chamfer` | no; needs chamfered plates; blocks alone | quantity in `mm` |
| `bolt_centres` | distance between bolt hole centres; where a corner part has two holes, between the outer ones | no; needs `end_plate` | quantity in `mm` |
| `bolt_centres_inner` | distance between the centres of the two inner holes of a row, where each corner part has two holes | no; needs `end_plate_bars = "corners"` and `bolt_centres` | quantity in `mm`, smaller than `bolt_centres` by more than twice `bolt_hole`, so that the two holes of a part do not touch |
| `bolt_hole` | diameter of a bolt hole | no; needs `end_plate` and `bolt_centres` | quantity in `mm`; the holes must lie in the bars or corner parts |
| `load_document` | where the maker's load tables are, never a figure from them | warns | `{ source = "ds", page = "2" }` |
| `not_published` | what the maker does not publish | no | list of names |

With `end_plate_recess`, the outer ends of each bar curve around the chords
with the same radius as the chords. Each bar must be at least as wide as
`chord_od`. If `end_plate_bar` is omitted, its width defaults to `chord_od`.
The whole of each bolt hole must fit strictly between the rounded ends,
more than one chord radius from the top and bottom of the section.
On a straight, flat returns stand behind the outer and inner edges of
the bars. They are as deep as the diameter of the cross tubes. Give
`end_plate_return` where the inner returns have a different depth.
`end_plate` and `end_plate_return` together must be less than half the
length of every straight in the series.

**Welded receivers.** Use the seven receiver and pin fields together
on a series of straights with open chords and radial pin holes at 45°.
Give `chord_od`, `chord_wall` and `brace_od`. Leave out `end_plate`.
The pin opening must fit entirely between 35% and 90% of the receiver
length to clear the identification band and shoulder. The bore taper,
band profiles and weld bevel are estimates. The loose connectors, pins
and clips belong in `joint_hardware`.

Give at least two `section_braces` positions in increasing order.
The first and last locate the end frames. Each frame must clear its
receiver by at least half the frame tube diameter, measured to the
tube centre. Leave space between the two frames and keep the panel
boundaries and measured runs between their centres.

**Chamfered plates.** For a series with exposed chord ends and bars with cut
corners, give the fields from `end_plate_inset` through `end_frame_alignment`
together.
They need `end_plate`, `end_plate_bar`, `bolt_centres`, `bolt_hole`, `chord_od`
and `chord_wall`. The wall must be thinner than the chord radius.
Leave out `end_plate_recess`.

- With `end_plate_bars = "sides"`, `end_plate_height` runs vertically.
- With `end_plate_bars = "top-bottom"`, the same profile is turned a quarter
  turn. Measure `end_plate_height` across the section and `end_plate_inset`
  down from the top. Omit `end_plate_return` for flat bars without a flange.

The bars must meet the frame and leave a gap between them. The 45° cuts
must clear the chords and leave part of each edge intact. An inner return
is as thick as the plate and must fit behind it up to the frame.
The whole of each bolt hole must clear the cut,
the other edges, the return and the frame behind it. The plates, returns
and frames at opposite ends must leave space between them.

**Blocks with chamfered plates.** A corner block in such a series needs
`end_plate_bars = "sides"` and `through = "x"` or `"y"`, also without a `size`.
A block with top and bottom bars is refused for now. The sides where the
through tubes end are the end sides. The other two upright sides are the long
sides. Three series fields are for blocks alone, for a maker whose blocks
differ from the straights: `block_frame_depth`, `block_frame_width` and
`block_end_chamfer`. Where one is left out, the straights' figure holds.

The model of such a block is this.

- Four tubes run along `through` from face to face, open at both ends. Across,
  each touches the back of the plate of its side, or stands at the face where
  the side has no way.
- A frame of flat members stands at each end of the tubes, with or without a
  plate there. Its outer face is one plate thickness inside the tube ends.
- An end side with a way has two upright bars, with `block_end_chamfer`, their
  front level with the tube ends. The leg behind each bar ends on the frame.
- A long side with a way has two upright bars side by side, with
  `end_plate_chamfer`, lying on the tubes. The leg behind each bar is cut to the
  round of the upper and lower tube.
- The top or bottom with a way has the same bars, lying on the tubes and running
  across them. A truss joins there with its bars running the same way.

`validate` holds a block that has a `size` to these rules. The sizes are
measured from the origin, with `extent` where it is given.

- Each long side, the top and the bottom, less its plate where it has a way, is
  half the section from the origin, within 0.25 mm.
- Each end side, less one plate thickness whether or not it has a way, is at
  least half the section width less 0.25 mm from the origin.
- An end side with a way meets the rules of a straight's end, with the block's
  own frame width and cut.
- Where a side is a little short of the section, the tubes move in with it, and
  so do the bars on the end sides; bars whose top or bottom that side is are
  lower by as much. The rules on the bars, their holes and their cuts judge them
  where they are drawn.
- On the long sides, the top and the bottom, the bolt holes stand clear of the
  through tubes and the bars reach them: half of `bolt_centres` plus half of
  `bolt_hole` is less than, and half of `end_plate_height` more than, the
  distance from the middle to the inner edge of the tubes (half the section
  height for a long side, half the width for the top and bottom, less
  `chord_od`). For the holes, that edge is where the nearer of those tubes is
  drawn: further in by what a side there is short of the section, further out by
  what both sides there are longer than it.
- A leg behind one of those bars stays clear of the tubes of the opposite side.
- The bolt holes of the bars on the long sides, the top and the bottom stand
  clear of the uprights at the ends. The legs behind those bars stand clear of
  the frame at each end, or of the leg of an end with a way where that is
  deeper, and clear the corner cut.
- With a way on the top or bottom, `end_plate_height` is not above the section
  width.
- The frames, plates and legs of opposite sides leave room between them.
- With ways on two neighbouring sides along the tubes, `end_plate_return` is at
  most 0.84 × `chord_od`.

For rectangular bars, omit `end_plate_recess`, the seven fields above and the
three block fields.

**Corner parts.** With `end_plate_bars = "corners"` the plate is four flat
parts. Give `end_plate_bar` with it.

A block with corner parts is hardly smaller than the trusses that join it.
Where a way's truss joins across an axis, each side on that axis, less its plate
where it has one, is at least half the truss section from the origin, less
0.207 × `chord_od` (half a chord's diameter times √2 − 1). With `through`, where
a way lies along it, a side across it is at least that half section less 0.1 mm;
with `chord_wall`, the through tubes beside a side that is short by no more than
this stay on the section. On a side without a way they then stand up to that
much outside the published size.

- `end_plate_return` adds a strip behind the long edge of each part. The strip
  is as thick as the plate, flush with that edge and square to the plate, and
  runs that far behind the plate's inner face. It is one solid with the part.
  It needs `end_plate` and counts for blocks as well as straights. On a
  straight it is no deeper than the cross tube it ends on is thick (`cross_od`,
  else `brace_od`). In a block it is at most 0.84 × `chord_od`: beyond that
  the strips of two neighbouring faces run through each other. `end_plate` and `end_plate_return` together are less than half the length of
  every straight, and less than half the size of a block on each axis that has
  a way. The bolt holes stand clear of the strips, and no member inside a
  straight, apart from its end frames, meets one.
- `chord_wall` opens tube ends. The chords of a straight are then open from end
  to end, and the members that end on them are cut to fit their outside. In a
  block, the tubes along `through` are open from face to face and the tubes
  across them end on their outside; a block without `through` keeps closed
  tubes. Without `chord_wall` all tubes are closed.

## `[[source]]`

All of these are needed.

| Key | What it is | Value |
|-----|------------|-------|
| `key` | the short name the quantities use | text, once in the file |
| `url` | the address of the document | text starting `https://` |
| `title` | the title of the document | text |
| `edition` | edition or date printed on it | text; `"undated"` if it has none |
| `retrieved` | the day you read it | `"YYYY-MM-DD"` |
| `access` | can anyone read it | `open`, or `registration` for a free registration open to anyone |

## `[[product]]`

| Key | What it is | Needed | Value |
|-----|------------|--------|-------|
| `id` | the ID of the piece, never renamed or reused | yes | `brand_id.series.model`, lowercase letters, digits, hyphens, 40 characters at most |
| `kind` | what the piece is | yes | `straight` or `junction` (a corner block) |
| `name` | the name of the piece | yes | text; the asset is called this name, a comma, the brand and the series name; that must be unique, 120 characters at most |
| `part_numbers` | the maker's part numbers | no | list of text |
| `length` | length of a straight | yes, straight only | quantity in `mm`, never estimated |
| `size` | outside size of a corner block | yes, junction only | `{ x = ..., y = ..., z = ... }`, each a quantity in `mm`, never estimated, and at least twice `chord_od` once the plates of the ways on that axis are taken off |
| `extent` | distance from the point where the centre lines of the joined trusses meet to a face, where that is not half the size | no, junction only | quantities in `mm` named `+x` `-x` `+y` `-y` `+z` `-z`; the two on an axis add up to the size |
| `ways` | the faces that take a truss end | yes, junction only | list of 2 to 6 different faces, such as `["+x", "-y"]` |
| `brace_panels` | number of brace panels on one face: count the diagonals from end to end, one diagonal is one panel (a V is two); say in `notes` where you counted them | warns, box straight | whole number, 1 or more |
| `panel_nodes` | estimated positions of the panel boundaries along x from the start end | optional on a straight with `brace_panels` and `notes`; not with `frame_every` | list of `brace_panels + 1` numbers in mm, strictly increasing and strictly inside the length |
| `panel_run` | measured run along x between the chord axes for each diagonal, centred in its panel | optional with `panel_nodes`; not with `diagonal_run` or `frame_every` | positive number in mm, estimated; the centre line of no diagonal reaches past an end of the straight, or with receivers past an end frame, so leave room for the thickness of the brace |
| `first_diagonal` | direction of the first diagonal from the start end | straight only, optional with `diagonal_faces = "sides"` | `up` or `down` |
| `section_braces` | places of braces inside the truss, from the start end; say in `notes` what you measured them on | no, straight only | list of numbers in mm, inside the length |
| `through` | the axis along which the tubes of a block run through from face to face | junction only; needs `end_plate_bars = "corners"` or chamfered plates; a block with chamfered plates needs it | `x`, `y` or `z`; with chamfered plates `x` or `y` |
| `side_braces` | braces in the long sides of a block; say in `notes` what you measured them on | no, junction only; needs `through` of `x` or `y` and `chord_wall` | list of `{ side = "+y", low = 90.0, high = -90.0 }`, see below |
| `section_directions` | direction as y increases, one per position in `section_braces` | optional instead of `first_section_brace` | list of `"up"` or `"down"` |
| `first_section_brace` | direction of the first brace inside the truss as y increases | optional on a straight with `section_braces` | `up` or `down` |
| `weight` | weight of the piece | yes | quantity in `kg`, never estimated |
| `power` | power it draws | no | quantity in `w` |
| `status` | how far it has been checked | yes | `draft`, `checked` or `approved` |
| `status_reason` | why it is a draft | give one on every draft; `validate` asks for it only where a [missing fact](#what-is-missing) needs it, and otherwise the coverage page says `no reason given` | text |
| `rev` | revision of the record | yes | whole number, 1 or more |
| `discontinued` | the maker no longer sells it | no | `true` or `false` |
| `not_published` | what the maker does not publish | no | list of names |
| `not_recorded` | what the maker prints and the record leaves out | no | list of names; needs `notes` |
| `notes` | what a reader should know, in your own words | required with `not_recorded` or `panel_nodes`. Also give them where `brace_panels` or `section_braces` were counted or measured | text |

A straight may not have `ways`, `size`, `extent`, `through` or `side_braces`. A junction may
not have `length`, `brace_panels`, `panel_nodes`, `panel_run`, `first_diagonal`, `section_braces`,
`section_directions` or `first_section_brace`.

**Braces in a block.** A long side of a block is a side along its through
tubes, other than the top and bottom: with `through = "x"` the sides `+y` and
`-y`. Each entry of `side_braces` is one brace in such a side. `low` and `high`
are places on the through axis, in mm from the origin of the block: where the
centre line of the brace meets the centre line of the lower tube and of the
upper tube of that side. They differ, and each side is listed once. The brace
is a round tube of `brace_od`, not thicker than a chord, with both ends cut to
the outside of the two tubes.

A brace ends clear of the frame at each end of the block. Each foot is measured
where the brace meets the surface of its tube, not on the tube's centre line,
and is taken to reach half of `brace_od` divided by the sine of the brace's
angle to the tubes to either side. That stays within the inner faces of the
frames: with chamfered plates those of the flat frame members, with corner
parts those of the tubes across. With chamfered plates, where the bars of an end
side reach as far out as the brace, a leg there that is deeper than the frame
takes its share of that room.

With corner parts that have strips, a brace on a side with a way ends on the
strips of that side, as far as they reach into it; the rest of it runs on to the
tubes, and nothing is drawn between a strip and the tube behind it. `validate`
refuses a brace that, as drawn, would run more than 0.1 mm into a strip: one of
another face, or the end of one on its own side that stands clear of the tube,
as it can where the block reaches further than the section above or below.

With chamfered plates, a brace that runs between the two bars' inner edges on
the through axis is clear of the legs on the long sides, the top and the bottom.
Any other brace is refused in these cases: its side has a way and
`end_plate_return` is more than half of `chord_od` less `brace_od`; or the top or
bottom has a way and `end_plate_return` is more than half of `chord_od` plus half
of the square root of `chord_od` squared less `brace_od` squared. A brace that
fits past a leg in some other way is not supported.

**Opposite faces.** With `diagonal_faces = "all-opposed"`, the first
diagonal falls on the −y side and rises on the +y side. The top starts at
−y and the bottom at +y. From the side or above, each pair of opposite
faces projects as an X. Count the diagonals on just one face.

**Bracing on the sides.** Follow the straight from `x = 0` towards `+x`.
The first diagonal rises from the lower chord unless you give
`first_diagonal = "down"`. Between the end frames, each bend of the zigzag
normally has a pair of cross tubes, one on top and one underneath.
To change this pattern, use `diagonal_faces = "sides"`, leave out
`brace_verticals` and choose one of these settings.

- With `cross_tubes = "alternating"`, only the face where the diagonals
  meet gets a cross tube.
- With `cross_tubes = "paired-every-second"`, pairs occur at bends 2, 4
  and so on, counting from the start end.
- With `cross_tubes = "paired-every-third"`, place a pair at the middle
  bend and every third bend towards either end. This needs an even number
  of panels. Ten panels give pairs at bends 2, 5 and 8. Eight panels give
  pairs at 1, 4 and 7. You can use `diagonal_run` here to centre a shorter
  diagonal in each panel. Omit it with the first two settings.

For either paired pattern without a recorded `brace_panels`, the model
estimates the nearest whole number of panel pairs, at least one, rounding
ties up. It uses the distance between the first and last panel boundaries
and a panel length of `brace_pitch` or, if absent, the section height.
When the cross tubes and chords have the same diameter, the estimate
allows for clearance at their junctions. A recorded count takes precedence.

By default the panels run from the centre of one end frame to the centre of
the other. Use `brace_inset` to move the panel boundaries without moving
the end frames. The panels divide the remaining length equally.

**Bays between full frames.** Where full frames divide a straight into equal
bays, give `frame_every`. It cannot be combined with `brace_verticals`,
`diagonal_run`, `cross_tubes`, `brace_inset`, `panel_nodes`, `panel_run` or the
fields of a receiver. A full frame inside the straight is made of round tubes
of the cross tube diameter (`cross_od`, else `brace_od`). Cross tubes then
stand at the full frames only. A bend inside a bay has a member across the top
or the bottom only where `bay_top_od` or `bay_bottom_od` is given.

Validate keeps full frames and the members inside bays clear of each other and
of the end frames. A panel is longer than half the sum of the depth of the end
frame and the diameter of the member; the depth is `end_frame_depth`, else the
diameter of a cross tube. With two or more bays it is also longer than half the
sum of the diameters of the cross tube and the member, and the first full frame
inside the straight stands clear of the end frame. With `frame_every` above 2 a
panel is longer than a member. A frame that is flush with the outside, and
narrower than half of `chord_od`, lets a tube come closer: only the part of
the tube that faces it counts. The returns of a plate (`end_plate_return`) are
checked against the full frames and the members inside bays only where they
are the strips of corner parts.

For an estimated panel count with `brace_verticals`, `brace_pitch` and
`diagonal_run`, the model limits the count to the number of complete runs
between the two outer boundaries, with at least one panel.

For unequal panels, give `panel_nodes` on the product and leave out
`brace_inset` on the series. Include the start of the first panel and the
end of the last, even where no upright stands. For example, on a 2 m
straight, `brace_panels = 2` and `panel_nodes = [25, 760, 1974.5]` put the
shared boundary 760 mm from the start end. Say in `notes` how you estimated
the positions.

If the drawing gives separate brace axes, take their midpoints along x
as the centres of the panels. Use `panel_nodes` for the boundaries and
`panel_run` for the distance along x that each brace spans between chord
axes. This may exceed a panel width because the saddle cut shortens the
visible tube. Explain the measurement in `notes`.

**Braces inside the truss.** Follow each brace from `-y` to `+y` across the
section. The first runs from the upper chord to the lower chord unless you
give `first_section_brace = "up"`. Subsequent braces alternate direction in
the order listed in `section_braces`. Where this order does not alternate,
use `section_directions` to give every direction explicitly.

**The axes of a corner block.** Look at the block from above as the maker draws
it: `+x` is right, `+y` is up the page, `+z` is towards you. Say in `notes`
which drawing you followed. If a block has a connection on one side of an axis
and none on the opposite side, the point where the centre lines of the joined
trusses meet is usually not in the middle of the printed size. Then give both
`extent` values of that axis, as in the corner block of
[`box.toml`](../tests/fixtures/catalog/truss/test/box.toml). `validate` does not
notice when `extent` is missing, so check it on the contact sheet. Where the
drawing prints only the whole size, give the side without a connection half the
size of the truss section, and the other side the rest of the printed size. Mark
both estimated and name the drawing in `basis`.

## What is missing

Never guess a figure. Say that it is missing.

- `not_published`: the maker does not publish it.
- `not_recorded`: the maker prints a figure, but it cannot be used, for example
  because two documents disagree. Say in `notes` what is printed. Products only.

The names a product may list in either are `part_numbers`, `length`, `size`,
`extent`, `ways`, `brace_panels`, `panel_nodes`, `panel_run`, `first_diagonal`,
`section_braces`, `section_directions`, `first_section_brace`, `side_braces`,
`weight` and `power`.

A series may list in `not_published` any of those that none of its products
records, and `profile`, `connection_system`, `connection_system_published`,
`joint_hardware`, `finishes`, `cross_section_reference`, `width`, `height`,
`chord_od`, `chord_wall`, `brace_od`, `brace_wall`, `brace_pitch`, `end_plate`,
`end_plate_bar`, `end_plate_recess`, `end_plate_inset`, `end_plate_height`,
`end_plate_chamfer`, `end_plate_return`, `end_frame_depth`, `end_frame_width`,
`end_frame_alignment`, `block_frame_depth`, `block_frame_width`,
`block_end_chamfer`, `bolt_centres`, `bolt_centres_inner`, `bolt_hole`,
`cross_od`, `diagonal_run`, `brace_inset`, `bay_top_od`, `bay_bottom_od`,
`diagonal_foot`, `diagonal_faces`, `cross_tubes`, `receiver_rings`,
`receiver_length`, `receiver_od`, `receiver_bore`, `pin_offset`, `pin_hole`,
`pin_exit` and `load_document`.

A listed name ends a warning. It excuses a fact marked "yes" only when the
product is a `draft` with a `status_reason`. For `length`, `size`, `ways` and
`weight` the name must stand in the list of the product itself; the list of the
series does not excuse them. So a piece with no published weight stays a draft.
A fact cannot be both given and listed.

## Status and revision

- `draft`: entered, not yet checked. Contributors use this one, with a reason.
- `checked`: a second reader has held every figure against the source and, for a
  product with a model, repeated the
  [model accuracy check](../CONTRIBUTING.md#model-accuracy).
- `approved`: the owner has looked at the contact sheet. Only the owner sets it.

`rev` starts at `1`. `catalog/approved.json` records each approved piece and its
revision. It is written by the owner's `approve` command; do not edit it. To
change an approved piece, see
[Correct a record](../CONTRIBUTING.md#correct-a-record).
