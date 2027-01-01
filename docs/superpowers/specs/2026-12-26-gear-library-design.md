# Gear library — design

Date: 2026-12-26
Status: approved by the owner, 2026-12-26
Scope: project 1 of 4 in BlenderShowDesign

## 1. Intent

Blender gives a show designer the model and the renders, then stops. Vectorworks
Spotlight carries a show the rest of the way because every object in it is a
piece of gear with a 3D model, a 2D plan symbol and a data record, and the
paperwork, drawings and file exchange are all read from those objects.

BlenderShowDesign closes that distance with open tools. This document covers the
first and largest piece: **a complete, open library of live-event gear for
Blender**, where every product is a data record plus a generated 3D model plus a
plan symbol. It is filled one brand at a time, most popular brand first.

The library comes first because the other three projects read from it.

## 2. The four projects

| # | Project | What it produces | Status |
|---|---------|------------------|--------|
| 1 | Gear library | Catalog, generators, Blender asset library, small add-on | this document |
| 2 | Paperwork | Gear list, weights per truss and hang point, power totals, patch, gear-list export for rental systems | later, own design |
| 3 | Drawings | Scaled plan, elevation and section sheets with entertainment symbols and labels, PDF and DXF | later, own design |
| 4 | Exchange | MVR and GDTF in and out, working alongside BlenderDMX | later, own design |

Each later project gets its own design conversation. Nothing in projects 2 to 4
is built here.

Extended by the owner on 2026-12-28 to the full suite, with stages of their own for
the tools for staging, lighting, LED and audio. The [roadmap](../../roadmap.md) has
the stages as they stand now; this document still covers the gear library only.

## 3. What already exists

Research on 26 December 2026: six sweeps of public sources, with the 48 findings
most likely to change the design fact-checked afterwards (44 confirmed, 3
corrected, 1 unproven). Full findings:
[landscape research](../../research/2026-12-26-landscape.md).

**Do not rebuild**

- **BlenderDMX 2.3.2** (GPL-3.0, active): GDTF import, MVR import and export,
  MVR-xchange, sACN and Art-Net input, PosiStageNet. It has no paperwork or
  drawing output.
- **pymvr 1.0.7 and pygdtf 1.4.5** (MIT): read and write MVR 1.6 and GDTF 1.2.
- **Generic sheet engines**: Ichno 1.3.0 and Wanderer CAD 2.96 (both free, GPL)
  make scaled sheets with title blocks from Blender. Neither knows anything
  about show gear.
- **Object Reporter** (free extension): grouped, summed tables of object custom
  properties with CSV export.

**The gap**

- No Blender library of truss, hoists, staging, LED panels or loudspeakers that
  carries production data. What exists is paid visual assets with no data.
- No open, machine-readable truss load data was found. Manufacturers publish it
  as PDF tables with engineering caveats.
- None of the truss, LED or loudspeaker makers checked was found to grant a
  licence to redistribute its CAD files. GDTF Share's terms grant none for
  fixture files either.
- No design tool was found that exchanges gear lists directly with a rental
  system.

**The bar**

- Vectorworks Spotlight 2027 is subscription only, US$1,530 per year. Its
  paperwork is generated from data attached to hybrid 2D/3D symbols.
- RigSync (US$199.99, Unreal Engine) already sells plots, paperwork and MVR on
  a real-time engine. Nothing equivalent was found for Blender.

## 4. Goals, non-goals, anti-goals

**Goals**

1. Every product has three things generated from one record: a dimensionally
   accurate 3D model, a 2D plan symbol, and its data.
2. Coverage grows brand by brand in order of popularity until each category is
   complete (sections 8 and 9).
3. Every fact can be traced to the manufacturer document it came from.
4. Placing gear is drag and drop from Blender's Asset Browser, and the data
   travels with the object.
5. The 3D models and their data are useful without our add-on installed.
6. The whole library can be rebuilt from the catalog with one command.

**Non-goals for this project**

- Photoreal hero models. Generated models are accurate and light, not pretty.
- Structural analysis, allowable-load data or certified load calculations.
- DMX previz, MVR and GDTF parsing (BlenderDMX, pymvr and pygdtf do these).
- Sheet layout, dimensions and title blocks (project 3).
- Gear lists, patch and totals paperwork (project 2).
- DWG import or export.

**Anti-goals: these would make it a failure even if it works**

- A wrong weight or dimension presented as fact.
- Anything that reads as a safety approval of a rig or a connection.
- Manufacturer CAD files, GDTF files or logos redistributed in the repository.
- Entries modelled by hand that cannot be regenerated from their record.
- Models or data that only work when our add-on is installed.
- The owner's private inventory or prices committed to this public repository.

## 5. Constraints

- **Blender**: minimum 5.2 LTS (supported to July 2028, first release with
  online asset libraries), tested on the current 5.3. The Python API changes
  between minor releases, so every supported version is tested.
- **Blender Extensions platform rules**: add-on code GPL-3.0-or-later, pure
  Python, no required external downloads, no dependence on another extension.
  Asset libraries on the platform must be CC0.
- **Sources**: only facts the manufacturer publishes (defined in 7.2). Geometry
  is our own, generated from those facts.
- **Repository**: public. Work lands through pull requests.
- **Tooling**: Blender is not installed in the cloud sessions where this is
  built, so building and testing need a headless Blender set up as part of the
  plan.

## 6. Approaches considered

1. **Model each product by hand, or clean up the brand's CAD file.** Best
   looking. Hours per product, heavy files, and no brand checked allows
   redistribution. "Complete" is out of reach this way.
2. **Catalog plus generators.** Each product is a record of facts from the spec
   sheet. A generator for its shape family produces the model and plan symbol.
   Adding a product means adding a record, so a whole truss series is one
   sitting. Models are simplified. Geometry is our own work, so it can be
   released freely.
3. **Convert existing libraries.** Works for lighting fixtures, where GDTF
   files carry their own model and data. Nothing comparable exists for truss,
   staging or audio, and the files cannot be redistributed.

**Chosen:** 2 as the backbone, 3 for lighting fixtures only (by reference, not
by bundling files), 1 held back for a later hero-model option. The owner asked
for a complete library built one by one; approach 2 is the only one where that
is reachable, and it keeps the library free to release.

## 7. The design

### 7.1 What a library entry is

- **Record**: the facts, in the catalog (7.2).
- **3D model**: a generated mesh at real-world scale (1 Blender unit = 1 metre)
  in two levels of detail. `standard` has the main members, bracing and
  simplified end fittings. `simple` is the envelope and main members only, for
  very large scenes.
- **Plan symbol**: a 2D top-view outline generated from the same record at true
  scale. Project 3 decides final drawing style; this project guarantees every
  entry has a symbol.
- **Connection points**: named points on the model where it joins other gear,
  each tagged with its maker and connection system.
- **Datum**: one documented origin and orientation per category. For straight
  truss: Z up, length along local +X, origin at the centre of the start end.
  For corner and junction blocks: origin at the point where the centre lines
  of its ways meet.

**What lands in the scene.** One product placed is exactly one Blender object
and one mesh. This is what later projects count, so it must never be two.

- The object is a mesh object using the `standard` mesh. Its facts are plain
  custom properties on the object, so they survive without the add-on.
- The plan symbol and the connection points are stored on the object as plain
  text properties (`bsd_symbol`, `bsd_connections`) holding JSON in metres.
  They travel with the object through every route, including File > Append,
  linking, duplication and copy and paste between files.
- The `simple` mesh stays in the library file. The add-on's detail switch
  fetches it from the installed library when asked.
- Each asset declares "Pack" as its preferred import method, which is also
  Blender's default for a new library. A piece dragged in from the Asset
  Browser is then an ordinary object that can be moved and edited. Its mesh is
  stored once inside the scene file and shared by every copy, so a hundred
  identical truss sticks share one mesh and the scene still opens where the
  library is not installed. File > Append also works and gives each copy its
  own mesh. A piece placed with Link cannot be changed: it still shows its
  data, but Connect, the detail switch and Refresh skip it with a message.
- A mesh is named after its product ID plus a short fingerprint of its
  geometry, so Blender never reuses an out-of-date mesh for a new placement.
- Property names start with `bsd_`, use SI units and carry the unit in the
  name, for example `bsd_id`, `bsd_rev`, `bsd_weight_kg`, `bsd_length_mm`.
  Once released these names do not change.

**Tested on 2026-12-26 in Blender 5.2.6 and 5.3.1.** The first idea, having the
object point at extra data-blocks for the `simple` mesh and the symbol, failed:
File > Append with its default options turned each extra data-block into a
stray object in the scene. The structure above passed every route tried:
Pack, append, link, duplicate, save and reopen, switching detail after unused
data was purged, and a library updated after pieces were placed. Those checks
stay in the test suite.

One route could not be run without a screen: a real drag from the Asset
Browser. What the drag does was read from Blender's source and reproduced step
by step in a script. A check on a desktop is part of the first release. An
earlier draft of this section said assets declare "Append (Reuse Data)"; that
setting is only available behind an experimental preference, so it was
replaced by Pack.

### 7.2 Catalog

The catalog is the single source of truth. It is plain text in the repository.

- **Layout**: `catalog/<category>/<brand>/<series>.toml`. One file per product
  series: facts shared by the series once, then one table per product.
- **Format**: TOML. Blender 5.1 and later ships Python 3.13, which reads TOML
  with no added dependency. It allows comments and reads well in a diff.
- **IDs**: stable lowercase slugs, `brand.series.model`. An ID is never renamed
  or reused once released, because saved scenes point at it.
- **Fields on every product**: ID, name as the manufacturer writes it, part
  numbers if published, category, overall dimensions, weight, power draw where
  relevant, finishes offered, sources, status, revision.
- **Finishes** (silver, black and so on) are listed on the record and chosen
  per placed object. A finish is not a separate product and is not part of the
  ID.
- **Sources**: each record lists URL, document title, edition or date, page,
  the date it was retrieved, and whether the document is open or behind a free
  registration.
- **Units**: values stored in SI (mm, kg, W) alongside the figure and unit
  exactly as published, so conversions can be audited.
- **Status**: `draft` → `checked` (independent second pass against the source)
  → `approved` (owner has reviewed the contact sheet).
- **Validation**: a schema check runs on every pull request.

**What counts as published.** A document the maker gives to anyone at no cost,
either openly or after a free registration, with no confidentiality terms.
Documents that need a dealer account or a non-disclosure agreement do not
count. Only facts are taken from a document; its files, drawings and wording
are not copied.

**Missing facts.**

- A fact the maker does not publish is left out and named in the record's
  `not_published` list, so the gap is deliberate and shows on the coverage
  page. It is never guessed.
- Detail geometry the maker does not publish, such as tube sizes or the number
  of diagonal braces, may be estimated from the maker's published drawings and
  is marked `estimated`.
- Owner's decision, 2027-01-01: a straight whose maker prints a weight per
  length and no total may carry that figure times its length, marked
  `estimated`. No other estimate of a weight is allowed. On the Tomcat pieces
  with both figures the sum is between 9.9 % too light and 7.3 % too heavy.
- A product missing a **required** fact stays `draft` with the reason recorded.
  It does not hold up its brand, the next brand or the next category.

**Truss fields** (the first category)

- Required: profile (box, triangle, ladder, pre-rig, other), overall
  cross-section, length, weight, connection system as the maker names it.
- Recorded when published: chord tube diameter and wall, brace diameter and
  pattern, part numbers, finishes. Corners and junction blocks add their angles
  and number of ways.
- A link to the maker's load document: title, edition, page. No load values
  are stored (7.7).

**Which products are in scope for a truss brand**

- First the series named in the brand ranking, which are the ones seen in
  rental stock. Then the rest of the maker's current catalogue.
- A discontinued series is included only when it was seen in rental stock and
  the maker's documents can still be obtained. It is marked `discontinued`.
- Included: straight sections in every catalogued length, corners and junction
  blocks, hinges and book corners, circles and arcs, base plates, sleeve blocks
  and tower sections. Roof and ground-support systems come last within a brand.
- Not separate products: pins, spigots, bolts and other joining hardware. The
  truss record notes the hardware needed per joint so project 2 can count it.
- Out of scope: custom lengths and one-off fabrications.

Each later category has its field list and scope settled in a short addendum to
this document when its turn comes.

### 7.3 Generators

- One generator per shape family: box truss, triangle truss, ladder truss,
  corner block, and so on. A new one is written only when a brand brings a
  shape no existing generator covers.
- A generator is a pure function from a record to geometry. The same record
  always gives the same mesh.
- Geometry maths is kept separate from Blender calls so it can be tested
  without opening Blender.
- Published dimensions are matched exactly. A build check fails any model whose
  bounding box differs from the record by more than 1 mm.

### 7.4 Built library and how it reaches Blender

- A build command runs Blender headless and writes `.blend` asset files, one
  per brand and category. Each product is marked as an asset, filed under
  category › brand › series, tagged, with a rendered thumbnail.
- **Releases contain only `approved` products.** Local development builds may
  include `draft` and `checked` ones, with the status shown in the asset's tags
  and in the inspector.
- The build also writes an index file at the library root listing every
  product's revision, file, mesh names and properties. The add-on reads it to
  find the library, switch detail and refresh.
- Thumbnails are rendered with Cycles on the CPU, which needs no graphics card
  or display.
- **Distribution, first**: a versioned zip on GitHub Releases that users add as
  an asset library in Blender's preferences.
- **Distribution, later**: Blender's online asset library route and a listing
  on the Extensions platform, once coverage is worth listing.

### 7.5 The add-on, first version

Small on purpose. GPL-3.0-or-later, pure Python, no dependence on other
extensions.

- **Inspector panel**: shows the selected object's record, sources and status.
- **Connect**: snaps the selected truss piece to the nearest open end and
  aligns it.
- **Detail switch**: swaps selected objects between `standard` and `simple`.
- **Selection summary**: count, total weight and total power of the selection.
- **Refresh**: updates placed objects to the latest revision of their record in
  the installed library.

**Connect and compatibility.** Two ends count as matching only when both
records name the same maker and the same connection system. Anything else,
including truss from another brand sold as interchangeable, can still be
snapped together on purpose but always shows a warning, and is never shown as
compatible. Connect is a drawing aid. It never states that a joint is
structurally acceptable.

### 7.6 Lighting fixtures

Fixtures come through GDTF. The catalog holds an index entry per fixture: ID,
brand, model, a reference to its GDTF Share entry, weight and power as a
cross-check, and a plan symbol. GDTF files are never stored in the repository.
The user fetches them with their own GDTF Share account, for example through
BlenderDMX. The detail is settled in the lighting addendum.

### 7.7 Load data

The first version stores no allowable-load values.

- Each truss record links to the maker's load document, so the designer is one
  click from the real table and its conditions.
- Weights are stored, because the paperwork project needs them to total what
  hangs from each truss and hang point. That is a sum of weights, not a check
  against what the truss can carry.
- Storing load tables is a separate later decision. It would need a clear use
  in the paperwork project, and a view on whether makers' tables can be
  republished as open data.
- The library and add-on never label anything safe or approved. Wherever
  weights are totalled, a note says a qualified person must check any rigging.

### 7.8 Licensing

- Code: GPL-3.0-or-later.
- Catalog data and generated assets: CC0-1.0.
- Brand and product names are used only to identify products. No logos. A
  notice states the project is not affiliated with any manufacturer.

## 8. Adding a brand: the one-by-one process

1. **Scope**: list the brand's series and products (7.2).
2. **Enter facts** from the spec sheets, each value citing its page.
3. **Independent check**: a second pass re-reads the sources and compares every
   number. Status becomes `checked`.
4. **Build** the assets and run the automatic checks: dimensions match, weight
   present, IDs unique, sources reachable.
5. **Contact sheet**: one image per series showing each product's model, plan
   symbol and key numbers, attached to the pull request.
6. **Owner review** of the contact sheet, then merge. Status becomes `approved`.

One pull request per series, or per brand when the brand is small.

**Changes after approval.** Any change to a record raises its revision and
returns it to `draft`, so it is checked again and the owner sees it at the
pull request. Objects already placed in a scene keep their old revision until
the user runs Refresh.

**A brand is done** when every in-scope product is either approved or recorded
as blocked with its reason. **A category is complete** when every brand in its
ranked list (section 9) is done. After that, more brands are added on request.
A generated coverage page shows progress and gaps per category and brand.

**How the work is run**: routine stages (collecting sources, entering facts)
run on a lighter model tier. Verification runs on a stronger tier. Design
and synthesis stay with the main session. This is the owner's instruction.

## 9. Order of work

Categories, in order: truss, hoists and rigging control, staging decks,
lighting fixtures, LED panels, loudspeakers, then cameras and control gear.

Truss is first because everything hangs from it, its shapes are regular, and
its weights feed rigging.

Within a category, brands are taken by popularity: how often a designer in the
Americas (the United States and the Caribbean first) meets the brand on a real
show, judged from rental stock, riders, plots and venue tech specs.

Each category was ranked from public sources, then a second pass tried to
overturn the order. The table shows the order after that challenge. Evidence,
series lists and where each maker publishes its data:
[brand rankings](../../research/2026-12-26-brand-rankings.md).

| Category | Brand order |
|----------|-------------|
| Truss | Tomcat, Tyler Truss, Global Truss, James Thomas Engineering, XSF, Total Structures, Show Solutions, Applied, Prolyte, Trusst |
| Hoists and rigging control | CM (Lodestar, Prostar), Motion Labs, ChainMaster / Liftket, Stagemaker, Broadweigh, Kinesys, Skjonberg Controls, Applied Electronics, Eilon Engineering, EXE Rise |
| Staging decks | StageRight, Stageline, Wenger, Staging Concepts, SICO, Steeldeck, Staging Dimensions, Bil-Jax, Prolyte StageDex, Layher |
| Lighting fixtures | Martin, ETC (with High End Systems), Chauvet Professional, Robe, Elation, GLP, ACME, Ayrton, Vari-Lite, Claypaky |
| LED panels | ROE Visual, Absen, INFiLED, Unilumin, Chauvet Professional, Recience, Yes Tech, AOTO, Leyard / Planar, PixelFLEX |
| Loudspeakers | L-Acoustics, d&b audiotechnik, JBL Professional, Meyer Sound, QSC, Clair Brothers, EAW, Electro-Voice, RCF, Martin Audio |

**How far to trust this.** Every ranking is a judgement from a small sample of
rental inventories, gear lists and venue packets, not measured market share.
All six carry medium confidence, and the order below the top three to five is
soft. Evidence from the Caribbean and Latin America is thin in every category.
Known weak spots:

- Truss: no Caribbean inventory named a truss brand. Global Truss may well be
  first for small corporate, club and DJ work in the region.
- Loudspeakers: L-Acoustics and d&b are effectively tied. DAS Audio and
  dBTechnologies turned up on Puerto Rico festivals but could not be placed.
- Lighting: Robe and Elation are close to a tie. Martin leads on installed
  base, not on current tour plots.

The owner's own experience overrides the table. The order is reviewed whenever
a category starts.

## 10. Scope of the first build

The first plan is bounded. It delivers the tooling and one proving series, and
ends with a first public release.

1. The asset-structure test in Blender 5.2 and 5.3 (7.1). Done on 2026-12-26;
   the plan keeps it as a permanent test.
2. The catalog schema and validation for truss.
3. Generators for the shapes the proving series needs: box truss straights and
   their corner and junction blocks.
4. The build command, contact sheet and coverage page.
5. The add-on's first version (7.5).
6. The proving series: Tomcat Light Duty 12 in and Medium Duty 20.5 in box
   truss in their plated (bolted) versions, straights and 2 to 6 way corner
   blocks, taken through the whole process in section 8. Tomcat publishes open
   data sheets with weights for both. The spigoted versions come next: most of
   their weights are not published, and the 20.5 in spigoted has no data sheet.
7. Release 0.1 on GitHub: the library zip and the add-on zip.

After that, each further series or brand is a small piece of work of its own
that reuses the tooling: the rest of Tomcat, then Tyler Truss, and on down the
list. Each later category starts with its addendum and its own plan.

## 11. Decisions

**Decided by the owner**

- The overall shape: a Blender toolset that turns a 3D show model into a
  production package.
- The library should be complete, built one by one.
- Brands are ordered by popularity.
- A lighter model tier for routine stages, a stronger one for verification.

**Calls made in this design, for the owner to check**

- Open release: GPL-3.0-or-later for code, CC0 for data and assets.
- No allowable-load values in the first version, only weights and a link to
  the maker's load document (7.7).
- Catalog plus generators as the way entries are built.
- Category order, the definition of popularity, and Tomcat as the first brand.
- What is in scope for a brand, and what "done" and "complete" mean.
- The owner reviews a contact sheet before each series is approved.
- Only matching maker and connection system count as compatible; everything
  else warns.
- One object per placed product, with the facts as plain properties on it.
- The first build stops at release 0.1 with one proving series (section 10).
- Blender 5.2 LTS as the minimum version. TOML for the catalog.
- A small selection summary in the add-on, ahead of the paperwork project.

## 12. Left to the builder

- Internal structure of the generators and the build command.
- Polygon budgets for the two levels of detail.
- Exact schema syntax and the validation tool.
- The full list of `bsd_` property names beyond those given in 7.1.
- How headless Blender is provided for builds and tests.
- Thumbnail and contact-sheet rendering style.
- Repository layout beyond `catalog/`.
