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

A weight worked out from the maker's weight per length, where no total is
printed:

```toml
weight = { kg = 12.501, estimated = true, per_length = "5.6 lbs/ft", source = "ds", page = "1", basis = "the maker's weight per foot times the length of 1.5 m; no total is printed" }
```

| Key | What it is | Needed | Value |
|-----|------------|--------|-------|
| `mm` | a length in millimetres | the one the quantity calls for | number above zero |
| `kg` | a weight in kilograms | the one the quantity calls for | number above zero |
| `w` | power in watts | the one the quantity calls for | number above zero |
| `published` | the figure exactly as the maker prints it; for commas, points and spaces in it, see below | unless estimated | text: a number and a unit |
| `published_alt` | a second figure the maker prints for the same thing | no | text: a number and a unit |
| `source` | the `key` of the document | unless estimated; always for a weight | text |
| `page` | where in the document | unless estimated; always for a weight | text, in quotes: `"1"`; for a web page, the heading or part number where the figure stands |
| `estimated` | the value is not the maker's figure | if so | `true`; `false` when left out |
| `basis` | what an estimate rests on | if estimated | text |
| `per_length` | the maker's weight per length, exactly as printed | only for an estimated weight, which needs it | text: a weight, `/` and a length unit, such as `"5.6 lbs/ft"` or `"3.2 kg/m"` |

An estimated quantity has no `published` or `published_alt`.

**Weight.** There are three cases:

- The maker prints a total weight. Use it. Never work one out beside it.
- The maker prints only a weight per length. A straight may carry the weight
  worked out from it, marked as estimated.
- The maker prints neither. List `weight` in `not_published`. The piece stays
  a draft.

A worked out weight is the only estimate allowed for a weight. `kg` is
`per_length` times `length`, to within 0.005 kg. Give `source`, `page` and
`basis`. The sum is not exact, so do not rely on it as you would on the maker's
figure. On pieces of one maker that prints both figures, the sum was up to 10 %
too light and up to about 7 % too heavy.

**The text of a figure** is one number and one unit, such as `"1.5 m"`,
`"1,234 mm"`, `"17 3/8 in"`, `"1' 6\""` or `"44 lbs"`. The units are `mm`,
`cm`, `m`, `in`, `inch`, `inches`, `"`, `ft`, `foot`, `feet`, `'`, `kg`, `kgs`,
`lb`, `lbs`, `lbmass` and `W`. The marks `′`, `‘` and `’` also mean feet,
and `″`, `“` and `”` mean inches. Leave out words such as "approx". An
inch mark inside the quotes needs a backslash before it: write `"17\""` where
the maker prints 17". Without it `validate` says that it cannot read the file.
A maker may omit the zero before a decimal point. Keep that spelling,
for example `published = '.125"'` with `mm = 3.175`.
Keep a hyphen between whole inches and a proper fraction, as in
`published = '1-1/2"'` with `mm = 38.1`.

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
| `brace_wall` | wall of a brace | required for ladder rungs, alternating frames and a single mitred centre frame | quantity in `mm` |
| `brace_pitch` | length of one brace panel along the truss, that is, of one diagonal | no | quantity in `mm` |
| `brace_verticals` | straight members across the faces that have diagonals | no; not with `frame_every` | `true` or `false` |
| `diagonal_faces` | which faces have diagonals | warns, for a box | `all`, `all-opposed`, `all-rotated`, `sides`, `sides-and-top` or `top-bottom` |
| `cross_tubes` | arrangement of cross tubes on a straight | optional with `sides` or `all`, required with `sides-and-top`; not with `frame_every` | `alternating`, `alternating-frames`, `paired-frames`, `full-frames`, `raised-backbone`, `leg-sockets`, `square-sockets`, `video-sockets`, `cable-ladder`, `rolling-frames`, `paired-every-second`, `paired-every-third`, `paired-every-fourth` or `paired-from-centre` for `sides`, `bottom` or `ladder` for `sides-and-top`, `top-ladder` or `crossed-ends` for `all` |
| `diagonal_run` | how far a diagonal runs along the truss | no; not with `frame_every` | quantity in `mm` |
| `brace_inset` | distance along x from each end to the nearest panel boundary | no, straights only; not with `frame_every` | quantity in `mm`, above zero and below half the length of every straight |
| `frame_every` | number of brace panels from one full frame to the next, where full frames divide a straight into bays | no | whole number, 2 or more; `brace_panels` is a multiple of it; a panel is longer than a cross tube is thick (`cross_od`, else `brace_od`) |
| `bay_top_od` | diameter of the members across the top inside a bay | no; needs `frame_every` and `diagonal_faces = "sides"` | quantity in `mm`, not above `chord_od`; the drawn tube stands clear of the end frames, the full frames and the next member (see below) |
| `bay_bottom_od` | the same across the bottom | no; needs `frame_every` and `diagonal_faces = "sides"` | quantity in `mm`, with the same limits as `bay_top_od` |
| `diagonal_foot` | distance along the truss from a frame to the foot of a diagonal, centre line to centre line | no; needs `frame_every` | quantity in `mm`, shorter than a panel |
| `cross_od` | diameter of cross tubes, of the full frames inside a straight, and of end frames where those are round, or of the lower rails or ladder rungs alone | required with `sides-and-top`, `paired-frames`, `full-frames`, `raised-backbone`, `cable-ladder`, `rolling-frames`, `alternating-frames`, `crossed-ends`, `top-ladder` or independent ties on round end frames | quantity in `mm`, up to `chord_od` |
| `castor_bar_width` | width of each castor bar along x | with `cable-ladder` or `rolling-frames` | quantity in `mm` |
| `castor_bar_height` | depth of the rectangular castor bar along z | with `rolling-frames` | quantity in `mm` |
| `far_frame_inset` | distance from fork pin plane to far frame axis | with `rolling-frames` | quantity in `mm` |
| `lower_tie_drop` | distance from the lower chord axes down to the lower rail axes | with `rolling-frames` | quantity in `mm` |
| `tongue_reach` | projection from the pin plane to the rounded tongue tip | with `fork_outer_radius` on bare two-panel spigot frames | quantity in `mm` |
| `fork_outer_radius` | radius turning the outside of the fork towards the slot lip | with `tongue_reach` | quantity in `mm` |
| `fork_crown_offset` | distance inwards from pin to centre of the transverse cylinder forming the fork tip | with `rolling-frames` | quantity in `mm` |
| `support_width` | width of the inclined support along x | with `cable-ladder` | quantity in `mm` |
| `support_thickness` | outside depth perpendicular to the incline | with `cable-ladder` | quantity in `mm` |
| `support_run` | horizontal distance inward from upper chord axis to centre of support foot | with `cable-ladder` | quantity in `mm` |
| `locator_width` | width of the locator along x | with `cable-ladder` | quantity in `mm` |
| `locator_drop` | depth of the locator under the end rail | with `cable-ladder` | quantity in `mm` |
| `locator_radius` | inside radius of each recessed shoulder | with `cable-ladder` | quantity in `mm` |
| `lower_tie_od` | diameter of the lower ties between full frames | with `paired-frames` and horizontal pins | quantity in `mm` |
| `upper_tie_od` | diameter of the upper ties between full frames | with `paired-frames` and horizontal pins or equal ties on round frames with four-hole bars | quantity in `mm` |
| `intermediate_post_od` | outside diameter of the narrower posts at interior frames | optional with `full-frames` | quantity in `mm`, smaller than `chord_od` and greater than twice `cross_wall` |
| `section_brace_od` | diameter of the internal diagonals | required with `rolling-frames`, optional with `paired-frames` or `full-frames` | quantity in `mm`, defaults to `brace_od` |
| `receiver_rings` | recessed bands that identify the welded receiver | with receivers | 1 or 2, or 0 for a smooth measured profile |
| `receiver_length` | depth from the end face to the chord | with receivers | quantity in `mm` |
| `receiver_od` | outside diameter over the lands | with receivers | quantity in `mm`, up to `chord_od` unless the section is measured between centres |
| `receiver_bore` | clear diameter at the mouth | with receivers | quantity in `mm`, below `receiver_od` and at most the chord bore except for measured enlarged collars |
| `pin_offset` | distance along x from the end face to the pin axis | with receivers | quantity in `mm` |
| `pin_hole` | diameter of the outer opening for the pin | with receivers | quantity in `mm`, up to half `receiver_bore` |
| `pin_exit` | diameter of the inward opening | with receivers | quantity in `mm`, up to `pin_hole` |
| `pin_layout` | direction of the pin holes on the upper and lower chords | optional with receivers, required on vertical fork frames and with `leg-sockets`, `square-sockets` or `video-sockets` | `top-vertical`, `horizontal`, `horizontal-mixed`, `upper-diagonal`, `vertical` (only with `leg-sockets` or `video-sockets`), or omit for holes along the section diagonals |
| `insert_cap_offset` | distance along x from each end face to the centre of a cap on the chord | optional with box receivers, together with `insert_cap_diameter` | quantity in `mm` |
| `insert_cap_diameter` | outside diameter of each cap face | with `insert_cap_offset` | quantity in `mm` |
| `receiver_outer_profile` | outside of the receiver, from face to shoulder | optional with receivers and `receiver_inner_profile` | estimated `[x, radius]` pairs in mm |
| `receiver_inner_profile` | bore from mouth to back of insert | optional with receivers and `receiver_outer_profile` | estimated `[x, radius]` pairs in mm |
| `chord_pitch` | spacing of adjacent chord axes measured on a square outside-size drawing | optional with receivers | quantity in `mm` |
| `corner_gusset_leg` | length of each equal leg of the triangular end frame gussets | with `corner_gusset_thickness` | quantity in `mm` |
| `corner_gusset_thickness` | thickness of each triangular gusset along x | with `corner_gusset_leg` | quantity in `mm` |
| `frame_plate_thickness` | thickness of each end frame plate along x | all five frame plate dimensions together | quantity in `mm` |
| `frame_plate_size` | side of the square blank before the four chord notches | with `frame_plate_thickness` | quantity in `mm` |
| `frame_opening_width` | width of the centred opening along y | with `frame_plate_thickness` | quantity in `mm` |
| `frame_opening_height` | height of the centred opening along z | with `frame_plate_thickness` | quantity in `mm` |
| `frame_corner_radius` | inside radius at each corner of the opening | with `frame_plate_thickness` | quantity in `mm` |
| `frame_edge_radius` | semicircular radius of the outer edge between the flat faces | optional with all five frame plate dimensions | quantity in `mm` |
| `fork_slot` | clear distance between cheeks | with fork and tongue ends | quantity in `mm` |
| `tongue_thickness` | thickness between tongue flats | with fork and tongue ends | quantity in `mm` |
| `fork_reach` | projection from the pin centre, fork only with `rolling-frames` | with fork and tongue ends | quantity in `mm` |
| `fork_nose_radius` | round on the end of the cylindrical stock | with fork and tongue ends except `square-sockets` | quantity in `mm` |
| `fork_root` | inward distance from the pin to the start of the root curve | with fork and tongue ends | quantity in `mm` |
| `fork_root_radius` | radius joining a flat to the root | with fork and tongue ends | quantity in `mm` |
| `fork_pin` | bore diameter through the cheeks and tongue | with fork and tongue ends | quantity in `mm` |
| `fork_spotface` | outside diameter of each recess around a fork pin hole | with fork and tongue ends | quantity in `mm` |
| `fork_fillet` | radius between the recess floor and wall | with two recesses per fork except on `rolling-frames` | quantity in `mm` |
| `fork_outer_floor` | distance from chord axis to the outboard recess floor | with fork and tongue ends | quantity in `mm` |
| `fork_inner_floor` | distance from chord axis to the inboard recess floor | with two recesses per fork | quantity in `mm` |
| `fork_shank` | distance inwards from pin axis to the chord seam | with fork and tongue ends | quantity in `mm` |
| `tongue_root` | distance from the pin to the start of the tongue shoulder | with gusseted forks | quantity in `mm` |
| `tongue_root_radius` | radius at the tongue shoulder | with gusseted forks | quantity in `mm` |
| `tongue_nose_radius` | radius of the rounded tongue tip | with gusseted forks except `square-sockets` | quantity in `mm` |
| `fork_od` | turned diameter of the cylindrical fork and tongue blanks | with `square-sockets` | quantity in `mm` |
| `chord_corner` | outside corner radius of the square chords | with `square-sockets` | quantity in `mm` |
| `leg_height` | overall height of a barrel including both captures | with `square-sockets` or `video-sockets` | quantity in `mm` |
| `capture_reach` | distance from the socket axis to each free edge of its capture | with `square-sockets` or `video-sockets` | quantity in `mm` |
| `capture_clip` | setback of the diagonal cut on both edges touching the frame | with `square-sockets` or `video-sockets` | quantity in `mm` |
| `capture_tab` | width of the two opposed flush tabs at each receiver end | with `square-sockets` or `video-sockets` | quantity in `mm` |
| `gusset_wall` | wall of the rectangular upper gusset tubes | with `square-sockets` or `video-sockets` | quantity in `mm` |
| `gusset_run` | distance across the tie from the post face to the inner tip of the gusset | with `square-sockets` | quantity in `mm` |
| `bumper_width` | full bumper width along X | with `square-sockets` | quantity in `mm` |
| `bumper_height` | full bumper height | with `square-sockets` | quantity in `mm` |
| `bumper_depth` | projection of each bumper beyond the chord face | with `square-sockets` | quantity in `mm` |
| `bumper_bevel` | edge setback on the outer bumper face | with `square-sockets` | quantity in `mm` |
| `bumper_neck` | width across the bumper at the outer mounting holes | with `square-sockets` | quantity in `mm` |
| `bumper_notch` | height of each narrow section of a bumper | with `square-sockets` | quantity in `mm` |
| `bumper_outer` | vertical distance from centre to the outer mounting holes | with `square-sockets` | quantity in `mm` |
| `bumper_inner` | vertical distance from centre to the inner mounting holes | with `square-sockets` | quantity in `mm` |
| `bumper_hole` | diameter of each bumper mounting hole | with `square-sockets` | quantity in `mm` |
| `bumper_recess` | diameter of the recess at each bumper mounting hole | with `square-sockets` | quantity in `mm` |
| `rail_hole` | diameter of each vertical hole along the upper centre rail | with `square-sockets` | quantity in `mm` |
| `rail_pitch` | spacing of successive holes in each length of centre rail | with `square-sockets` | quantity in `mm` |
| `tie_hole` | diameter of the tie holes and any matching post holes | with `square-sockets` or `video-sockets` | quantity in `mm` |
| `tie_offset` | distance to each vertical hole from the centre of its tie pattern | with `square-sockets` | quantity in `mm` |
| `tie_shift` | shift of the intermediate tie pattern towards negative Y | with `square-sockets` | quantity in `mm` |
| `post_hole` | diameter of the small holes through the posts | with `square-sockets` | quantity in `mm` |
| `post_offset` | vertical distance from centre to each small axial hole in a post | with `square-sockets` | quantity in `mm` |
| `end_hole` | diameter of the larger axial holes in the end posts and ties | with `square-sockets` | quantity in `mm` |
| `end_offset` | vertical distance from centre to the larger axial holes in an end post | with `square-sockets` | quantity in `mm` |
| `gusset_inner` | clear gap between inner gusset edges at the underside of the top tie | with `video-sockets` | quantity in `mm` |
| `gusset_outer` | width across both outer gusset edges at the same height | with `video-sockets` | quantity in `mm` |
| `tie_pitch` | distance between the vertical through holes in each intermediate tie | with `video-sockets` | quantity in `mm` |
| `leg_inset` | distance along x from each pin plane to the nearer socket axis | with `leg-sockets`, `square-sockets` or `video-sockets` | quantity in `mm` |
| `leg_radius` | outside radius of the upright leg socket tube | with `leg-sockets`, `square-sockets` or `video-sockets` | quantity in `mm` |
| `leg_plate` | thickness of each flange with one rounded corner | with `leg-sockets`, `square-sockets` or `video-sockets` | quantity in `mm` |
| `leg_hole` | diameter of both transverse pin holes in a socket | with `leg-sockets`, `square-sockets` or `video-sockets` | quantity in `mm` |
| `leg_hole_pitch` | vertical distance between their centres, symmetric about z = 0 | with `leg-sockets`, `square-sockets` or `video-sockets` | quantity in `mm` |
| `gusset_setback` | perpendicular distance from the chord axis to the near edge of the diagonal gusset | with gusseted forks except `square-sockets` and `video-sockets` | quantity in `mm` |
| `gusset_width` | width across the diagonal gusset | with gusseted forks | quantity in `mm` |
| `gusset_plate` | thickness of the diagonal gusset | with gusseted forks | quantity in `mm` |
| `stack_inset` | distance from the pin to the stacking block centre | with full-width blocks | quantity in `mm` |
| `stack_width` | block length along x, or diagonal strip width for corner feet | with stacked forks | quantity in `mm` |
| `stack_depth` | projection of the stacking block below the chords | with stacked forks | quantity in `mm` |
| `stack_plate` | thickness of the seat above the stacking block | with stacked forks | quantity in `mm` |
| `stack_bevel` | horizontal run of the bevel on each side of the seat | with full-width blocks | quantity in `mm` |
| `stack_lip` | projection of the lip beyond the chord axis | with a full-width block or recessed foot | quantity in `mm` |
| `stack_foot` | height of the straight side below the lower round | with a full-width block or recessed foot | quantity in `mm` |
| `stack_hole_pitch` | distance between the stacking plate hole centres | with full-width blocks | quantity in `mm` |
| `stack_hole` | diameter of each stacking plate hole | with stacked forks | quantity in `mm` |
| `stack_countersink` | outside diameter of the stacking plate countersink | with stacked forks | quantity in `mm` |
| `stack_sink_depth` | depth from the top face to the bottom of the taper | with stacked forks | quantity in `mm` |
| `backbone_od` | outside diameter of the lower centre rail | with individual corner feet or `raised-backbone` | quantity in `mm` |
| `backbone_wall` | wall thickness of the lower centre rail | with individual corner feet or `raised-backbone` | quantity in `mm` |
| `backbone_rise` | height of the centre rail axis above the lower chord axes | with `raised-backbone` | quantity in `mm` |
| `backbone_inset` | distance from the pin plane to each open rail end | with `raised-backbone` | quantity in `mm` |
| `stack_offset` | inward distance to the foot centre from each corner tube axis | with individual corner feet | quantity in `mm` |
| `stack_hole_shift` | shift of the bore on each axis towards the end and the centre plane | optional on bolted stacking feet | quantity in `mm` |
| `stack_counterbore` | diameter of the lower recess in each foot | with a lower centre rail | quantity in `mm` |
| `stack_counterbore_depth` | depth of the recess from the underside of each foot | with a lower centre rail | quantity in `mm` |
| `stack_block_hole` | diameter through the entire block below the plate | with short corner feet | quantity in `mm` |
| `stack_saddle_drop` | distance from the flat underside down to the lower saddle axis | with short corner feet | quantity in `mm` |
| `plan_brace_od` | diameter of the top and bottom diagonals | required with forks at one end and separate plan spans, optional with receivers and `all` | quantity in `mm` |
| `plan_brace_wall` | wall thickness of the top and bottom diagonals | optional with `plan_brace_od` and receivers | quantity in `mm` |
| `frame_inset` | distance along x from the end face or fork joint pin to the frame centre | required with `sides-and-top`, `top-ladder`, `crossed-ends` or `plan_brace_od`, optional on other receivers | quantity in `mm` |
| `cross_wall` | wall thickness of the frame tubes, alternating cross tubes or ladder rungs | required on a single mitred centre frame or with `ladder`, `top-ladder`, `alternating-frames` with corner plates, `paired-frames`, `full-frames`, `raised-backbone`, `cable-ladder`, `rolling-frames` or independent ties on round end frames, optional with `alternating` or paired ties on sloped side-bar frames | quantity in `mm` below half of `cross_od` |
| `centre_frame_setback` | distance from a chord axis to the flat cut on each frame member | on a single mitred centre frame | quantity in `mm` |
| `section_brace_rise` | vertical distance between the section brace intersections with the post axes | on a single mitred centre frame | quantity in `mm` |
| `frame_post_inset` | distance along x from each end face to the vertical post axes | with `section_brace_span` | quantity in `mm` |
| `section_brace_span` | distance along y between the intersections of the section brace axis with the two cross tube axes | with `frame_post_inset` | quantity in `mm` |
| `end_plate` | thickness of a connection plate; without it no plate is drawn | no | quantity in `mm`, less than half the length of every straight, and less than half the size of a block on each axis that has a way |
| `end_plate_bars` | on which sides of the section the plate has bars; `all`, or leaving it out, gives a closed ring; `corners` and `clipped-corners` are plates of four separate parts, one in each corner: with `corners` each part fills its corner and is cut off once, on the inside, and with `clipped-corners` two parallel diagonal cuts leave a strip across the corner (see Corner parts and Corner plates below) | no; needs `end_plate`; `clipped-corners` on straights alone | `all`, `sides`, `top-bottom`, `corners` or `clipped-corners` |
| `end_plate_bar` | width of one bar; for `corners`, how far a part reaches along the sides of the section from its corner; for `clipped-corners`, the distance between its two diagonal edges | required for `corners`, `clipped-corners` and chamfered bars; needs `end_plate` | quantity in `mm`, not above half the section; for `corners`, above (1 + √2) / 2, about 1.21, times `chord_od` |
| `end_plate_recess` | how far the inner flat part of each side bar stops short of the top and bottom of the section | optional with `end_plate`, `end_plate_bars = "sides"` and `chord_od` | quantity in `mm`, above zero and below half of `chord_od` |
| `end_plate_inset` | gap from the section boundary to each outer plate edge | with chamfered plates or rectangular frames with corner plates | quantity in `mm` |
| `end_plate_height` | full span of each bar along its long edge, centred on the section | with chamfered plates | quantity in `mm`, up to the section dimension along the bar |
| `end_plate_chamfer` | length cut off along each edge at the two outer corners of each bar | with chamfered plates | quantity in `mm` |
| `end_plate_return` | depth of the flange behind the inner edge of each bar; with `corners`, of the strip behind the long edge of each corner part; with `clipped-corners`, of the flange behind the longer diagonal edge | required with `clipped-corners` on rectangular end tubes and for chamfered side bars without `end_frame_setback`; optional on round frames, for chamfered horizontal bars, with `end_plate_recess` and with `corners` | quantity in `mm`; with `corners`, at most 0.84 × `chord_od` in a block, see Corner parts below |
| `end_plate_return_height` | full height of the flange centred behind each side bar | optional with `end_plate_return` and chamfered `end_plate_bars = "sides"` | quantity in `mm`, within the bar and the frame opening |
| `end_frame_depth` | depth of each rectangular end frame member along the truss | with chamfered plates or rectangular frames with corner plates | quantity in `mm` |
| `end_frame_width` | width of a frame member seen end on | with chamfered plates or rectangular frames with corner plates | quantity in `mm`, up to `chord_od` |
| `end_frame_setback` | inward offset of all four frame members from the outside of the section | optional with outside alignment and two chamfered bars without returns or sloped frame members | estimated quantity in `mm`, at most half the difference between `chord_od` and `end_frame_width` |
| `end_frame_alignment` | frame members flush with the outside of the section or centred on the chords | with chamfered plates or rectangular frames with corner plates | `outside` or `centres` |
| `block_frame_depth` | depth of a frame member along the through tubes of a block, where it is not `end_frame_depth` | no; needs chamfered plates; blocks alone | quantity in `mm` |
| `block_frame_width` | width of a frame member of a block seen end on, where it is not `end_frame_width` | no; needs chamfered plates; blocks alone | quantity in `mm`, up to `chord_od` |
| `block_end_chamfer` | the corner cut of the bars between the ends of the through tubes of a block, where it is not `end_plate_chamfer` | no; needs chamfered plates; blocks alone | quantity in `mm` |
| `end_frame_wall` | wall thickness of each rectangular end frame tube | with `end_frame_cut` | quantity in `mm` |
| `end_frame_cut` | change in tube length across the width at one sloped end | with `end_frame_wall` | estimated quantity in `mm` |
| `end_insert_bore` | inside diameter of the hollow chord insert | with end inserts | quantity in `mm`, smaller than the inside diameter of the chord |
| `end_insert_depth` | total depth from the end face to the back of the insert | with end inserts | quantity in `mm`, below half the length of every straight |
| `end_insert_lip` | exposed length of the insert | with end inserts | quantity in `mm`, below `end_insert_depth` |
| `end_insert_clearance` | radial gap between the insert and the inside of the chord | with end inserts | quantity in `mm` |
| `bolt_centres` | horizontal spacing of bolt hole centres, also used vertically by default; where a corner part has two holes, between the outer ones | required with `clipped-corners` or chamfered plates; needs `end_plate` | quantity in `mm` |
| `bolt_centres_vertical` | vertical spacing of bolt hole centres | optional with chamfered bars, required on non-square sections with round frames and `clipped-corners` | quantity in `mm` |
| `bolt_centres_inner` | horizontal spacing between the two inner holes, on each horizontal bar or of a row where each corner part has two holes | optional with `corners` and `bolt_centres` and with flat chamfered horizontal bars; required on horizontal bars with round frames | quantity in `mm`, smaller than `bolt_centres`; with `corners` by more than twice `bolt_hole`, so that the two holes of a part do not touch |
| `bolt_hole` | diameter of a bolt hole | with `end_plate` and `bolt_centres`, required for `clipped-corners` or chamfered plates | quantity in `mm`; the holes must lie in the bars or corner parts |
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

**Square fork frames with crossed ends.** Give all twelve fields from
`fork_slot` to `fork_shank` for a square box straight with a fork at x = 0 and a tongue
at x = `length`. Measure both positions at the pin centre. The tips extend
by `fork_reach` beyond these positions. Both detail levels and the plan show
the projection. The object's `bsd_length_mm` includes both tips. A connection
joins complementary ends with parallel pin axes, allowing a half turn.

For an X inside four perimeter rails, set `diagonal_faces = "sides"`
and give `plan_brace_od` for the top and bottom diagonals. Count the
side diagonals in `brace_panels` and give `first_diagonal` and
`diagonal_spans` for the matching sides.
Use `brace_od` for side diagonals and paired transverse ties. Locate the
ties with `cross_positions`, including an empty list for a single bay.
Each bay has two side panels and one `plan_spans` pair. Top diagonals run
from −y to +y and bottom diagonals run from +y to −y. Give `cross_od` for
the four rails and the X of each end frame. Record `frame_inset` inwards
from the pin. Explain all measurements in `notes`.

For an X alone at each end, set `cross_tubes = "crossed-ends"` and
`diagonal_faces = "all"`. Give `cross_od` for the two tubes in each X and
`frame_inset` from the pin plane to their axes. Use `brace_od` on all four
longitudinal faces. Keep `brace_od` below `chord_od` divided by the square
root of two so the diagonals on adjoining faces clear each other at the
chords. Give one `diagonal_spans` pair per panel in
`brace_panels`. Measure along x at the chord axes. The spans may extend
past the X centres but must stay between the two `fork_shank` seams.
For additional transverse X frames give their centres as `internal_frames`
from the fork pins, using the same `cross_od`. Place each on a shared
endpoint of adjacent spans and leave more than one tube diameter
between successive frames, including the end frames.
With `first_diagonal = "up"` the first diagonal rises on both sides and
runs from −y to +y on both horizontal faces. Use `"down"` to reverse
all four zigzags. Omit `plan_brace_od`, `plan_spans`, `side_offsets` and
`cross_positions`. Explain the measurements in `notes`.

If each longitudinal face has one coplanar X, use
`first_diagonal = "crossed"` with `crossed-ends`. Count both diagonals
in `brace_panels = 2`. Give the rising pair of x positions first in
`diagonal_spans`, then the falling pair. Each pair runs from low x to
high x. Both diagonals pass through the centre of the face. Their
projected lengths may differ, so the starts of the two pairs need
not increase. Omit `internal_frames`. Leave the inner third of the
diagonals clear of the end frames for the mitre. Both projected runs
and the chord pitch must exceed three times the larger of the brace
diameter and the chord radius.

**Horizontal forks with single alternating ties.** Set
`cross_tubes = "alternating"` with `diagonal_faces = "sides"` and
an outside square section. Give the horizontal fork and tongue sizes,
`frame_inset`, `cross_od`, `cross_wall` and the three gusset sizes.
Omit `pin_layout`, the stacking hardware and `section_braces`.
Each end has two forks and two tongues at opposite corners. At the
start pin plane the upper fork is on the negative y side. The pin
axes run along z and both projecting tips count in the overall length.

Give an even number of `diagonal_spans` and one `cross_positions`
entry at each bend. When `first_diagonal` is `up`, the first tie
runs between the upper chords. Alternate top and bottom from there.
Place the gussets outside both end frames. Keep the upper chords on
top when joining either end.

**Vertical forks with paired ties.** Set `cross_tubes = "paired-frames"` and
`pin_layout = "horizontal"`. Measure `length` between the pin planes. All four
tongues start at x = 0 and all four forks end at x = `length`. The pins run
along y. Only the outer cheek on each fork has a recess. Use the sizes from
`fork_slot` to `fork_shank` except `fork_fillet` and `fork_inner_floor`, and
`tongue_root`, `tongue_root_radius`, `tongue_nose_radius`, `gusset_setback`,
`gusset_width` and `gusset_plate`. Omit all stacking block sizes. Put the four
gussets on the inside of each end frame. Measure `frame_inset` to the post axis
from the nearer pin plane.

Use the same side panels and paired tie stations as the full-width block
layout below. Give `cross_od` equal to `chord_od` for the complete frames
and the larger tie at each odd station. Specify exactly one of
`lower_tie_od` and `upper_tie_od` for the smaller tube at those stations.
Give one `cross_wall` below half the smaller diameter. The smaller
saddle must clear the side webs. Connect keeps the upper ties on top
and joins only a fork end to a tongue end.

**Mixed vertical fork ends.** For two forks and two tongues on each
end set `cross_tubes = "paired-frames"` and `pin_layout = "horizontal-mixed"`.
Keep the pin axes and tie sizes above. At x = 0 put forks at the upper
−y and lower +y corners. Reverse the pattern at the far end. The plan
follows the upper chords. Put each recess on the outer cheek and the
gussets outside the end frames. Either end mates with either end when
the upper chords stay on top. Use a separate connection system.

For three hollow retaining pins at each chord end give all five
`side_hole_` sizes on the straight. Start at the nearer joint pin plane.
Give the two successive pitches separately. The first pin can be
hidden behind a tie on the inside. Standard models each pin as a
continuous bore with flat annular ends just inside the chord surface.
Simple omits the retaining pins. Explain the fit in the record.

**Rolling frames with round tongue tips.** Set `cross_tubes = "rolling-frames"`
and `pin_layout = "horizontal"`. The tongue pins are at x = 0 and the
fork pins at x = `length`. For this profile `tongue_nose_radius` equals
the chord radius and gives the full projection of the tongue. Use
`fork_reach` for the shorter fork projection. Give `fork_nose_radius`
for the cheek rounds in plan. The side profile follows a chord-radius
arc centred `fork_crown_offset` behind the pin. Give both recess floors.
Each spotface breaks through the curved skin above and below the pin.
Use a semicircular slot root and omit `fork_fillet`.

Measure `frame_inset` from the tongues and `far_frame_inset` from the
forks. List the intermediate frames in `cross_positions`. Each frame
has two round posts and two rails of diameter `cross_od`. The lower
rail sits `lower_tie_drop` below the lower chord axes. Omit `frame_cutback`.
The outboard plates extend to the rail centres. Give two side panels
per bay in `diagonal_spans` and the crossing diagonals separately in
`section_braces`. Give both initial directions.

This layout fits 3 inch chords, 3 by 2 inch mounting bars and 4 inch
wheels. Give the four pivot positions in `castors` with yaw 180.
The bars are centred 0.0065 inches beyond each pivot along x. The axle
lies `castor_trail` towards the tongue end. Give `rolling_height` from
the floor to the top of the chords. Explain the hole pattern, mount
and swivel estimates in the record.

**Video truss with round chords and an open bottom.** Set
`cross_tubes = "video-sockets"`. Give the round fork dimensions and
the pin orientation as for `leg-sockets`. All ties and the centre rail
are on top. Only the intermediate ties at `cross_positions` have the
two vertical holes of diameter `tie_hole`, centred about the rail.

Each end has two inclined rectangular upper gussets cut to the tie and
post. Give the tube depth along X as `gusset_plate`, the width across
the slope as `gusset_width` and the wall as `gusset_wall`. The two
spans `gusset_inner` and `gusset_outer` together determine the slope.
Omit `gusset_setback`. Each round socket sits against the inside faces
of the chords. Give the capture dimensions and transverse pin spacing,
excluding the separate legs and wheels. Measure each individual side
web in elevation and give its intercepts at the chord axes.

**Drilled square stock with an open bottom.** Set `cross_tubes = "square-sockets"`
and `pin_layout = "horizontal"`. Give the outside square sizes as `chord_od` and
`cross_od`. The width is across the bare chords. Add twice `bumper_depth` for
the envelope. The end and central pairs of posts carry bumpers on both sides.
The outer fasteners sit at chord height. The recess depth is estimated at
half the bumper thickness.

Measure from the four tongue pins to the four fork pins. Give the turned
`fork_od` and a semicircular slot root. The fitting tips are square cut.
Omit `fork_nose_radius`, `tongue_nose_radius` and `gusset_setback`.
Use `gusset_plate` for the thickness along X of the rectangular gusset
tube, `gusset_width` for its width across the slope and `gusset_wall` for
its wall. At each end a pair of these tubes slopes 30 degrees from vertical.

Give the intermediate post positions in `cross_positions` in pairs.
All posts have upper ties only. Extend the side web axes to the chord
centres for `diagonal_spans`. The tube ends are cut at the chord flats.
Record `rail_starts` and `rail_counts` in order from the tongues. In
`notes` explain where all these measurements came from. The end ties
have their axial holes at the same offset as the inner bumper fasteners.
The intermediate posts have five transverse holes at the rail pitch.

Measure the four `leg_inset` positions from the nearer pin plane.
The capture plates touch a chord and an end tie at equal distances from
each bore. The barrel is concentric with its opening. List both transverse
distances from the centre plane as positive values.

**Upper backbone and removable legs.** Use `cross_tubes = "leg-sockets"`
with `diagonal_faces = "sides"`. Give `pin_layout = "horizontal"` for vertical
forks or `"vertical"` for horizontal forks. The four tongues start at x = 0.
Measure to the four fork pins. Fit the eight gussets outside the two end
frames. The upper centre rail stays on top when connecting either detail.

Use the chord diameter for `cross_od` and give `cross_wall` for the posts,
ties and centre rail. At `frame_inset` from each end there are two posts
and both ties. Give only the intermediate post positions in `cross_positions`.
Each of these has an upper tie only. List each side diagonal independently
in `diagonal_spans` with `first_diagonal` for the initial slope. Leave room
for the posts between bays. Omit `frame_cutback` and `section_braces`.

The bare section excludes the detachable legs and their wheels. Record
its own weight. Give both `leg_front` and `leg_rear` as positive distances
from the centre plane, even for symmetric bores.
Where the bore is eccentric, keep it inside the round tube. Explain the
offset and how the flange thickness and profile were determined.

**Raised centre rail.** Set `cross_tubes = "raised-backbone"` and
`pin_layout = "horizontal-mixed"`. Each end has two vertical forks and
two tongues on opposite corners. Measure `length` between the horizontal
pin axes and positions from the start pins. Place the upper fork on
the negative Y side at the start. Keep the centre rail below.

The end frames at `frame_inset` have two posts, one upper tie and
two outward-facing gussets at the top. Each station in `cross_positions`
adds two posts, an upper tie, a raised transverse tube and an upright
from the centre rail to the upper tie. Give `cross_od` and `cross_wall`
for the frames. Match both `cross_od` and `backbone_od` to `chord_od`.
Measure `backbone_rise` between tube axes and `backbone_inset` from
each pin plane. Give `backbone_wall` for the through tube. Its open
ends extend beyond the intermediate frames.

Use `diagonal_spans` and `first_diagonal` for the side web. The braces
must clear the posts. Omit `section_braces`, `frame_cutback` and
stacking hardware. Explain any concealed supports in `notes`.

**Open cable ladders.** Set `cross_tubes = "cable-ladder"` and
`pin_layout = "horizontal-mixed"`. Each end has two forks at opposite
corners. Keep the top open. Use `gusset_plate` on the upper corners only.
Omit the stacking blocks. The round end posts at `frame_inset` sit on
square end rails. Use the chord diameter for `cross_od` and the same
`cross_wall` for the posts, square rails and inclined supports. Give
`frame_cutback` for the joint flats. Standard shows access openings
through the outer rail walls and a relieved locator under each rail.

Measure the side `diagonal_spans` and give `first_diagonal` separately
for every length. List only the intermediate square lower rails in
`cross_positions`. Put four swivel pivots in `castors`, in symmetric
pairs on two bars. Use yaw +90 or −90 for wheel trail along +y or −y.
List the x positions of both bars and any other rails carrying inclined
support pairs in `internal_frames`, in increasing order.

Give the bare section height in `height` and the overall height on wheels
in `rolling_height`. Use this layout for wheels twice the chord diameter
with rectangular bars three quarters as wide as the wheel diameter and
one chord diameter high. Give the bar wall and the height of the exposed
hardware above each bar. Explain estimates for the swivel, locator,
support and end cuts in the record.

**Vertical forks with a frame at every station.** Set
`cross_tubes = "full-frames"` and `pin_layout = "horizontal"`.
Keep the same pin planes, fork sizes and inboard end gussets. Every
station in `cross_positions` now has two posts and two rails. Use
`cross_od` for the ties and the end posts. Omit both `lower_tie_od` and
`upper_tie_od`. Measure each frame from the tongue pins. Both side
saddles in each bay must leave room for the posts and any end gussets.

For equal tubes give `frame_cutback` for the joint flats. For narrower
intermediate posts with round saddles, give `intermediate_post_od` and
omit `frame_cutback`. Those posts meet both the tie and the chord.
If a particular length lacks the end gussets shown on the other
lengths, set `omit_gussets = true` for it. Explain the evidence and
any inferred cuts in `notes`. The sheet marks absent gussets as an estimate.

For a bare spigot with two side panels per bay, give both
`tongue_reach` and `fork_outer_radius`. Use narrower intermediate
posts, omit all three gusset dimensions and set `omit_gussets = true`.
List the projection of each diagonal between chord axes. Give a frame
position at every second bend only. The side diagonals must clear
each other at the intervening bend after their saddles are cut.

Measure the two end projections separately from the pin planes.
`fork_reach` applies to the fork alone. Match the semicircular slot
root to the rounded end of the tongue in plan. The tab's lateral
radius is half its thickness. Use `tongue_nose_radius` for the outside
round in elevation. The two cheek radii meet tangentially, with
`fork_nose_radius` on the inner face. The outward recess may break
through the curved surface at its sides. Its floor must clear the bore.

Where the drawing shows no internal diagonals, omit `section_braces`
and `first_section_brace` together and explain the absence in `notes`.
The sheet marks this as an estimate. Otherwise give both fields.

For paired and full frames, record `section_brace_od` separately
when the internal diagonals have a different size or source from the
side webs. The same `brace_wall` applies to both. Mark a measurement
from CAD as estimated even if its value matches a published side tube.

**Horizontal forks with stacking blocks.** For a box measured outside the
chords, give `tongue_root`, `tongue_root_radius`, `tongue_nose_radius`,
`gusset_setback`, `gusset_width`, `gusset_plate` and every size from
`stack_inset` to `stack_sink_depth`. Also give the fork fields above except
`fork_fillet` and `fork_inner_floor`. Here `fork_outer_floor` measures the
recess on top of each fork. The lower cheek has a plain bore. The root radius
may reach half the slot width. The tongue has its own shoulder and tip radii.

Measure `length` between vertical pin axes. At the start there is a fork
above on −y and below on +y. The other two corners have tongues. Reverse
this at the far end. Either end can join either end, with the blocks down.
Both details include the tips and blocks in the outside size.

Use `diagonal_faces = "sides"`, `brace_panels`, `diagonal_spans` and
`first_diagonal`. Give an even number of side panels. In `cross_positions`
give one station between consecutive diagonals. On a square section,
omit `cross_tubes` for single ties that alternate between the top and
bottom at the level where the diagonals meet.

For full-width blocks with ties on both faces, set
`cross_tubes = "paired-frames"`. This layout allows rectangular sections.
Place both a top and a bottom tie at every station. Count from the
start frame as zero. The end frames and each even station also have
two posts. Give `frame_cutback` from the chord axis to the flat on the
frame tubes and ties. The gussets remain on the two end frames only.

Record the internal braces separately with
`section_braces` and `first_section_brace`. Omit `plan_spans`,
`plan_brace_od` and `side_offsets`. Explain the measured layout in `notes`.

Give `cross_od` equal to `chord_od` and record `cross_wall`. The end frames
at `frame_inset` carry four flat strips on the outer face. Their short and
long edges run at 45 degrees across each corner. Measure `gusset_setback`
and `gusset_width` normal to these edges. Measure `stack_inset` from
the nearest pin. The seat is one plate thickness above the lower chord
tangent at its underside. The block fits the chords above and below.
Measure the lip outwards from the chord centre and the foot downwards
from the lower saddle centre. Locate two holes across the seat at the block
centre. The Standard model uses the measured taper above a straight
bore that stops at the block surface. Explain the fit in the record.

**Inset bolted frames with stacking feet.** With two inset side bars
and sloped frame ends, the four foot plates can sit against flat
rectangular tubes. Give the same foot sizes as for the lower centre
rail layout below. Leave out the rail itself. Measure `stack_offset`
from the centre lines of the end frame and the chord. Each interior
station in `cross_positions` carries a top and a bottom tie. Give
`frame_cutback` for the flat on each tie and the outside edge of each
sloped frame member. The cut must still clear the chord. The side
diagonals have hollow ends cut at the inside chord tangents. Measure
`diagonal_spans` on their axes extended to the chord centres.
Both details keep the feet under the bottom chords.

Use the same four feet with corner plates on rectangular tubes and
alternating ties. Specify `panel_nodes`, `panel_run` and `first_diagonal`.
Leave out `diagonal_spans` and `cross_positions`. Each internal node has
one tie where the two diagonals meet. The first tie is on top if the
first diagonal rises. The plan shows the upper ties and feet. Keep the
bottom ties clear of the feet. Diagonals
normally follow the chord surface. Set `diagonal_cut = "flat"` for hollow
webs cut parallel to the inner chord tangents. Record the evidence for
each length in `notes`.

For either bolted layout, a centred bore is the default. To move the
bore along the diagonal strip, subtract `stack_hole_shift` from
`stack_offset` at the frame and add it at the chord. This is the
distance along each axis. Keep the counterbore and countersink clear
of the frame.

**Short corner feet with alternating ties.** Use a square section. Keep the fork sizes,
alternating ties and internal braces. Replace `stack_inset`, `stack_bevel`,
`stack_hole_pitch`, `stack_lip` and `stack_foot` with `stack_offset`,
`stack_block_hole` and `stack_saddle_drop`. Give `stack_width` perpendicular
to the diagonal edges. Place the bore `stack_offset` inwards from both
rail axes. The plate sits directly above the lower chord axis. In Standard
its tapered opening narrows to `stack_hole` then steps out to
`stack_block_hole` at the plate underside. The lower saddle has the
chord radius. Its centre lies below the foot by `stack_saddle_drop`.
Omit the centre rail and the recess sizes.

**Individual corner feet and a lower centre rail.** This arrangement also
supports a rectangular box. Give the outside width across the ties and the
outside height across the posts. Leave the feet out of `height` and give their
projection in `stack_depth`. Measure the side diagonals between the upper and
lower chord axes, separated by `height` minus `chord_od`. Use the horizontal
fork and diagonal gusset sizes above. Replace `stack_inset`, `stack_bevel` and
`stack_hole_pitch` with the five fields `backbone_od`, `backbone_wall`,
`stack_offset`, `stack_counterbore` and `stack_counterbore_depth`. The lower
rail runs between the end frames at the height of the lower chord axes. Use the
same diameter as the ties. Each position in `cross_positions` now gives a
matched pair of upper and lower ties, independent of the side panel count. Do
not give `section_braces`. Enter the actual `diagonal_spans` at chord centres.
The saddle at each end of a diagonal also clears the adjacent tie.

There is one diagonal plate and one foot below each lower corner.
Measure `stack_width` across the strip, normal to the diagonal edges.
The hole runs vertically, `stack_offset` inwards from both the chord
and the end frame axes. Its taper is on the top face. The bore runs
through the foot and widens at the underside. Measure the lower recess
depth from the bottom flat. The Simple model leaves these holes out.

If both ends of every chord show paired transverse holes, give
`side_hole_diameter`, `side_hole_inset` and `side_hole_pitch` on that product. They describe two openings
along y at chord height. Measure the first centre from the nearest pin
plane inwards. Give the spacing to the second centre. Record the basis
for each estimate, including the interpretation of the openings.
Only Standard shows these holes.

**Welded receivers.** Use all seven fields from `receiver_rings` to `pin_exit`
on a series of straights with open chords and pin holes.
Give `chord_od`, `chord_wall` and `brace_od`. Leave out `end_plate`.
List loose connectors, pins and clips in `joint_hardware`. With the
default bore taper and bands, the pin opening must fit entirely between
35% and 90% of the receiver length.

By default the pin holes follow the section diagonals. With
`pin_layout = "top-vertical"`, the two upper holes run parallel to z
and the lower two parallel to y. The larger openings face outwards,
upwards on the upper chords and towards the sides on the lower chords.
With `pin_layout = "horizontal"`, all four pin axes run parallel to y.
The larger openings face the sides. A half turn preserves this layout.
With `pin_layout = "upper-diagonal"`, the larger openings point upwards
and out towards the sides at 45 degrees on both levels. The lower pin
axes are parallel to the upper axes on the same side. Connect keeps the
two sections at the same roll angle to align the pins.

Where a drawing shows a circular cap on the chord behind each receiver,
give both `insert_cap_offset` and `insert_cap_diameter`. Give the pair
once on the series if the sizes are common, or on each straight with
caps if the sizes vary. Never split the pair or give it at both levels.
Keep the diameter below `chord_od` divided by √2. From each end, the
entire cap must lie beyond `receiver_length` and before the midpoint
of the straight. Give `insert_cap_layout` on every straight with caps
and omit `end_fitting` except with `cross_tubes = "top-ladder"`. Where
a straight has its own receiver, check the cap against the replacement
length as well. By default the caps are solid disks with
flat faces tangent to the chord. Only a documented through pin pierces
the chord wall at this position.

For a collar wider than the chord, give `cross_section_reference = "centres"`.
The receiver diameter must fit within both the width and the height between
chord centres. The mouth of such a collar can exceed the chord bore only
when both measured profiles below show how it narrows to fit.

For measured profiles, give both lists of axial distances and radii.
Set `receiver_rings = 0` only with both lists, for an ungrooved receiver.
Start each at the end face (`x = 0`) and give at least two samples in
strictly increasing x order, except for the inner step described below.
Treat both profiles as estimates.

- End the outer profile at `receiver_length`, below the chord radius.
  Keep every outer radius at most `receiver_od / 2` and strictly above
  `receiver_bore / 2`. On an enlarged collar, the outer radius may drop
  below the mouth radius after the pin band. The two profiles must stay
  strictly apart, including along the lines between samples.
- Start the inner profile at radius `receiver_bore / 2`. Keep every radius
  positive and at or below that value. Keep it above `pin_hole / sqrt(2)`
  until the step below, or throughout if there is no step. Behind an enlarged
  collar the bore must also stay inside the chord. End beyond
  `receiver_length` but before half the shortest product length, at a
  radius smaller than the inside radius of the chord.
- For these profiles a flat band replaces the 35% to 90% rule. On each
  profile, two consecutive samples must span `pin_hole` centred on
  `pin_offset` plus at least 1% of `receiver_length` on each side. Use
  radius `receiver_od / 2` for both outer samples and the final bore radius
  for both inner samples unless there is an internal step.
- If the bore narrows in one square step after the pin band, repeat the
  distance once at the smaller radius and keep that radius to the back.
  For example, an inner profile ending in `[48, 13], [48, 12.5], [84, 12.5]`
  uses a radius of 13 mm at the pin and 12.5 mm behind the step.

For a square receiver series with a nominal outside size, use
`chord_pitch` only if the maker's drawing gives different geometry.
Keep the published `width` and `height`. Cite the drawing and explain
the difference. A spacing measured from geometry is estimated. Both
mesh details and the plan use that spacing between adjacent axes, so
the model measures `chord_pitch + chord_od` across the chords.

Use `frame_inset` to locate both end frames independently of any section
braces. Otherwise give at least two `section_braces` positions. The first
and last locate the frames. List positions in strictly increasing order.
For tubular frames, allow at least half a frame tube diameter beyond
each receiver to the frame centre and more than one diameter between
centres. The diameter is
`cross_od` or, if absent, `brace_od`. With `sides-and-top`, the posts
and upper frame tube use `brace_od`. With `top-ladder`, the posts and
lower frame tube use `brace_od`. Keep section braces, panel boundaries
and measured runs or spans within the two frame centres.

For a right triangular gusset at every corner of both end frames,
give `corner_gusset_leg` and `corner_gusset_thickness` together. Measure
each leg from the intersection of the inside edges of the two frame tubes.
Centre the plate on the frame along x. The gussets appear only at
standard detail. Use a box with receivers,
`frame_inset` and `cross_od`. The chord diameter must be at least the
frame tube diameter and less than √2 times that diameter. Keep the
thickness below the frame tube diameter and leave a gap between adjacent
gussets. Omit frame plates, offset posts, centre frames and section braces.

A straight with two tubular end frames can override `frame_inset` with
`frame_centres`. Give both measured positions from the start end and
cite the drawing in `notes`. Use a box with receivers and
`diagonal_faces = "all-rotated"`. Give `panel_nodes` between the two
frame centres, or omit the nodes on a spacer with `brace_panels = 0`.
Use plain frames without section braces, separate posts or additional
cross tubes. Leave out bent rods, independent spans, runs, pitches and
per-piece end fittings.

For a square receiver series with a plate at each end frame, give all
five frame plate dimensions and `frame_inset`. The pitch between chord
axes must exceed the chord diameter. The plate must be at least as wide
as the pitch and narrower than the pitch plus the chord diameter divided
by √2. This keeps each outer corner within its chord notch. The opening
corner radius must be less than half the smaller opening dimension.
For square edges, keep both opening dimensions smaller than the clear
gap between chords.

For a fully rounded outer edge, give `frame_edge_radius` equal to half
the plate thickness. Measure `frame_plate_size` over the widest part of
the round. Subtracting twice the radius gives the width of each flat
face, which must still reach the chord centres. The opening may extend
past the inside tangents of the chords if its straight runs are shorter
than the clear gap. Both opening dimensions must be smaller than the
pitch minus the chord diameter divided by √2 to clear all four notches.

Use `diagonal_faces = "all-rotated"` and measured `panel_nodes`. For bent
rods, give `bend_radius` and, where present, `end_bend`. Omit frame posts,
cross tubes and section braces. Keep both faces of each plate clear of
the receivers and the web ends. If a piece differs from the series inset,
record the two plate centres as distances from the start end. For example,
`frame_centres = [48.1728, 201.1728]` on a 250 mm piece puts the second
centre 48.8272 mm from the far end. Explain the measurements in `notes`.

Where the vertical posts stand closer to the joint than the horizontal
tubes, use `frame_post_inset` and `section_brace_span` together. Give
`cross_od` for the horizontal tubes and `brace_od` for the posts and
diagonals. The posts fit within the depth of the end cross tubes. Omit
`frame_inset` and locate the end cross tubes with the first and last
`section_braces` positions. Each section diagonal lands on a pair of
horizontal tubes, centred about y = 0. Leave at least a brace diameter
between each landing and the adjacent post axis.

This layout uses welded receivers, `diagonal_faces = "sides"` and
`cross_tubes = "alternating"`. Give `panel_nodes` on each straight.
The ordinary cross tubes alternate at inner panel boundaries. Wherever
a section diagonal meets a single cross tube, the model adds its partner.

**Chamfered plates.** For a series with exposed chord ends and bars with cut
corners, give the fields from `end_plate_inset` through `end_frame_alignment`
together, apart from the optional `end_plate_return_height` and `end_frame_setback`.
They need `end_plate`, `end_plate_bar`, `bolt_centres`, `bolt_hole`, `chord_od`
and `chord_wall`. The wall must be thinner than the chord radius.
Leave out `end_plate_recess`.

- With `end_plate_bars = "sides"`, `end_plate_height` runs vertically.
  By default the return fills the space behind the bar between the frame
  members. Give `end_plate_return_height` to leave equal gaps at both ends.
- With `end_plate_bars = "top-bottom"`, the same profile is turned a quarter
  turn. Measure `end_plate_height` across the section and `end_plate_inset`
  down from the top. Omit `end_plate_return` for flat bars without a flange.

With either pair of flat bars and `end_frame_alignment = "outside"`, use
`end_frame_setback` to move all four frame members equally inwards.
Omit the setback for flush frames. A setback allows flat side bars
without a flange. Omit `end_plate_return`, `end_frame_wall` and
`end_frame_cut` when giving a setback. The frame centres may reach the
chord centres. Keep the bolt openings clear of the frame.

For a rectangular bolt pattern, give `bolt_centres` across the section
and `bolt_centres_vertical` up the section. Both are full centre distances
measured on the end view. The directions stay the same with horizontal
bars. Omit the second pitch for a square pattern.

For four holes in a row on each top and bottom bar, give
`bolt_centres` between the outer two centres and `bolt_centres_inner`
between the inner two. Centre both pairs across the section. Use the
same `bolt_hole` diameter and vertical pitch for both pairs. Keep the
holes clear of one another and the frame behind them. Omit
`bolt_centres_inner` for two holes per bar.

For **four-hole bars on round frames**, give `end_plate_bars = "top-bottom"`
and `cross_tubes = "alternating-frames"`. Use the outside section size
and set `cross_od` equal to `chord_od`. The round tubes set the frame
size and position. Omit the rectangular frame dimensions and alignment.
Measure the chamfers, span and inset as for flat horizontal bars. Keep
the inset at most one chord radius. If the inner edge folds back behind
the plate, give its reach from the back face as `end_plate_return`, up
to the post axis. The return has the plate thickness and runs between
the inside tangents of the posts. Allow for it when checking the holes.
Use the round frame stations, cutback and brace positions described below.
Where the drawing or perspective shows uneven spacing, list each
intermediate station in `cross_positions`, excluding the two end frames.
There is one station between adjacent panels. Count from zero at the
first end frame. Even stations carry complete frames and odd ones carry
two ties. Each side span must fit its own bay and leave the posts clear.

If the upper ties between frames have the same diameter and cut as the
lower ones, set `upper_tie_od` equal to `cross_od`. This permits half
turns at the joint. Otherwise omit it to use the brace diameter for
those upper ties and keep them on top. List any unpublished tube walls
in `not_published`.

On sloped end frames with side bars and paired ties, give `cross_wall`
for the tie wall. Use `frame_cutback` for the tie shoulders when the tie
diameter equals the chord diameter. Leave out `cross_tubes`. Where
there are no side posts, omit `brace_verticals` and give `cross_positions`
for the paired upper and lower tie centres measured from the first plate.

With `brace_verticals`, if the side webs stop flat at the inside
chord tangents, give `diagonal_cut = "flat"`
with `brace_wall` and `diagonal_run`. Internal diagonals still run from
one side of the section to the other.

The bars must meet the frame and leave a gap between them. The 45° cuts
must clear the chords and leave part of each edge intact. An inner return
is as thick as the plate and must fit behind it up to the frame.
The whole of each bolt hole must clear the cut,
the other edges, the return and the frame behind it. The plates, returns
and frames at opposite ends must leave space between them.

**Blocks with chamfered plates.** A corner block in such a series needs
`end_plate_bars = "sides"` and `through = "x"` or `"y"`, also without a `size`.
A block with top and bottom bars is refused for now. So is a block in a series
that gives `bolt_centres_vertical`, `end_plate_return_height`,
`end_frame_setback`, `end_frame_wall`, `end_frame_cut` or any of the four
`end_insert_` sizes. The sides where the through tubes end are the end sides.
The other two upright sides are the long sides. Three series fields are for
blocks alone, for a maker whose blocks differ from the straights:
`block_frame_depth`, `block_frame_width` and `block_end_chamfer`. Where one is
left out, the straights' figure holds.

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

**Sloped frame cuts.** If the rectangular tubes behind chamfered plates
have sloping ends, give both `end_frame_wall` and `end_frame_cut` on the
series. Use `end_frame_alignment = "outside"` and a frame width equal to
the chord radius. The wall must be thinner than half the smaller of
`end_frame_width` and `end_frame_depth`. Measure the difference between
the inner and outer ends of one cut along the tube. It must be positive
and less than `end_frame_width`. To keep opposite cuts apart, the distance
between adjacent chord centres must exceed twice the diagonal of a
rectangle with sides `end_frame_width` and `end_frame_cut`.

**End inserts.** On straights with chamfered plates and thickened chord
ends, give all four fields from `end_insert_bore` to `end_insert_clearance`
together. Include the exposed lip in the depth. To allow room for the
insert wall, the bore plus twice the radial clearance must be less than
`chord_od - 2 * chord_wall`.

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
| `finish` | the only finish for these part numbers, e.g. where black and bare versions have different weights | optional, otherwise all series finishes apply | one name from `finishes` |
| `length` | length of a straight | yes, straight only | quantity in `mm`, never estimated |
| `size` | outside size of a corner block | yes, junction only | `{ x = ..., y = ..., z = ... }`, each a quantity in `mm`, never estimated, and at least twice `chord_od` once the plates of the ways on that axis are taken off |
| `extent` | distance from the point where the centre lines of the joined trusses meet to a face, where that is not half the size | no, junction only | quantities in `mm` named `+x` `-x` `+y` `-y` `+z` `-z`; the two on an axis add up to the size |
| `ways` | the faces that take a truss end | yes, junction only | list of 2 to 6 different faces, such as `["+x", "-y"]` |
| `brace_panels` | count the diagonals on one face from end to end (a V is two panels). Say in `notes` where you counted them | warns, box straight | whole number, 1 or more, or 0 for a receiver piece without lengthwise panels |
| `panel_nodes` | estimated positions of the panel boundaries along x from the start end | optional on a straight with `notes` and a recorded or explicitly unpublished panel count; not with `frame_every` | at least two numbers in mm, one more than the panel count, strictly increasing and strictly inside the length |
| `top_panel_nodes` | estimated positions of the top and bottom panel boundaries along x | optional with `diagonal_faces = "all"` and `panel_nodes` | as many positions in mm as `panel_nodes`, with the same limits |
| `bend_radius` | centreline radius of each turn in a continuous round rod | optional with measured `panel_nodes` on all four faces | quantity in `mm` |
| `end_bend` | the rod ends at the apex of a final bend | optional with `bend_radius` | true or false, default false |
| `end_fitting` | receiver or plate dimensions for this piece | optional with measured receiver profiles or chamfered bars | table, see below |
| `corner_plate_offset` | perpendicular distance from the chord axis to the nearer diagonal edge of a corner plate | required with `end_plate_bars = "clipped-corners"` | estimated quantity in `mm` |
| `corner_plate_radius` | round on the two diagonal edges of the mating face | optional with `end_plate_bars = "clipped-corners"` | estimated quantity in `mm` |
| `corner_plate_gap` | clear gap between adjacent clipped plate ends | optional on rectangular frames with square plate edges | estimated quantity in `mm` |
| `plate_corner_cut` | length cut off along each edge of an outer plate corner on this straight | with the perimeter radius and one bolt mouth size | estimated quantity in `mm` |
| `plate_edge_radius` | radius around the front perimeter of each plate bar | with `plate_corner_cut` | estimated quantity in `mm` |
| `bolt_edge_radius` | radius at the front mouth of each bolt hole | rounded mouths only | estimated quantity in `mm` |
| `bolt_edge_bevel` | axial depth and radial width of the 45° cut at each bolt mouth | bevelled mouths only | estimated quantity in `mm` |
| `plate_return_radius` | radius of the two rear corners of the return in section | optional with rounded plate edges and a return | estimated quantity in `mm` |
| `insert_cap_offset` | distance from each end face to the cap centre along x | with `insert_cap_diameter` when cap sizes vary by straight | quantity in `mm` |
| `insert_cap_diameter` | outside diameter of the cap face | with `insert_cap_offset` when the series omits both sizes | quantity in `mm` |
| `insert_cap_layout` | directions the insert caps face on both ends | required when the series or straight gives cap sizes | `horizontal`, `negative-y-vertical` or `top-vertical` |
| `insert_cap_inner_diameter` | inside diameter of the cap face | slotted caps only | quantity in `mm` |
| `insert_cap_slot_angle` | full angle of the gap in the cap | slotted caps only | number in degrees, estimated |
| `insert_cap_bevel_angle` | angle the outer bevel makes with the cap axis | slotted caps only | number in degrees, estimated |
| `insert_pin_hole` | hole diameter through the chord and rear passage | through pin only | estimated quantity in `mm` |
| `side_hole_diameter` | diameter of the transverse chord holes | optional with individual corner feet or mixed vertical forks | estimated quantity in `mm` |
| `side_hole_inset` | distance from the pin plane to the first transverse hole | optional with individual corner feet or mixed vertical forks | estimated quantity in `mm` |
| `side_hole_pitch` | spacing from the first transverse hole to the second | optional with individual corner feet or mixed vertical forks | estimated quantity in `mm` |
| `side_hole_last_pitch` | spacing from the second retaining pin to the third | with hollow pins on mixed vertical forks | estimated quantity in `mm` |
| `side_hole_bore` | inside diameter of the retaining pins | with hollow pins on mixed vertical forks | estimated quantity in `mm` |
| `insert_pin_shank` | outside diameter of the slotted pin behind the bevel | through pin only | estimated quantity in `mm` |
| `diagonal_cut` | how side diagonals meet the chords | optional on corner plates with stacking feet or sloped frames with side posts | `flat` for a tangent cut |
| `panel_run` | measured run along x between the chord axes for each diagonal, centred in its panel | optional with `panel_nodes`, not with `diagonal_run` or `frame_every` | positive number in mm, estimated; the centre line of no diagonal reaches past an end of the straight, or with receivers past an end frame, so leave room for the thickness of the brace |
| `opposed_panel_offset` | shift along x of the diagonals on the bottom and +y faces | optional with `panel_run` and `diagonal_faces = "all-opposed"` | finite signed number in mm, estimated |
| `opposite_spans` | estimated diagonal positions along x on the bottom and +y faces | optional with matching or rotated faces, `panel_nodes`, `frame_inset` and `notes` | one `[start, end]` pair in mm per panel |
| `diagonal_directions` | direction of each span on the −y face | optional with `diagonal_spans`, replaces `first_diagonal` | one `"up"` or `"down"` per pair |
| `diagonal_spans` | estimated ends of each diagonal along x from the start end | required for `sides-and-top`, `top-ladder`, independent ties on round end frames, `alternating-frames`, `crossed-ends` or `plan_brace_od`, optional on `all-rotated` or `sides` with `cross_positions` | one `[start, end]` pair in mm per panel, with `brace_panels` and `notes` |
| `top_spans` | estimated ends of each top diagonal along x from the start end | required with `sides-and-top`, `top-ladder` or `plan_brace_od` with receivers | one `[start, end]` pair in mm per panel |
| `bottom_spans` | estimated ends of each bottom diagonal from the start end | on castor sections only when they differ from `top_spans` | one `[start, end]` pair in mm per panel |
| `omit_gussets` | omit all eight inboard end gussets on this length | optional with `full-frames`, explain in `notes` | boolean, defaults to false |
| `frame_cutback` | distance from each chord axis to the flat cut on the tube | with gusseted or sloped frames, required with castors on receiver boxes, independent ties on round end frames, `alternating-frames`, `paired-frames`, `full-frames` without `intermediate_post_od`, `cable-ladder` or bolted stacking feet on sloped frames with side bars | estimated quantity in `mm` |
| `internal_frames` | centres of internal frames or pairs of ladder supports | required with `cable-ladder`, optional with `crossed-ends` or on other castor sections | strictly increasing estimated x positions in mm |
| `castor_diameter` | outside diameter of one wheel | with `castors` | quantity in `mm`, estimated on receiver boxes |
| `castor_tie_wall` | wall thickness of the full-width castor tie | required with `cable-ladder`, optional on other paired castors at the same x | quantity in `mm`, estimated on receiver boxes |
| `castor_stud_height` | exposed height including nut and washer above each bar | with `cable-ladder` | quantity in `mm` |
| `castor_trail` | distance from swivel axis to axle along the truss | with `rolling-frames` | quantity in `mm` |
| `rolling_height` | overall height from the floor to the top of the chords or enlarged collars | with `castors` | published quantity in `mm`, may be estimated with `rolling-frames` |
| `castors` | swivel pivot positions and wheel directions | with `castor_diameter` and `rolling_height` | one estimated `[x, y, yaw]` triple per wheel, in mm, mm and degrees |
| `side_offsets` | estimated offsets along y of the side brace axes at the two chord levels | optional with separate `plan_spans` | one signed pair in mm per side span, same direction on both faces |
| `plan_spans` | estimated ends of each top and bottom diagonal along x from the fork pin | with fork and tongue ends and `plan_brace_od` | one `[start, end]` pair in mm per bay between ties or end frames |
| `rail_starts` | measured X of the first hole in each length of centre rail | with `square-sockets` | one number in mm for each bay |
| `rail_counts` | holes in each length of centre rail, starting at the tongues | with `square-sockets` | one positive integer for each bay |
| `leg_bore` | diameter of the open vertical bore | with `leg-sockets`, `square-sockets` or `video-sockets` | quantity in `mm` |
| `leg_front` | distance from the centre plane to the bore on the negative y side | with `leg-sockets`, `square-sockets` or `video-sockets` | quantity in `mm` |
| `leg_rear` | distance from the centre plane to the bore on the positive y side | with `leg-sockets`, `square-sockets` or `video-sockets` | quantity in `mm` |
| `cross_positions` | estimated centres of paired tubes, staggered ties, bottom rails or ladder rungs along x from the start end | optional with `sides`, required with `sides-and-top`, `top-ladder` or independent ties on round end frames | strictly increasing numbers in mm inside the length, or `[]` for no pairs on `sides` |
| `cross_faces` | faces carrying a tie at each `cross_positions` station | optional for independent ties on round end frames with corner plates | one `"top"`, `"bottom"` or `"both"` per station |
| `first_diagonal` | direction of the first diagonal on the −y side from the start end | required with `sides-and-top`, `top-ladder`, independent ties on round end frames, `alternating-frames`, `crossed-ends` or `plan_brace_od` with receivers, optional with `sides`, `all`, `all-rotated` or, with `panel_nodes`, `all-opposed` | `up` or `down`, also `crossed` with `crossed-ends` |
| `first_top_diagonal` | direction of the first diagonal on top | required with `sides-and-top`, `top-ladder` or `plan_brace_od` with receivers, optional with `panel_nodes` and `all` or `all-opposed` | `up` or `down`, defaults to the side direction for `all` and `up` for `all-opposed` |
| `frame_centres` | estimated end frame centres along x from the start end, overriding `frame_inset` | optional with `notes` on plain tubular frames or frame plates | two increasing numbers in mm |
| `section_braces` | places of braces inside the truss, from the start end. Explain the measurements in `notes` | straight only, required with `sides-and-top`, `alternating-frames` or independent ties on round end frames | list of numbers in mm, inside the length |
| `through` | the axis along which the tubes of a block run through from face to face | junction only; needs `end_plate_bars = "corners"` or chamfered plates; a block with chamfered plates needs it | `x`, `y` or `z`; with chamfered plates `x` or `y` |
| `side_braces` | braces in the long sides of a block; say in `notes` what you measured them on | no, junction only; needs `through` of `x` or `y` and `chord_wall` | list of `{ side = "+y", low = 90.0, high = -90.0 }`, see below |
| `section_directions` | direction as y increases, one per position in `section_braces` | required with `sides-and-top`, otherwise optional instead of `first_section_brace` | list of `"up"` or `"down"` |
| `second_section_brace_od` | diameter of a thinner second internal diagonal | optional on a straight with two `section_braces` and `alternating-frames` | quantity in `mm` below `brace_od` |
| `first_section_brace` | direction of the first brace inside the truss as y increases | required with `alternating-frames` or independent ties on round end frames, otherwise optional on a straight with `section_braces` | `up` or `down` |
| `weight` | weight of the piece | yes | quantity in `kg`; estimated only when [worked out from a weight per length](#a-quantity) |
| `power` | power it draws | no | quantity in `w` |
| `status` | how far it has been checked | yes | `draft`, `checked` or `approved` |
| `status_reason` | why it is a draft | give one on every draft; `validate` asks for it only where a [missing fact](#what-is-missing) needs it, and otherwise the coverage page says `no reason given` | text |
| `rev` | revision of the record | yes | whole number, 1 or more |
| `discontinued` | the maker no longer sells it | no | `true` or `false` |
| `not_published` | what the maker does not publish | no | list of names |
| `not_recorded` | what the maker prints and the record leaves out | no | list of names; needs `notes` |
| `notes` | what a reader should know, in your own words | required with `not_recorded`, `brace_panels = 0`, `panel_nodes`, `opposite_spans`, `diagonal_spans`, `frame_centres` or `cross_positions`. Also give them where `brace_panels` or `section_braces` were counted or measured | text |

A straight may not have `ways`, `size`, `extent`, `through` or `side_braces`. A junction may
not have `length`, `brace_panels`, `panel_nodes`, `top_panel_nodes`, `bend_radius`, `end_bend`, `end_fitting`,
`plate_corner_cut`, `plate_edge_radius`, `bolt_edge_radius`, `bolt_edge_bevel`, `plate_return_radius`,
`corner_plate_offset`, `corner_plate_radius`, `corner_plate_gap`,
`insert_cap_offset`, `insert_cap_diameter`, `insert_cap_layout`, `insert_cap_inner_diameter`,
`insert_cap_slot_angle`, `insert_cap_bevel_angle`, `insert_pin_hole`, `insert_pin_shank`,
`side_hole_diameter`, `side_hole_inset`, `side_hole_pitch`,
`side_hole_last_pitch`, `side_hole_bore`, `panel_run`,
`opposed_panel_offset`, `opposite_spans`, `diagonal_spans`, `top_spans`, `bottom_spans`,
`internal_frames`, `frame_cutback`, `second_section_brace_od`, `omit_gussets`, `castor_diameter`, `castor_tie_wall`, `castor_stud_height`, `castor_trail`, `rolling_height`, `castors`,
`plan_spans`, `side_offsets`, `diagonal_directions`,
`cross_positions`, `cross_faces`, `diagonal_cut`, `first_diagonal`, `first_top_diagonal`, `frame_centres`, `section_braces`, `section_directions`,
`rail_starts`, `rail_counts`, `leg_bore`, `leg_front`, `leg_rear`
or `first_section_brace`.

**Bolted ends with a lower centre rail.** Use the four corner plates
below on round end frames. Omit the plate returns, fork dimensions,
gussets, `cross_tubes`, `frame_cutback` and `frame_inset`. Each end
frame axis sits half a chord diameter behind the plate. Measure
`length` between the outside plate faces and all longitudinal
positions from the start face.

Give `backbone_od` and `backbone_wall` for the lower centre rail.
Match the rail, end frame and tie diameters to `chord_od`. Each
`cross_positions` entry places an upper and a lower tie without
intermediate posts. The centre rail meets every lower tie and both
end frames. Use the four individual feet with centred bores. Give
`diagonal_spans` at the chord axes and set `first_diagonal` from the
side view with the feet down. Leave out internal diagonals.

**Corner plates.** On a box straight,
use `end_plate_bars = "clipped-corners"` together with `diagonal_faces = "sides"`.
Give outside dimensions unless using the independent ties on round frames
below, which also accept chord centres. There are four separate plates at each end, each a strip between two parallel
diagonal edges. Where each part fills its corner of the section and is cut off
once, use `corners` instead (see Corner parts). Give `end_plate` for their
thickness, `bolt_centres` across the section and `bolt_hole` for the diameter.
The pattern and section are square by default. For a non-square section
on round frames, give `bolt_centres_vertical` up the section as well.
Each hole centre must be the same distance inward from both adjacent
chord axes. The two bolt spacings therefore differ by the same amount
as the outside width and height.

Measure `corner_plate_offset` from a chord axis towards the centre of
the section, perpendicular to the nearer 45° edge. It must exceed the
chord radius. Measure `end_plate_bar` between the two parallel diagonal
edges in the same direction. Multiply their combined distance by √2.
For a plate with four edges, add any extension beyond the chord axis on
the perpendicular side. This sum must stay below half the smaller chord pitch.

For a six-sided plate on rectangular tubes, give `corner_plate_gap` across
the two short flats facing each other. Each flat stops at the inner face
of its rail. The combined distance multiplied by √2 must equal half the
chord pitch less half the gap. Omit `corner_plate_radius` on these plates.

A return follows the longer diagonal edge behind the plate and takes
the plate thickness. If the drawing shows a round on both
diagonal edges of the front face, give `corner_plate_radius` below the
plate thickness. Keep each hole clear of the rounded edges, return
and both frame tubes.

Use `cross_od` equal to `chord_od`, and `brace_od` at most half that
size. Give `chord_wall`, `cross_wall` and `brace_wall`, each below its
tube radius. Measure `frame_cutback` from the chord axis to the flat cut
on the frame tubes and lower ties. It must be below the chord radius.

For **rectangular end tubes**, use `cross_tubes = "alternating"`.
Give `end_frame_depth`, `end_frame_width`, `end_frame_alignment = "outside"`,
`end_frame_wall` and `end_frame_cut` as for sloped end cuts. Measure
`end_plate_inset` to each outer edge from the outside of the section.
Keep it below the frame width so the plate overlaps both tubes. The
extension beyond each chord axis equals the chord radius less this
inset. Keep `end_plate_return` within the depth of the frame. Omit
`end_plate_height` and `end_plate_chamfer`. Use `panel_nodes` and
`panel_run` to place the side braces and alternating cross tubes.

For **round frames**, omit
`end_plate_return` for flat plates. For a plate with a flange, give one
chord radius for `end_plate_return` to reach the first frame axis.
The end frame axes sit `end_plate + chord_od / 2` from the ends.

For **independent ties on round end frames**, use a square section without
feet or a centre rail. Omit `cross_tubes`. By default each `cross_positions`
entry places a tie across the top and another across the bottom.
For staggered ties, give `cross_faces` in the same order as the positions,
using `"top"` or `"bottom"` for a single tie and `"both"` for a pair at
one position. Each tie takes the same `cross_od` and `frame_cutback` as
the end frames. Leave more than a tube diameter between consecutive
stations on each face, including the end frames. Ties on opposite faces
may be closer. Only the end frames have posts. The plan shows the upper
ties and end frames. The standard model includes the lower ties.

Give one `diagonal_spans` pair per side panel at the chord centres.
Both sides alternate from `first_diagonal`. Keep the saddles clear of
each other, the ties on the same chord and the posts. Give `section_braces` separately
in increasing order between the end frames. They alternate from
`first_section_brace`, with `up` rising from −y to +y. Leave more than
the sum of the radii between a section brace and any frame or tie.
Keep the section braces clear of each other and the side diagonals.
Explain how you measured all three sets of positions in `notes`.

For **alternating round frames**, use `cross_tubes = "alternating-frames"`
and a positive even `brace_panels` count. Divide the length between
the end frames into that many equal intervals unless `cross_positions` gives the
intermediate stations. Each interval must be longer than `cross_od`.
Starting at zero, even stations carry complete frames. Each odd station
has a lower tie of diameter `cross_od` and an upper tie of diameter
`brace_od` unless `upper_tie_od` specifies equal ties on four-hole bars.
The plan shows the plates, frames and ties.

Give one `diagonal_spans` pair strictly inside each interval. Alternate
from `first_diagonal` on both sides. Keep the saddles clear of the
posts and each other. Omit `panel_nodes` and `brace_pitch`.
Give `section_braces` in increasing order between the end
frames. Leave more than the sum of the tube radii between a section
brace and any frame or tie. Keep section braces more than one brace
diameter apart. They must also clear the side diagonals. On the first
internal brace, `first_section_brace = "up"` rises from −y to +y. Subsequent
braces alternate. With two braces, use `second_section_brace_od` only
when the one farther from the start is thinner. Clearances still use
`brace_od` for both. Explain the measurements and the permitted joining
orientations in `notes`. Keep any thinner ties on top.

**Rounded plate edges.** Give `plate_corner_cut`, `plate_edge_radius` and
one of `bolt_edge_radius` or `bolt_edge_bevel` on a straight with chamfered plates.
`plate_corner_cut` replaces `end_plate_chamfer` for this straight alone.
Measure it at the full outline behind the rounded front edge. The edge
radius and the bolt mouth size must each be smaller than the plate thickness. The flat front face must retain
part of each edge after the perimeter moves inward by `plate_edge_radius`,
measured perpendicular to each edge including the 45° cuts. At the front
face the hole diameter increases by twice the bolt mouth size. Each wider
mouth must clear the reduced outline. The through bore must still clear
the return and frame. If the return has a rounded free edge, give
`plate_return_radius` up to half the plate thickness and smaller than
the return depth. Two quarter circles meet in a semicircle at the limit.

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
diagonal falls on the −y side and rises on the +y side by default. The
top starts at −y and the bottom at +y. From the side or above, each
pair of opposite faces projects as an X. Count just one face.

With measured `panel_nodes`, set `first_diagonal` for the −y side and
`first_top_diagonal` for the top independently. On top, `up` runs from
−y to +y as x increases. The opposite face always reverses direction.
Omitting either field keeps that pair's default. Use one grid for all
four faces and omit `panel_run` and `opposed_panel_offset` when giving
either direction.

If the drawing staggers opposite diagonals, measure `panel_nodes` and
`panel_run` on the top and −y faces. Set `opposed_panel_offset` to shift
the bottom (−z) and +y face diagonals along x. A positive value moves them
towards the far end, a negative one towards the start. Omit it for no
shift. The frames and internal section braces stay in place. Both pairs
of diagonals must fit within the length and between any receiver frames.

**Continuous bent rods.** Use `bend_radius` for a single round rod per
face. Give `frame_inset` and at least two panels. Use `panel_nodes` for
the x positions of the bend centres. At each free end measure x where
the rod axis meets the inner surface of the chord. If the last end
turns parallel to the chord, set `end_bend = true` and give the centre
of that last bend instead. Each bend must have a radius greater than
the rod radius and fit between the chords. Leave more than two bend
radii between nodes. Omit separate runs, spans and verticals.

**Different end fittings.** When the inset and drilling vary between lengths
of a series with chamfered bars, supply both `end_plate_inset` and
`bolt_hole` in `[product.end_fitting]`. Use the series measurement rules
and keep receiver dimensions out of this table for plated ends.

If the maker draws a different receiver on
one length, keep its dimensions together under `[product.end_fitting]`
at the end of that product. Supply the eight quantities `chord_wall`,
`frame_inset`, `receiver_length`, `receiver_od`, `receiver_bore`,
`pin_offset`, `pin_hole` and `pin_exit` and the two lists
`receiver_outer_profile` and `receiver_inner_profile`. They follow the
same rules as the series fields. Both the series and the piece need a
measured profile. Other lengths keep the series dimensions.

**Insert caps.** With `insert_cap_layout = "horizontal"`, the caps on
both levels face outwards along y. With `"negative-y-vertical"`, the
two chords on the −y side have caps facing up on the upper chord and
down on the lower chord. Both +y caps still face +y. With
`"top-vertical"`, both upper caps face +z and both lower caps face
outwards along y. Record which view shows this arrangement in `notes`.
The receiver pin holes keep their own `pin_layout`.

For a slotted cap, give the inside diameter and both angles together
on the straight. Keep the inside diameter positive and smaller than the
outside diameter. The opening faces the midpoint of the straight and
spans more than 0 and less than 90 degrees. The outer bevel widens
towards the chord at more than 0 and less than 45 degrees from the
cap axis. Explain the estimates in `notes`. Without a through pin, the
chord surface closes the centre of the cap.

The bevel must meet the chord before 45 degrees around it from the cap
axis. For chord radius R, outside cap face radius r and bevel angle b,
check `r + R × (1 − cos(45°)) × tan(b) < R × sin(45°)`.

**Through pins behind the receivers.** When the drawing shows the
hole through both walls and a slotted pin, give `insert_pin_hole` and
`insert_pin_shank` together on that straight. Give the slotted cap sizes
and angles above for the exposed end. Use the same `insert_cap_layout`
as `pin_layout`. Keep the hole centred at `insert_cap_offset` on the
constant-radius passage between the last two stations of the measured
inner profile. Keep the full hole plus 0.35 mm on either side within
that passage and beyond the receiver.

The shank must be wider than the cap face and clear the flats of the
28-sided hole. Keep the shank diameter below the hole diameter times
`cos(π / 28)` and the hole diameter below 70% of the passage diameter.
Each bevel runs for the difference between the shank and face radii
divided by the tangent of the bevel angle. Both bevels must stay outside
the rear passage. Allow for the inner end of the pin to sit 0.15 mm
below the chord surface at the edge of the shank.

**Matching faces.** With `diagonal_faces = "all"`, opposite faces line
up in projection except on a ladder with top rungs. By default the
first diagonal rises on both sides and runs from −y to +y on top and
underneath. Setting `first_diagonal = "down"` reverses all four unless
you specify `first_top_diagonal` separately. With `frame_inset` and
`panel_nodes`, the end diagonals are
trimmed to both the chord and the frame.

For different panel grids on the horizontal faces and sides, keep
`panel_nodes` and `first_diagonal` for the sides. Give `top_panel_nodes`
for different positions, `first_top_diagonal` for a different direction,
or both. On top and underneath, `up` runs from −y to +y as x increases
and `down` runs from +y to −y. The plan follows the top face.
Keep the same panel count on all four faces and both sets of nodes
between the end frame centres. Explain the measurements in `notes`.
Omit `opposite_spans`, `panel_run`, `diagonal_run`, `brace_verticals`
and `bend_radius` with these fields.

If the bottom (−z) and +y diagonals start or end at different x positions,
keep `panel_nodes` for the top and −y faces. Give `opposite_spans` for
the other two, measuring each axis from chord centre to chord centre
along x from the start end. Keep each start before its end and both
between the frame centres. Starts and ends must each increase strictly.
Gaps and overlaps are allowed. Explain the measurements in `notes`.
Omit `panel_run`, `diagonal_run`, `brace_verticals` and `bend_radius`.

**Rotated faces.** With `diagonal_faces = "all-rotated"`, the zigzag on
the −y face repeats in quarter turns around x. The first diagonal rises
as x increases unless you give `first_diagonal = "down"`.
If the bottom and +y diagonals have different endpoints, give
`opposite_spans` as above. Their directions still follow the quarter
turns. Only the positions along x change.

**Individual diagonals.** Use `diagonal_spans` with alternating frames
or `crossed-ends` as described above. You can also use it on rotated faces, with
`plan_brace_od` and receivers, or on straights with `cross_positions` and
either `sides`, `sides-and-top` or `cross_tubes = "top-ladder"`. Measure where each diagonal
axis meets the chord axes on the −y face. Keep `0 < start < end < length` for every
pair. Both starts and ends must increase strictly. Adjacent spans may
overlap or leave gaps. Omit `panel_nodes`, `panel_run`, `diagonal_run`,
`brace_inset` and `brace_verticals`. Explain the estimates in `notes`.

On rotated faces or with `sides` and `cross_positions`, when successive spans lean the same way, replace
`first_diagonal` with `diagonal_directions`. Read along +x on the −y face.
Write `"up"` for each rising diagonal and `"down"` for each falling one.
The other faces follow the same rotation or pairing as for an alternating run.

**Separate sizes for the horizontal diagonals.** For a box with receivers
and matching opposite faces, give `diagonal_faces = "all"`, `brace_od` for
the side diagonals and `plan_brace_od` for the top and bottom diagonals.
Give `brace_wall` and `plan_brace_wall` when known. Each wall must be
thinner than its tube radius. Keep `brace_od² + plan_brace_od² < chord_od²`
so the two sets of diagonals clear each other at the chords.

Give `frame_inset` and use `cross_od` for the end frame tubes if they
differ from the side diagonals or if the frames have corner gussets.
Use `diagonal_spans` and `first_diagonal` for both sides. Give
`top_spans` and `first_top_diagonal` for both horizontal faces. As x
increases, `up` rises on the sides and runs from −y to +y on top and
underneath. Each face alternates from its own first direction. Record
one pair per panel on each schedule. Keep the cut ends of the diagonals
clear of each other and the frame tubes. Leave out the panel grids,
`brace_pitch`, `cross_tubes`, `cross_positions` and `section_braces`.
Explain the measurements in `notes`.

**Flat cuts.** If a drawing shows the tubes of a gusseted frame cut flat at the
chords, give `frame_cutback` on that straight. Measure along the frame tube
from the chord axis to the flat cut. The distance must be positive and less
than both tube radii. With sloped rectangular end frames, this field applies
only to the round cross tubes, alternating or paired. Their outside diameter
must equal the chord diameter.

**Receiver boxes on castors.** Use a receiver box with gusseted end frames,
`cross_od` for the frame and mounting tubes and separate sizes for the
horizontal diagonals as above. On each wheeled length, give
`frame_cutback`, `castor_diameter`, `rolling_height` and `castors`. Explain the
measurements and any estimates for the swivel, fork, tread and mounting
details in `notes`. Omit the wheel sizes and placements on bare lengths.

Keep the series width and height on the bare section. Give the published
overall height in `rolling_height`. With wheel diameter D, the wheel
axle sits 1.0715 D below the lower chord axis. The model extends
1.5715 D minus the chord radius below the bare section. If the collars
are wider than the chords, measure to the top of the collars and keep
the lower collars off the floor. The overall height must agree with
`rolling_height` to within 1 mm. The object's
`bsd_height_mm` includes the wheels. The connector centres stay fixed.
Connect keeps the castor side aligned across the joint. Record this
estimated orientation in `notes`.

For each pivot, measure x from the start end and y from the truss
centreline, signed towards +y. Give the yaw of the line from pivot to
wheel centre, measured from +x towards +y in degrees from −180 to 180.
The wheel centre trails the pivot by 0.41 D. Record the pose shown in
the drawing. Allow room for the wheels inside the length and width
and keep them clear of each other.

A pivot mounts on an arm running from the nearer lower chord towards
the centreline, ending 0.5 D past the pivot. Keep the tip on the same
side of the centreline. Two pivots at the same x with equal and opposite
y share one full-width bottom tie instead. The arm radius must lie
strictly between 0.2 D and 0.2915 D. The chord radius must exceed
the arm radius. Leave more than a chord radius plus 0.2 D
between pivot and chord axis. Check that the wider turntable also
clears the chord. Keep the arms clear of the frames and
the side and bottom diagonals.

If the drawing shows a hollow tie shared by opposite pivots, give
`castor_tie_wall` for that length. This opens the full-width tie only.
The inside radius r is half `cross_od` minus `castor_tie_wall`.
To fit the mounting boss and its stem, keep r strictly between
0.2 D and D × √(0.1915² + 0.1096966²). To leave an opening at each
chord, r must exceed √(R² − C²) by more than 0.01 mm, where R is
the chord radius and C is `frame_cutback`.

Give `internal_frames` only for complete frames between the ends.
Each adds two posts and two ties without gussets. When the lower
diagonals have different positions from the upper ones, give all
`bottom_spans` separately. Keep the same count and `first_top_diagonal`
for both horizontal faces. Check the cut ends against every internal
frame and any full-width bottom tie. The plan shows the upper bracing,
frame ties, castor supports and projected treads.

**Side and top diagonals.** For a box with welded receivers and transverse
tubes underneath, use `diagonal_faces = "sides-and-top"` together with
`cross_tubes = "bottom"` or `cross_tubes = "ladder"`. Use
`brace_od` for the posts, upper end tubes and diagonals. It must be
smaller than `chord_od` divided by √2 so the upper tubes clear the posts.
Give `frame_inset` for both ends. Put one `section_braces` position at
each frame centre and give `section_directions` for all section braces.

Give `brace_panels` bays, each with one diagonal on each side and one on
top. Both sides follow `diagonal_spans`. Measure `top_spans` independently
by the same rules. Give both `first_diagonal` and `first_top_diagonal`.
As x increases, `up` rises on the sides and runs from −y to +y on top.
Each face alternates from its own first direction. Omit `brace_pitch`
and the panel grids. Explain the measurements in `notes`.

**Full-size bottom rails.** With `cross_tubes = "bottom"`, set `cross_od`
equal to `chord_od`. Keep the section braces at the two end frames.
In `cross_positions` include the first and last lower rails and one
between each pair of bays. Keep at least one rail diameter between
centres. Each end rail must clear the receiver and sit inboard of the
frame by at least `brace_od` divided by √2, measured between axes.
Each bay contains the midpoint of one side span and one top span.
The plan shows the top diagonals and upper end tubes. The bottom rails
appear in the standard model.

**Ladder rungs underneath.** With `cross_tubes = "ladder"`, give `cross_od` and
`cross_wall` for the rungs and `brace_od` and `brace_wall` for the
other braces. Each wall must be thinner than its tube radius.
The rungs share the end frame planes with the posts, so
`cross_od² + brace_od² < chord_od²` must hold for them to clear one
another at the chord. Keep all tubes clear of the receivers.

Record every rung axis in `cross_positions`, from the first frame
centre to the last. Rung count and spacing are independent of the
diagonal spans. Space the rungs at least one rung diameter apart.
Additional `section_braces` may lie between the frames. Each may share
the exact position of a rung or clear every rung by at least the sum
of the two tube radii, measured between axes. Leave at least one brace
diameter between section positions. An internal brace adds no posts
or upper transverse tube. The plan shows the top bracing and upper
end tubes. The ladder rungs appear in the standard model. The add-on
aligns the rung faces when it connects two sections, even if a square
receiver pattern would also fit at other rotations.

**Ladder rungs on top.** For a box with receivers, ladder rungs and
diagonals on all four faces, use `cross_tubes = "top-ladder"` with
`diagonal_faces = "all"`. Use the same tube sizes and clearance rules
as for a ladder underneath. Give `frame_inset` for the posts and lower
end tubes. Omit `section_braces` and the panel grids.

Give one more `cross_positions` entry than `brace_panels`. Include both
end rungs, which may sit inboard of the frame centres. Between each
pair of consecutive rung axes, give one `diagonal_spans` pair for both
sides and the bottom, and one `top_spans` pair for the top. Keep the
saddle cuts on the top diagonals clear of the rungs. Give both
`first_diagonal` for the sides and bottom and `first_top_diagonal` for
the top. As x increases, `up` rises on the sides and runs from −y to +y
on the horizontal faces. Each face alternates from its own first
direction. Explain the measurements in `notes`. The plan shows the top
diagonals and all the rungs. The add-on keeps the ladder facing the
same way across a joint.

**Bracing on the sides.** Follow the straight from `x = 0` towards `+x`.
The first diagonal rises from the lower chord unless you give
`first_diagonal = "down"`. Between the end frames, each bend of the zigzag
normally has a pair of cross tubes, one on top and one underneath.
To change this pattern, use `diagonal_faces = "sides"`, leave out
`brace_verticals` and choose one of these settings.

- With `cross_tubes = "rolling-frames"`, use vertical forks with horizontal
  pins. Two side panels span each bay. The lower ties sit below the chord axes.
- With `cross_tubes = "cable-ladder"`, use mixed vertical forks, round
  end posts, square lower rails and two castor bars. The top stays open.
- With `cross_tubes = "raised-backbone"`, list the frames that carry
  the centre rail independently of the side bays.
- With `cross_tubes = "full-frames"`, use vertical forks with horizontal
  pins. Every bend has paired ties and two posts except on the rounded
  spigot layout with `tongue_reach`, where only every second bend does.
- With `cross_tubes = "paired-frames"`, use vertical forks with horizontal
  pins or horizontal forks with full-width stacking blocks. Every bend
  has ties on both faces.
  Every second bend has posts too.
- With `cross_tubes = "alternating-frames"`, use corner plates or
  horizontal four-hole bars on round frames. The upper and lower
  tubes occupy the same stations.
- With `cross_tubes = "alternating"`, only the face where the diagonals
  meet gets a cross tube.
- With `cross_tubes = "paired-every-second"`, pairs occur at bends 2, 4
  and so on, counting from the start end.
- With `cross_tubes = "paired-every-third"`, place a pair at the middle
  bend and every third bend towards either end. This needs an even number
  of panels. Ten panels give pairs at bends 2, 5 and 8. Eight panels give
  pairs at 1, 4 and 7. You can use `diagonal_run` here to centre a shorter
  diagonal in each panel. Omit it with the other settings.
- With `cross_tubes = "paired-every-fourth"`, leave a four-panel gap
  centred on the middle bend and repeat every four bends towards each
  end. This needs an even panel count. Ten panels give pairs at bends 3
  and 7, eight at 2 and 6. Four or fewer have no interior pairs.
- With `cross_tubes = "paired-from-centre"`, put a pair at the middle
  bend and every second bend from there. Leave out additional pairs at
  the first and last bends. This needs an even number of panels. Eight
  panels give pairs at 2, 4 and 6. Two, four or six give only the centre pair.
- For ties placed independently of the bends, omit `cross_tubes` and
  give `cross_positions` on the product. Each position gives one top and
  one bottom tube unless `cross_faces` specifies a single tie on a round
  frame layout with corner plates. Use `cross_positions = []` when there are no ties
  between the end frames. Explain the layout in `notes` in either case.

For any `paired-every-…` or `paired-from-centre` pattern without a recorded `brace_panels`, the model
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
`diagonal_run`, `cross_tubes`, `brace_inset`, `panel_nodes`, `panel_run`,
`diagonal_spans`, `cross_positions`, `frame_centres`, `internal_frames`, the
fields of a receiver, a fork or a stacking foot, or a lower centre rail. A full frame inside the straight is made of round tubes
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

Use `brace_panels = 0` only when the drawing shows a straight with receivers,
four chords and no diagonals along its length. Cite the view in `notes`.
For two frames, give `frame_inset`. Omit `first_diagonal`, `panel_nodes`, `opposite_spans`
and `diagonal_spans`. There are no cross tubes between the frames.
If a diagonal crosses the opening of either end frame, give its position
in `section_braces`. For example, on a 210 mm spacer with frames 67.5 mm
from the ends, use `section_braces = [67.5, 142.5]` for a brace at each end.

For a single square frame halfway along a spacer, omit `frame_inset`.
Give `centre_frame_setback` for the flat cut at the outside of each corner.
The two members meet at a 45 degree mitre inside and sit against the
chord in between. Use the same diameter for `cross_od` and `chord_od`.
Give `cross_wall` for the frame and `brace_od` and `brace_wall` for the
diagonal. Record the location of that diagonal in `section_braces` as
half the spacer length. Give `first_section_brace` and `section_brace_rise`.
For example, a diagonal meeting opposite posts 109 mm above and below
the centre has a rise of 218 mm.

For an estimated panel count with `brace_verticals`, `brace_pitch` and
`diagonal_run`, the model limits the count to the number of complete runs
between the two outer boundaries, with at least one panel.

For unequal panels, give `panel_nodes` on the product. If the series has a
`brace_inset`, both outer boundaries must match it, measured from the
respective ends. Include the start of the first panel and the
end of the last, even where no upright stands. For example, on a 2 m
straight, `brace_panels = 2` and `panel_nodes = [25, 760, 1974.5]` put the
shared boundary 760 mm from the start end. Say in `notes` how you estimated
the positions.

If a drawing supports an estimated layout but the count for the exact product
is unavailable, list `brace_panels` in that product's `not_published` and omit
the count. With `panel_nodes` the model estimates one panel between each pair
of consecutive boundaries. Give the drawing and the reason for the estimate
in `notes`. Keep the product in draft until the layout can be verified.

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

The names a product may list in either are `part_numbers`, `finish`, `length`, `size`,
`extent`, `ways`, `brace_panels`, `panel_nodes`, `top_panel_nodes`, `bend_radius`, `end_fitting`,
`plate_corner_cut`, `plate_edge_radius`, `bolt_edge_radius`, `bolt_edge_bevel`, `plate_return_radius`,
`corner_plate_offset`, `corner_plate_radius`, `corner_plate_gap`,
`insert_cap_offset`, `insert_cap_diameter`, `insert_cap_layout`, `insert_cap_inner_diameter`,
`insert_cap_slot_angle`, `insert_cap_bevel_angle`, `insert_pin_hole`, `insert_pin_shank`,
`side_hole_diameter`, `side_hole_inset`, `side_hole_pitch`,
`side_hole_last_pitch`, `side_hole_bore`, `panel_run`,
`opposed_panel_offset`, `opposite_spans`, `diagonal_spans`, `top_spans`, `bottom_spans`,
`internal_frames`, `frame_cutback`, `second_section_brace_od`, `omit_gussets`, `castor_diameter`, `castor_tie_wall`, `castor_stud_height`, `castor_trail`, `rolling_height`, `castors`,
`plan_spans`, `side_offsets`, `diagonal_directions`,
`cross_positions`, `cross_faces`, `diagonal_cut`, `first_diagonal`, `first_top_diagonal`, `frame_centres`, `section_braces`, `section_directions`,
`first_section_brace`, `rail_starts`, `rail_counts`, `leg_bore`, `leg_front`, `leg_rear`,
`side_braces`, `weight` and `power`.

A series may list in `not_published` any of those that none of its products
records, and `profile`, `connection_system`, `connection_system_published`,
`joint_hardware`, `finishes`, `cross_section_reference`, `width`, `height`,
`chord_od`, `chord_wall`, `brace_od`, `brace_wall`, `brace_pitch`, `end_plate`,
`end_plate_bar`, `end_plate_recess`, `end_plate_inset`, `end_plate_height`,
`end_plate_chamfer`, `end_plate_return`, `end_plate_return_height`, `end_frame_depth`, `end_frame_width`, `end_frame_setback`,
`end_frame_alignment`, `block_frame_depth`, `block_frame_width`, `block_end_chamfer`, `end_frame_wall`, `end_frame_cut`, `end_insert_bore`, `end_insert_depth`, `end_insert_lip`,
`end_insert_clearance`, `bolt_centres`, `bolt_centres_vertical`, `bolt_centres_inner`, `bolt_hole`, `cross_od`,
`castor_bar_height`, `tongue_reach`, `fork_outer_radius`, `fork_crown_offset`, `far_frame_inset`, `lower_tie_drop`,
`castor_bar_width`, `support_width`, `support_thickness`, `support_run`,
`locator_width`, `locator_drop`, `locator_radius`,
`lower_tie_od`, `upper_tie_od`, `intermediate_post_od`, `section_brace_od`, `diagonal_run`,
`brace_inset`, `bay_top_od`, `bay_bottom_od`, `diagonal_foot`, `diagonal_faces`, `cross_tubes`, `receiver_rings`,
`receiver_length`, `receiver_od`, `receiver_bore`, `pin_offset`, `pin_hole`,
`pin_exit`, `pin_layout`,
`receiver_outer_profile`, `receiver_inner_profile`, `frame_inset`,
`corner_gusset_leg`, `corner_gusset_thickness`,
`frame_plate_thickness`, `frame_plate_size`, `frame_opening_width`, `frame_opening_height`,
`frame_corner_radius`, `frame_edge_radius`, `chord_pitch`, `frame_post_inset`, `section_brace_span`, `cross_wall`,
`centre_frame_setback`, `section_brace_rise`,
`fork_slot`, `tongue_thickness`, `fork_reach`, `fork_nose_radius`,
`fork_root`, `fork_root_radius`, `fork_pin`, `fork_spotface`,
`fork_fillet`, `fork_outer_floor`, `fork_inner_floor`, `fork_shank`,
`tongue_root`, `tongue_root_radius`, `tongue_nose_radius`, `gusset_setback`, `gusset_width`,
`gusset_plate`, `stack_inset`, `stack_width`, `stack_depth`, `stack_plate`,
`stack_bevel`, `stack_lip`, `stack_foot`,
`stack_hole_pitch`, `stack_hole`, `stack_countersink`, `stack_sink_depth`,
`backbone_od`, `backbone_wall`, `backbone_rise`, `backbone_inset`, `stack_offset`, `stack_counterbore`, `stack_counterbore_depth`,
`stack_hole_shift`, `stack_block_hole`, `stack_saddle_drop`,
`leg_inset`, `leg_radius`, `leg_plate`, `leg_hole`, `leg_hole_pitch`,
`leg_height`, `capture_reach`, `capture_clip`, `capture_tab`, `gusset_wall`,
`tie_hole`, `gusset_inner`, `gusset_outer`, `tie_pitch`, `fork_od`,
`chord_corner`, `gusset_run`, `bumper_width`, `bumper_height`, `bumper_depth`,
`bumper_bevel`, `bumper_neck`, `bumper_notch`, `bumper_outer`, `bumper_inner`,
`bumper_hole`, `bumper_recess`, `rail_hole`, `rail_pitch`, `tie_offset`,
`tie_shift`, `post_hole`, `post_offset`, `end_hole`, `end_offset`,
`plan_brace_od`, `plan_brace_wall` and `load_document`.

A listed name ends a warning. It excuses a fact marked "yes" only when the
product is a `draft` with a `status_reason`. For `length`, `size`, `ways` and
`weight` the name must stand in the list of the product itself; the list of the
series does not excuse them. So a piece with no weight stays a draft. Where the
maker prints only a weight per length, a straight may carry the
[worked out weight](#a-quantity) instead.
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
