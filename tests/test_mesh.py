import dataclasses
import os
import subprocess
import sys
from pathlib import Path

import pytest

from bsd_library.geometry.mesh import MeshData, bounds, box, digest, merge, tube
from bsd_library.geometry.truss_box import generate_straight

SRC = Path(__file__).parent.parent / "src"


def test_tube_along_x_has_exact_bounds():
    lo, hi = bounds(tube((0, 0, 0), (2, 0, 0), 0.05, 12))
    assert lo == pytest.approx((0, -0.025, -0.025), abs=1e-9) and hi == pytest.approx((2, 0.025, 0.025), abs=1e-9)


def test_tube_rejects_sides_not_multiple_of_four():
    with pytest.raises(ValueError): tube((0, 0, 0), (1, 0, 0), 0.05, 6)


def test_digest_is_stable_and_sensitive():
    a = tube((0, 0, 0), (1, 0, 0), 0.05, 8)
    assert digest(a) == digest(tube((0, 0, 0), (1, 0, 0), 0.05, 8)) and len(digest(a)) == 8
    assert digest(a) != digest(tube((0, 0, 0), (1.001, 0, 0), 0.05, 8))


def _shifted(mesh, by):
    """`mesh` with every coordinate moved by `by`, its faces untouched."""
    return MeshData(tuple(tuple(c + by for c in vertex) for vertex in mesh.vertices), mesh.faces)


def test_digest_changes_when_only_a_face_changes():
    a = box((0, 0, 0), (1, 1, 1))
    first, *rest = a.faces
    turned = dataclasses.replace(a, faces=(first[1:] + first[:1], *rest))
    assert digest(a) != digest(turned)


def test_digest_rounds_coordinates_to_a_micrometre():
    a = box((0, 0, 0), (1, 1, 1))
    assert digest(a) == digest(_shifted(a, 0.4e-6)) == digest(_shifted(a, -0.4e-6))
    assert digest(a) != digest(_shifted(a, 2e-6))


def test_digest_does_not_depend_on_the_hash_seed(fixtures_dir):
    code = (
        "import sys\n"
        "from pathlib import Path\n"
        "from bsd_library.geometry.mesh import digest\n"
        "from bsd_library.geometry.truss_box import generate_straight\n"
        "from bsd_library.load import load_catalog\n"
        "product = next(p for p in load_catalog(Path(sys.argv[1])).products if p.id == 'test.box.3000')\n"
        "print(digest(generate_straight(product).standard))\n"
    )
    digests = [
        subprocess.run(
            [sys.executable, "-c", code, str(fixtures_dir)],
            env={**os.environ, "PYTHONHASHSEED": seed, "PYTHONPATH": str(SRC)},
            capture_output=True, text=True, check=True,
        ).stdout
        for seed in ("1", "2")
    ]
    assert digests[0] == digests[1] and len(digests[0].strip()) == 8


def test_box_has_eight_vertices_and_six_quads():
    mesh = box((-1, 2, 3), (4, 6, 9))
    assert len(mesh.vertices) == 8 and [len(face) for face in mesh.faces] == [4] * 6
    assert bounds(mesh) == ((-1, 2, 3), (4, 6, 9))


@pytest.mark.parametrize(
    "mesh",
    [
        tube((0, 0, 0), (2, 0, 0), 0.05, 12),
        tube((0, 0, 0), (0, -1, 0), 0.05, 4),
        tube((1, 2, 3), (2, 0, 4), 0.05, 8),
        box((-1, 2, 3), (4, 6, 9)),
        merge([tube((0, 0, 0), (2, 0, 0), 0.05, 12), box((3, 0, 0), (4, 1, 1))]),
    ],
    ids=["tube-x", "tube-y", "tube-skew", "box", "merge"],
)
def test_primitives_are_closed_and_wound_outwards(assert_closed_and_outwards, mesh):
    assert_closed_and_outwards(mesh)


@pytest.mark.parametrize("diagonal_faces", ["all", "sides", "top-bottom"])
def test_straight_meshes_are_closed_and_wound_outwards(
        assert_closed_and_outwards, fixture_catalog, diagonal_faces):
    product = next(p for p in fixture_catalog.products if p.id == "test.box.3000")
    series = dataclasses.replace(product.series, diagonal_faces=diagonal_faces)
    g = generate_straight(dataclasses.replace(product, series=series))
    assert_closed_and_outwards(g.standard)
    assert_closed_and_outwards(g.simple)


def test_merge_keeps_every_vertex_and_face_and_offsets_the_second():
    a, b = box((0, 0, 0), (1, 1, 1)), tube((2, 0, 0), (3, 0, 0), 0.05, 4)
    merged = merge([a, b])
    assert merged.vertices == a.vertices + b.vertices
    assert merged.faces == a.faces + tuple(tuple(i + len(a.vertices) for i in face) for face in b.faces)
