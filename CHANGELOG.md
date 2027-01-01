# Changelog

## Unreleased

### The add-on

- **Inspector** marks a weight that is estimated.
- **Selection Summary** says how many of the selected pieces have an estimated
  weight.
- **Connect** joins a fork only to a tongue, also with **Allow mismatch** on.

Update the add-on together with the library. The add-on of version 0.1.0 adds
estimated weights to the total without saying so, and its Connect can join two
forks or two tongues.

### The library

8 more approved Tomcat truss products:

- Light Duty 12 in Spigoted: straights of 2, 3, 4, 5, 6, 8, 10 and 12 ft. The
  weights of the 2, 3, 4, 6 and 12 ft straights are estimated, because Tomcat
  prints only their weight per foot.

## 0.1.0

The first release. It has two downloads: the add-on and the library.

### The add-on

It is in the **Show Design** tab of the sidebar of the 3D Viewport.

- **Inspector** shows what is recorded about the active piece.
- The finish buttons set a finish on the selected pieces that are offered in it.
  The look of a piece does not change.
- The button in the **Load document** row opens the maker's document in the web
  browser.
- **Selection Summary** counts the selected pieces and totals their weight and
  power.
- **Connect** moves each selected piece onto the nearest open end that matches,
  of a piece that is not selected.
- **Allow mismatch** lets Connect snap to an end that does not match, with a
  warning.
- **Standard** gives the selected pieces the full model, and **Simple** gives
  them the simple model. Both need the library installed.
- **Refresh Selected** brings the selected pieces up to the newest version in
  the installed library, without moving them.
- **Refresh All** does the same for all pieces in the scene.

### The library

21 approved Tomcat truss products:

- Light Duty 12 in Plated: straights of 2, 2.5, 3, 4, 5, 6, 8 and 10 ft, and the
  2 way, 3 way and 4 way corners.
- Medium Duty 20.5 in Plated: straights of 2, 3, 4, 5, 6, 8 and 10 ft, and the
  2 way, 3 way and 4 way corners.

The name of a piece starts with its length or its kind of corner, for example
`10 ft straight, Tomcat Light Duty 12 in Plated`.

Approved means that the project owner reviewed the record. It says nothing about
whether a piece is safe to use.

### Blender versions

Blender 5.2 or newer. Tested on 5.2 LTS and 5.3.

### How to install

See [docs/install.md](https://github.com/armio/BlenderShowDesign/blob/v0.1.0/docs/install.md).

### Limits

- The library and the add-on give no load figures and no judgement on rigging.
  Weights are totals of catalog figures. A qualified person must check any
  rigging.
- The pieces are simplified models. [docs/install.md](https://github.com/armio/BlenderShowDesign/blob/v0.1.0/docs/install.md)
  says what is left out or estimated, and has the other limits of this version.
- The install steps were followed in a Blender 5.2.6 window on Linux, up to two
  dragged pieces joined with Connect. They have not been tried on Windows or
  macOS.
