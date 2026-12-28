<!-- How to contribute: https://github.com/armio/BlenderShowDesign/blob/main/CONTRIBUTING.md -->

## What changes

The task or issue this settles, if there is one (write `Closes #` and its number):

## For a record

Sources used (title, edition, address, day read):

What was estimated, and how:

For a correction, the document that shows the right figure:

What I could not run (contact sheet, coverage page, everything because I work in
the browser), and any warning that stays, with the reason:

- [ ] I have looked at every figure in the source myself.
- [ ] Every fact is one the maker publishes, with its source, or is marked estimated, with its basis.
- [ ] Nothing of the maker's is copied: no wording, drawing, picture, logo or file.
- [ ] No load figure, and nothing is called safe or approved for rigging.
- [ ] No private stock, prices or client data.
- [ ] No ID is renamed or reused.
- [ ] My new or changed products are `draft` with a reason; `catalog/approved.json` is untouched.
- [ ] `validate` passes and `docs/coverage.md` is written again, or I say above why not.

## Model accuracy

For records and generator changes, follow the [model accuracy check](https://github.com/armio/BlenderShowDesign/blob/main/CONTRIBUTING.md#model-accuracy).
List the affected part numbers, source pages or views and any differences.
Include generated close-ups where needed. For corrections show the same
view before and after. Link to the maker's documents without attaching them.

- [ ] I checked each standard model's dimensions and connection positions against the drawing.
- [ ] I compared the end, side, top and angled views, including plate outlines, holes, returns and bracing.
- [ ] I regenerated the affected sheets and checked the simple mesh and plan symbol for size and orientation.
- [ ] I listed estimates, missing views and outstanding checks. Each unverified or mismatched product stays `draft` with a specific reason.

If you cannot run Blender, leave the unfinished checks open and say which
ones a maintainer needs to do.

## For code

- [ ] The change has a test that fails without it, with invented products and figures.
- [ ] `tools/test.sh` passes on both Blender versions, 5.2 and 5.3.
- [ ] No new dependency.

## Licence

I offer this under the licence of the part it changes: code GPL-3.0-or-later, catalog data and generated assets CC0-1.0.
