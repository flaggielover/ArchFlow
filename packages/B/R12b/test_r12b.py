"""R12b 自测。输入全是自制图形和数值，不是真实导图或生成图，期望值均由手算或独立的穷举得到。"""
import json
from io import BytesIO
import math

import numpy as np
from PIL import Image
import pytest

from packages.B.R05a import edge, test_r05a
from packages.B.R12b import edges, image, lines, network, regions

SETTINGS = {"reference_source": "source_canny", "canny": edge.PX_CANNY, "tolerances_px": [1, 3],
            "lines": {"min_length": 40, "angle_tolerance_deg": 5, "distance_tolerance": 5}}


def column(x, shape=(40, 60)):
    a = np.zeros(shape, bool)
    a[:, x] = True
    return a


def at(result, tolerance):
    return next(r for r in result["by_tolerance"] if r["tolerance_px"] == tolerance)


# ---- 边缘 ----

def test_identical_edges_are_perfect():
    r = edges.compare_edges(column(20), column(20), None, [0])
    assert at(r, 0)["nearest"]["f1"] == at(r, 0)["one_to_one"]["f1"] == 1
    assert r["chamfer_px"]["symmetric_mean"] == 0


def test_shift_is_measured_exactly_and_tolerance_is_inclusive():
    r = edges.compare_edges(column(20), column(23), None, [2.9, 3])
    assert at(r, 2.9)["one_to_one"]["f1"] == 0 and at(r, 3)["one_to_one"]["f1"] == 1
    assert r["chamfer_px"]["symmetric_mean"] == 3
    assert r["chamfer_px"]["reference_to_candidate"] == {"mean": 3, "p95": 3, "max": 3}


def test_missing_and_extra_edges_hit_different_scores():
    both = column(10) | column(40)
    missing, extra = (at(edges.compare_edges(a, b, None, [1]), 1)["one_to_one"] for a, b in ((both, column(10)), (column(10), both)))
    assert (missing["precision"], missing["recall"]) == (1, 0.5) and (extra["precision"], extra["recall"]) == (0.5, 1)
    assert missing["f1"] == extra["f1"] == pytest.approx(2 / 3)


def test_doubled_line_is_caught_only_by_one_to_one():
    r = at(edges.compare_edges(column(20), column(19) | column(21), None, [1]), 1)
    assert r["nearest"]["precision"] == 1 and r["one_to_one"]["precision"] == 0.5 and r["one_to_one"]["recall"] == 1


def test_one_to_one_equals_exhaustive_matching():
    def slow(r, c, t):
        a, b, owner = np.argwhere(r), np.argwhere(c), {}

        def place(i, seen):
            for j in range(len(b)):
                if j not in seen and ((a[i] - b[j]) ** 2).sum() <= t * t:
                    seen.add(j)
                    if j not in owner or place(owner[j], seen):
                        owner[j] = i
                        return True
            return False
        return sum(place(i, set()) for i in range(len(a)))

    rng = np.random.default_rng(0)
    for _ in range(150):
        r, c = (rng.random((8, 10)) < rng.uniform(0.05, 0.6) for _ in range(2))
        t = float(rng.choice([0, 1, 1.5, 2, 3]))
        assert edges.one_to_one(r, c, t) == slow(r, c, t)


def test_distance_transform_equals_brute_force():
    target = np.random.default_rng(1).random((30, 900)) < 0.002
    ys, xs = np.nonzero(target)
    y, x = np.mgrid[:30, :900]
    slow = np.sqrt(((y[..., None] - ys) ** 2 + (x[..., None] - xs) ** 2).min(axis=-1))
    assert np.array_equal(edges.distance_to(target), slow)


@pytest.mark.parametrize("reference,candidate,expected,status", [
    (False, False, (None, None, None), "both_empty"), (True, False, (None, 0, 0), "candidate_empty"),
    (False, True, (None, None, None), "reference_empty")])
def test_empty_side_is_missing_not_perfect(reference, candidate, expected, status):
    a = [column(5) if side else np.zeros((40, 60), bool) for side in (reference, candidate)]
    r = edges.compare_edges(*a, None, [1])
    for kind in ("nearest", "one_to_one"):
        assert tuple(at(r, 1)[kind][k] for k in ("precision", "recall", "f1")) == expected
    assert r["chamfer_px"]["symmetric_mean"] is None and r["status"] == status


def test_only_the_valid_area_counts():
    valid = np.zeros((40, 60), bool)
    valid[:, :30] = True
    r = edges.compare_edges(column(10), column(10) | column(50), valid, [1])
    assert r["candidate_pixels"] == 40 and at(r, 1)["one_to_one"]["f1"] == 1 and r["valid_pixels"] == 1200


def test_chance_level_exposes_dense_noise():
    """满屏噪声的召回率很高，但不高于随机水平。"""
    noise = np.random.default_rng(2).random((200, 200)) < 0.3
    r = at(edges.compare_edges(column(100, (200, 200)), noise, None, [2]), 2)
    assert r["nearest"]["recall"] > 0.95 and abs(r["nearest"]["recall"] - r["chance"]["recall"]) < 0.03
    assert r["chance"]["precision"] == 5 / 200  # 2 像素容差覆盖 5 列


@pytest.mark.parametrize("call", [
    lambda: edges.compare_edges(column(1), column(1, (40, 61)), None, [1]),
    lambda: edges.compare_edges(np.full((4, 4), 128, np.uint8), np.zeros((4, 4)), None, [1]),
    lambda: edges.compare_edges(np.zeros((4, 4, 3)), np.zeros((4, 4)), None, [1]),
    lambda: edges.compare_edges(column(1), column(1), np.zeros((40, 60), bool), [1]),
    lambda: edges.compare_edges(column(1), column(1), None, []),
    lambda: edges.compare_edges(column(1), column(1), None, [-1]),
    lambda: edges.compare_edges(column(1), column(1), None, [math.nan]),
    lambda: edges.compare_edges(column(1), column(1), None, [1, 1]),
    lambda: lines.compare_lines([(0, 0, 0, 0)], [], 0, 5, 1),
    lambda: lines.compare_lines([(0, 0, math.inf, 0)], [], 0, 5, 1),
    lambda: lines.compare_lines([], [], 0, 46, 1),
    lambda: network.build([(0, 0, 1, 0)], -1),
    lambda: network.compare_relations([], [("adjacent", "x", "y")], {"x": "a", "y": "a"}),
    lambda: regions.compare_polygons([[(0, 0), (2, 2), (2, 0), (0, 2)]], [[(0, 0), (1, 0), (1, 1)]]),
    lambda: regions.compare_polygons([], [[(0, 0), (1, 0), (1, 1)]])])
def test_unusable_input_is_refused(call):
    with pytest.raises(ValueError):
        call()


# ---- 线段 ----

def lined(reference, candidate, angle=5, distance=3, shortest=0):
    return lines.compare_lines(reference, candidate, shortest, angle, distance)


def test_parallel_offset():
    r = lined([(0, 0, 100, 0)], [(100, 2, 0, 2)])  # 起止颠倒不影响
    assert r["f1"] == 1 and r["offset"]["mean"] == 2 and r["angle_deg"]["max"] == 0


def test_fragments_count_as_one_wall_and_gaps_reduce_recall():
    r = lined([(0, 0, 100, 0)], [(0, 0, 40, 0), (50, 1, 100, 1)])
    assert r["recall"] == pytest.approx(0.9) and r["precision"] == 1
    assert r["offset"]["mean"] == pytest.approx(50 / 90)


def test_duplicate_segments_do_not_inflate_recall():
    r = lined([(0, 0, 100, 0)], [(0, 1, 50, 1), (0, 2, 50, 2)])
    assert r["matched_reference_length"] == 50 and r["offset"]["max"] == 1


def test_tilted_line_is_clipped_where_it_leaves_the_tolerance():
    r = lined([(0, 0, 100, 0)], [(0, 0, 100, 5)], angle=5, distance=2)
    assert r["recall"] == pytest.approx(0.4) and r["offset"]["mean"] == pytest.approx(1)
    assert r["angle_deg"]["mean"] == pytest.approx(math.degrees(math.atan(0.05)))


def test_line_crossing_the_axis_uses_absolute_offset():
    assert lined([(0, 0, 100, 0)], [(0, -2, 100, 2)])["offset"]["mean"] == pytest.approx(1)


def test_direction_wraps_at_180():
    a, b = (math.radians(d) for d in (1, 179))
    r = lined(*([(-10 * math.cos(d), -10 * math.sin(d), 10 * math.cos(d), 10 * math.sin(d))] for d in (a, b)))
    assert r["angle_deg"]["mean"] == pytest.approx(2) and r["orientation_distance_deg"] == pytest.approx(2)


@pytest.mark.parametrize("candidate,expected", [
    ([(0, 0, 10, 0), (0, 0, 0, 10)], 0), ([(0, 0, 0, 20)], 45), ([(5, 5, 25, 5)], 45), ([(0, 0, 10, 10), (0, 0, 10, -10)], 45)])
def test_orientation_distance_by_hand(candidate, expected):
    assert lines.orientation_distance(np.array([(0, 0, 10, 0), (0, 0, 0, 10)], float), np.array(candidate, float)) == pytest.approx(expected)


def test_orientation_distance_ignores_rotation_of_both():
    rng = np.random.default_rng(3)
    a, b = rng.normal(size=(20, 4)), rng.normal(size=(15, 4))
    spin = np.kron(np.eye(2), [[math.cos(1), math.sin(1)], [-math.sin(1), math.cos(1)]])
    assert lines.orientation_distance(a, b) == pytest.approx(lines.orientation_distance(a @ spin, b @ spin))


def test_short_lines_are_dropped_and_empty_is_missing():
    r = lined([(0, 0, 100, 0), (0, 9, 5, 9)], [(0, 0, 9, 0)], shortest=10)
    assert r["reference_lines"] == 1 and r["candidate_lines"] == 0 and r["precision"] is None and r["recall"] == 0
    assert r["offset"]["mean"] is None and r["orientation_distance_deg"] is None and r["reference_lines_missed"] == 1


def test_by_id_reports_moves_losses_and_additions():
    r = lines.compare_by_id({"a": (0, 0, 10, 0), "b": (0, 0, 0, 10), "c": (1, 1, 2, 2)},
                            {"a": (10, 0, 0, 0), "b": (0, 0, 3, 14), "d": (0, 0, 1, 0)})
    assert r["lost"] == ["c"] and r["added"] == ["d"] and r["retained_ratio"] == pytest.approx(2 / 3)
    assert r["items"]["a"] == {"endpoint_shift": 0, "angle_deg": 0, "length_change": 0}
    assert r["items"]["b"]["endpoint_shift"] == 5
    assert lines.compare_by_id({}, {})["retained_ratio"] is None


# ---- 拓扑 ----

ROOM = [(0, 0, 100, 0), (100, 0, 100, 80), (100, 80, 0, 80), (0, 80, 0, 0)]
SPLIT = ROOM + [(40, 0, 40, 80)]  # 一道内墙分成两间


def test_t_junctions_make_two_rooms():
    s = network.shape(network.build(SPLIT, 1))
    assert (s["nodes"], s["edges"], s["components"], s["cycles"], s["dangling_ends"]) == (6, 7, 1, 2, 0)
    assert s["degrees"] == {"2": 4, "3": 2}


@pytest.mark.parametrize("end,cycles,dangling", [(80, 2, 0), (79, 2, 0), (81, 2, 0), (70, 1, 1)])
def test_small_gaps_and_overshoots_are_joined(end, cycles, dangling):
    s = network.shape(network.build(ROOM + [(40, 0, 40, end)], 1.5))
    assert (s["cycles"], s["dangling_ends"]) == (cycles, dangling)


def test_oblique_cross_and_separate_parts():
    s = network.shape(network.build([(0, 0, 10, 10), (0, 10, 10, 0), (50, 50, 60, 50)], 0.5))
    assert (s["nodes"], s["edges"], s["components"], s["cycles"]) == (7, 5, 2, 0) and s["degrees"]["4"] == 1


def test_overlapping_collinear_walls_are_not_a_loop():
    assert network.shape(network.build([(0, 0, 10, 0), (4, 0, 14, 0)], 0.5))["cycles"] == 0


def test_same_numbers_do_not_hide_a_moved_wall():
    """内墙挪位后环数不变，节点匹配能看出来。"""
    moved = ROOM + [(70, 0, 70, 80)]
    r = network.compare_networks(SPLIT, moved, 1, 2)
    assert r["difference"] == {"components": 0, "cycles": 0, "dangling_ends": 0} and r["node_position"]["pairs"] == 4


def test_lost_partition_changes_cycles_and_degrees():
    r = network.compare_networks(SPLIT, ROOM, 1, 2)
    assert r["difference"]["cycles"] == -1 and r["node_position"]["recall"] == pytest.approx(4 / 6)
    assert network.compare_networks([], [], 1, 1)["node_position"]["f1"] is None


def test_relations_keep_adjacency_and_passage_apart():
    before = [("adjacent", "a", "b"), ("passage", "a", "b"), ("passage", "a", "exterior")]
    after = [("adjacent", "y", "x"), ("passage", "exterior", "x"), ("passage", "x", "z")]
    r = network.compare_relations(before, after, {"x": "a", "y": "b"})
    assert r["adjacent"]["kept_ratio"] == 1
    assert (r["passage"]["kept"], r["passage"]["lost"], r["passage"]["added"]) == (1, 1, 1)


def test_two_doors_between_the_same_rooms_are_two_relations():
    r = network.compare_relations([("passage", "a", "b")] * 2, [("passage", "b", "a")])
    assert r["passage"]["kept_ratio"] == 0.5


# ---- 轮廓 ----

def box(x0, y0, x1, y1):
    m = np.zeros((60, 80), bool)
    m[y0:y1, x0:x1] = True
    return m


def test_mask_statistics_by_hand():
    r = regions.compare_masks(box(10, 10, 30, 30), box(20, 10, 40, 30))
    assert r["iou"] == pytest.approx(1 / 3) and r["area_ratio"] == r["perimeter_ratio"] == 1 and r["centroid_shift"] == 10
    assert r["reference"] == {"area": 400, "perimeter": 80, "centroid": [20, 20], "pieces": 1, "holes": 0}


def test_mask_holes_and_pieces():
    ring = box(10, 10, 30, 30) & ~box(15, 15, 20, 20)
    r = regions.compare_masks(ring, ring | box(50, 0, 80, 60))
    assert (r["reference"]["holes"], r["candidate"]["pieces"], r["candidate"]["holes"]) == (1, 2, 1)
    empty = regions.compare_masks(ring, box(0, 0, 0, 0))
    assert empty["iou"] == 0 and empty["centroid_shift"] is None and regions.compare_masks(box(0, 0, 0, 0), ring)["area_ratio"] is None


def test_polygon_change_by_hand():
    a, b = [[(0, 0), (4, 0), (4, 4), (0, 4)]], [[(0, 0), (6, 0), (6, 4), (0, 4)]]
    r = regions.compare_polygons(a, b)
    assert r["iou"] == pytest.approx(2 / 3) and r["area_ratio"] == 1.5 and r["boundary_hausdorff"] == 2 and r["centroid_shift"] == 1
    rooms = regions.compare_rooms({"a": a, "lost": a}, {"a": b, "new": b})
    assert rooms["lost"] == ["lost"] and rooms["added"] == ["new"] and rooms["mean_iou_of_matched"] == pytest.approx(2 / 3)


# ---- 整图 ----

def png(array):
    data = BytesIO()
    Image.fromarray(array).save(data, "PNG")
    return data.getvalue()


@pytest.fixture(scope="module")
def pair():
    inputs = test_r05a.prepared()
    return inputs, edge.extract(**inputs, canny=edge.PX_CANNY, ids=test_r05a.IDS)


def moved(normalized_png, dx):
    """有效内容整体右移，左侧用原来的底色补齐，留边不动。"""
    a = np.array(Image.open(BytesIO(normalized_png)))
    ys = np.flatnonzero((a != 255).any(axis=(1, 2)))
    y0, y1 = ys[0], ys[-1] + 1
    a[y0:y1, dx:] = a[y0:y1, :-dx].copy()
    return png(a)


def test_edges_match_r05a_pixel_for_pixel(pair):
    inputs, r = pair
    mask = np.asarray(Image.open(BytesIO(r["mask_png"]))) > 0
    got = image.edges(np.asarray(Image.open(BytesIO(inputs["normalized_png"]))), image.content(mask), edge.PX_CANNY)
    assert got.any() and np.array_equal(got, np.asarray(Image.open(BytesIO(r["control_png"]))) > 0)


def test_image_pair_end_to_end(pair):
    inputs, made = pair
    same = image.compare_images(inputs["normalized_png"], inputs["normalized_png"], made["mask_png"], SETTINGS)
    assert at(same["edges"], 1)["one_to_one"]["f1"] == 1 and same["lines"]["f1"] == pytest.approx(1)
    r = image.compare_images(inputs["normalized_png"], moved(inputs["normalized_png"], 4), made["mask_png"], SETTINGS)
    assert at(r["edges"], 3)["one_to_one"]["f1"] < 0.9 and r["edges"]["chamfer_px"]["reference_to_candidate"]["p95"] == 4
    # 横线沿自身方向滑动，偏移为 0，所以看第 95 百分位。LSD 自身有约四分之一像素的抖动
    assert r["lines"]["offset"]["p95"] == pytest.approx(4, abs=0.3)
    assert r["lines"]["orientation_distance_deg"] < 0.5
    json.dumps(r, allow_nan=False)


def test_lsd_uses_the_contract_pixel_convention():
    a = np.full((100, 100, 3), 255, np.uint8)
    a[:, 40:] = 0  # 交界在 x = 40
    found = image.straight_lines(a, (10, 0, 100, 100))
    assert len(found) == 1 and found[0][[0, 2]] == pytest.approx([40, 40], abs=0.2)


def test_blank_output_scores_zero_recall(pair):
    inputs, made = pair
    blank = png(np.full((1024, 1024, 3), 255, np.uint8))
    r = image.compare_images(inputs["normalized_png"], blank, made["mask_png"], SETTINGS)
    assert at(r["edges"], 3)["one_to_one"]["f1"] == 0 and r["lines"]["recall"] == 0 and r["lines"]["precision"] is None


@pytest.mark.parametrize("change", [
    {"candidate_png": png(np.zeros((512, 512, 3), np.uint8))}, {"candidate_png": b"not a png"},
    {"candidate_png": png(np.zeros((1024, 1024), np.uint8))}, {"mask_png": png(np.zeros((1024, 1024), np.uint8))},
    {"settings": {**SETTINGS, "extra": 1}}, {"settings": {k: v for k, v in SETTINGS.items() if k != "reference_source"}},
    {"settings": {**SETTINGS, "reference_source": "other"}}, {"settings": {**SETTINGS, "reference_source": "model_geometry"}},
    {"reference_lines": [(0, 0, 9, 0)]}, {"settings": {**SETTINGS, "lines": {}}}, {"settings": {**SETTINGS, "lines": None}},
    {"settings": {**SETTINGS, "canny": {**edge.PX_CANNY, "low_threshold": 300}}}])
def test_bad_image_input_is_refused(pair, change):
    inputs, made = pair
    good = {"reference_png": inputs["normalized_png"], "candidate_png": inputs["normalized_png"], "mask_png": made["mask_png"], "settings": SETTINGS}
    with pytest.raises(ValueError):
        image.compare_images(**{**good, **change})


def test_geometry_reference_ranks_a_relit_result_above_a_copy():
    """源图里有一块阴影，不是几何。照抄源图的结果保留它，换光照的结果没有它，两者几何都对。"""
    def scene(shadow):
        a = np.full((200, 200, 3), 220, np.uint8)
        a[50:150, 50:150] = 90
        if shadow:
            a[160:190, 10:190] = 120
        return a

    geometry = np.zeros((200, 200), np.uint8)
    geometry[[50, 149], 50:150] = geometry[50:150, [50, 149]] = 255
    outline = [(50, 50, 150, 50), (150, 50, 150, 150), (150, 150, 50, 150), (50, 150, 50, 50)]
    mask, copy, relit = png(np.full((200, 200), 255, np.uint8)), png(scene(True)), png(scene(False))

    def f1(reference, candidate, source, given=None):
        r = image.compare_images(reference, candidate, mask, {**SETTINGS, "reference_source": source}, given)
        assert r["settings"]["reference_source"] == source and (r["lines"] is None) == (source == "model_geometry" and given is None)
        return at(r["edges"], 3)["one_to_one"]["f1"], r["lines"] and r["lines"]["f1"]

    assert f1(copy, copy, "source_canny")[0] == 1 > f1(copy, relit, "source_canny")[0]
    assert f1(png(geometry), relit, "model_geometry")[0] > 0.95 > f1(png(geometry), copy, "model_geometry")[0]
    assert f1(png(geometry), relit, "model_geometry", outline)[1] > 0.95 > f1(png(geometry), copy, "model_geometry", outline)[1]


def test_noncontiguous_mask_is_refused():
    m = np.ones((9, 9), bool)
    m[4, 4] = False
    with pytest.raises(ValueError):
        image.content(m)
