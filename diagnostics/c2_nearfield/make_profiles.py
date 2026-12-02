"""Write the c2 test windows for window_test.sh as --profile-json files.

The detector's own c2 profile (read from the station's
waterline_detector_v5.py, which is not changed) is turned into full-image
rows, and the search band's FLOOR is lowered toward the camera (the right,
near end of the c2 picture), where the late-November water's edge lies
below the band and below the crop bottom. The ceiling is not moved: above it
there is only open water and, with the band opened fully, the horizon.

  low    crop bottom 0.62 of the height, floor lowered up to 240 px at the right edge
  lower  crop bottom 0.70 of the height, floor lowered up to 380 px at the right edge

The floor is lowered 0 px up to 30% of the width, then linearly 35% (60%),
65% (80%) and 100% (right edge) of that amount.

usage: make_profiles.py OUT_DIR SAMPLE_IMAGE
"""
import json
import os
import sys

sys.dont_write_bytecode = True
B = "/mnt/I2Rgus_Data/waterline"
sys.path.insert(0, B)
import numpy as np  # noqa: E402
import waterline_detector_v5 as d  # noqa: E402

VARIANTS = {"low": (0.62, 240.0), "lower": (0.70, 380.0)}


def main():
    out_dir, sample = sys.argv[1], sys.argv[2]
    p = d.CAMERAS["CACO05_C2"]
    H = d.load_image(sample).shape[0]
    top = int(p.crop_top * H)
    bot = int(p.crop_bottom * H)
    ch = bot - top
    pts = np.array(p.envelope_points, dtype=float)
    x = pts[:, 0]
    ceil_rows = top + pts[:, 1] * ch
    floor_rows = top + pts[:, 2] * ch
    print(f"image height {H}; c2 now: crop rows {top}-{bot}, ceiling/floor at the right edge "
          f"{ceil_rows[-1]:.0f}/{floor_rows[-1]:.0f}, at mid-width "
          f"{np.interp(0.5, x, ceil_rows):.0f}/{np.interp(0.5, x, floor_rows):.0f}")
    for name, (crop_bottom, extra_px) in VARIANTS.items():
        extra = np.interp(x, [0.0, 0.3, 0.6, 0.8, 1.0], [0.0, 0.0, 0.35 * extra_px, 0.65 * extra_px, extra_px])
        new_bot = int(crop_bottom * H)
        new_ch = new_bot - top
        new_floor = np.minimum(floor_rows + extra, new_bot - 2)
        env = [[round(float(a), 5), round(float((c - top) / new_ch), 5), round(float((f - top) / new_ch), 5)]
               for a, c, f in zip(x, ceil_rows, new_floor)]
        prof = {"c2": {"crop": [p.crop_top, crop_bottom, p.crop_left, p.crop_right], "envelope": env}}
        path = os.path.join(out_dir, name + ".json")
        with open(path, "w") as fh:
            json.dump(prof, fh)
        print(f"{name:6s}: crop rows {top}-{new_bot}, ceiling/floor at the right edge "
              f"{ceil_rows[-1]:.0f}/{new_floor[-1]:.0f}, at mid-width "
              f"{np.interp(0.5, x, ceil_rows):.0f}/{np.interp(0.5, x, new_floor):.0f}  -> {path}")


if __name__ == "__main__":
    main()
