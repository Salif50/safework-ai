import pytest

from ai.datasets.prepare import split_images, validate_box


def test_rounding_is_clipped():
    category, _, corrected, clipped = validate_box(
        "5 0.402330 0.574780 0.288170 0.850450", {5: "Person"}
    )
    assert category == 5
    assert clipped
    _, _, repaired_y, _, height = corrected.split()
    assert float(repaired_y) + float(height) / 2 == pytest.approx(1.0)


@pytest.mark.parametrize(
    "row",
    ["9 .5 .5 .2 .2", "0 NaN .5 .2 .2", "0 .95 .5 .3 .3", "0 .5 .5 0 .2"],
)
def test_rejects_invalid_boxes(row):
    with pytest.raises(ValueError):
        validate_box(row, {0: "helmet"})


def test_val_kept_and_visual_matches_never_cross_splits():
    images = {
        "a.jpg": ("val", (0, 0)),
        "b.jpg": ("train", (3, 3)),
        "c.jpg": ("train", (65535, 65535)),
        "d.jpg": ("train", (65534, 65534)),
        "e.jpg": ("train", (4294901760, 4294901760)),
    }
    splits, excluded, groups = split_images(images)
    assert splits["val"] == ["a.jpg"]
    assert excluded == ["b.jpg"]
    assert groups == 2
    assert any({"c.jpg", "d.jpg"} <= set(names) for names in splits.values())
