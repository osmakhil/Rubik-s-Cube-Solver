#!/usr/bin/env python3
"""
OpenCV cube recognition stage.

Turns photos of the six cube faces into the canonical 54-character facelet
string that `cube_cli` (the C++ Korf IDA* solver) consumes, then prints the
solution.

Pipeline per face image:
  1. Locate the face region (largest square-ish contour; fall back to the
     whole frame).
  2. Split it into a 3x3 grid and average a small patch at each cell center.
  3. Classify every one of the 54 stickers to one of six colors using the six
     CENTER stickers as reference colors (nearest color in CIELAB space).
     Centers are fixed on a real cube, so they are reliable references and this
     is robust to lighting shifts -- far more so than fixed color thresholds.
  4. Identify which face is which from its center color and assemble the string
     in U L F R B D order.

Commands:
  python vision/recognize.py selftest [--scramble N]
      Camera-free end-to-end test: the solver emits a random valid scramble,
      we render it to images, read it back, and solve it. Asserts the recovered
      string matches, then prints the solution.

  python vision/recognize.py recognize --dir DIR [--solve]
      Recognize six images in DIR (any filenames) and print the facelet string;
      with --solve, also print the solution moves.

  python vision/recognize.py render --state STR --out DIR
      Render a facelet string to six face images (for testing / demos).

Run from the repository root.
"""

import argparse
import os
import subprocess
import sys

import cv2
import numpy as np

# ----------------------------------------------------------------------------
# Paths
# ----------------------------------------------------------------------------
SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
REPO_ROOT = os.path.dirname(SCRIPT_DIR)
CUBE_CLI = os.path.join(SCRIPT_DIR, "cube_cli")
DB_DIR = os.path.join(REPO_ROOT, "PatternDatabase")

# Color letters in RubiksCube::COLOR order.
LETTERS = ["W", "G", "R", "B", "O", "Y"]

# Reference BGR colors used only for RENDERING synthetic faces (OpenCV is BGR).
RENDER_BGR = {
    "W": (245, 245, 245),
    "G": (40, 160, 40),
    "R": (40, 40, 200),
    "B": (200, 90, 20),
    "O": (30, 140, 240),
    "Y": (40, 220, 230),
}

# Canonical face order and the center color that identifies each face.
FACE_ORDER = ["U", "L", "F", "R", "B", "D"]
CENTER_COLOR_OF_FACE = {"U": "W", "L": "G", "F": "R", "R": "B", "B": "O", "D": "Y"}


# ----------------------------------------------------------------------------
# Rendering (for selftest / demos)
# ----------------------------------------------------------------------------
def render_face(letters9, size=300, noise=True):
    """Render 9 letters (row-major) to a size x size BGR face image."""
    img = np.full((size, size, 3), 30, dtype=np.uint8)  # dark background
    cell = size // 3
    pad = int(cell * 0.10)
    for i, ch in enumerate(letters9):
        r, c = divmod(i, 3)
        y0, x0 = r * cell + pad, c * cell + pad
        y1, x1 = (r + 1) * cell - pad, (c + 1) * cell - pad
        cv2.rectangle(img, (x0, y0), (x1, y1), RENDER_BGR[ch], -1)
    if noise:
        # Mild lighting gradient + sensor noise so recognition is non-trivial.
        grad = np.linspace(0.85, 1.15, size, dtype=np.float32)
        img = np.clip(img.astype(np.float32) * grad[None, :, None], 0, 255)
        img = np.clip(img + np.random.normal(0, 6, img.shape), 0, 255).astype(np.uint8)
    return img


def render_state(state, out_dir):
    os.makedirs(out_dir, exist_ok=True)
    paths = []
    for f, face in enumerate(FACE_ORDER):
        letters9 = state[f * 9:(f + 1) * 9]
        p = os.path.join(out_dir, f"face_{f}_{face}.png")
        if not cv2.imwrite(p, render_face(letters9)):
            raise OSError(f"could not write image: {p}")
        paths.append(p)
    return paths


# ----------------------------------------------------------------------------
# Recognition
# ----------------------------------------------------------------------------
def find_face_region(img):
    """Return a square crop of the cube face, or the whole frame if unsure."""
    h, w = img.shape[:2]
    gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
    gray = cv2.GaussianBlur(gray, (5, 5), 0)
    edges = cv2.Canny(gray, 40, 120)
    edges = cv2.dilate(edges, np.ones((3, 3), np.uint8), iterations=2)
    contours, _ = cv2.findContours(edges, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    best, best_area = None, 0.0
    for cnt in contours:
        area = cv2.contourArea(cnt)
        if area < 0.15 * h * w:  # ignore small blobs
            continue
        peri = cv2.arcLength(cnt, True)
        approx = cv2.approxPolyDP(cnt, 0.02 * peri, True)
        if len(approx) == 4 and area > best_area:
            best, best_area = approx, area
    if best is None:
        return img
    # Warp the detected quadrilateral to a square, top-left ordered.
    pts = best.reshape(4, 2).astype(np.float32)
    s = pts.sum(axis=1)
    d = np.diff(pts, axis=1).ravel()
    ordered = np.array(
        [pts[np.argmin(s)], pts[np.argmin(d)], pts[np.argmax(s)], pts[np.argmax(d)]],
        dtype=np.float32,
    )
    side = 300
    dst = np.array([[0, 0], [side, 0], [side, side], [0, side]], dtype=np.float32)
    M = cv2.getPerspectiveTransform(ordered, dst)
    return cv2.warpPerspective(img, M, (side, side))


def sample_grid(face_img):
    """Average a patch at each of the 9 cell centers. Returns 9 BGR means."""
    h, w = face_img.shape[:2]
    means = []
    for r in range(3):
        for c in range(3):
            cy = int((r + 0.5) * h / 3)
            cx = int((c + 0.5) * w / 3)
            half = max(4, int(min(h, w) / 18))
            patch = face_img[cy - half:cy + half, cx - half:cx + half]
            means.append(patch.reshape(-1, 3).mean(axis=0))
    return np.array(means, dtype=np.float32)  # (9, 3) BGR


def bgr_to_lab(bgr_rows):
    arr = np.clip(bgr_rows, 0, 255).astype(np.uint8).reshape(-1, 1, 3)
    return cv2.cvtColor(arr, cv2.COLOR_BGR2LAB).reshape(-1, 3).astype(np.float32)


def name_center(bgr):
    """Heuristically name a center color (used only to orient the six faces)."""
    hsv = cv2.cvtColor(np.uint8([[bgr]]), cv2.COLOR_BGR2HSV)[0, 0]
    H, S, V = int(hsv[0]), int(hsv[1]), int(hsv[2])
    if S < 60 and V > 140:
        return "W"
    if H <= 10 or H >= 170:
        return "R"
    if 11 <= H <= 22:
        return "O"
    if 23 <= H <= 35:
        return "Y"
    if 36 <= H <= 85:
        return "G"
    return "B"


def recognize(image_paths):
    """Recognize six face images -> canonical 54-char facelet string."""
    if len(image_paths) != 6:
        raise ValueError(f"need exactly 6 images, got {len(image_paths)}")

    faces_bgr = []   # per image: (9,3) BGR means
    for p in image_paths:
        img = cv2.imread(p)
        if img is None:
            raise ValueError(f"could not read image: {p}")
        faces_bgr.append(sample_grid(find_face_region(img)))

    # Six center stickers are our reference colors.
    centers_bgr = np.array([f[4] for f in faces_bgr], dtype=np.float32)
    centers_lab = bgr_to_lab(centers_bgr)
    center_names = [name_center(centers_bgr[i]) for i in range(6)]

    if sorted(center_names) != sorted(LETTERS):
        raise ValueError(
            f"centers did not map to six distinct colors: {center_names} "
            "(lighting/calibration issue)"
        )

    # Classify every sticker to the nearest center reference (CIELAB).
    face_letters = []  # per image: list of 9 letters
    for f in faces_bgr:
        lab = bgr_to_lab(f)                       # (9,3)
        dists = np.linalg.norm(
            lab[:, None, :] - centers_lab[None, :, :], axis=2
        )                                         # (9, 6)
        nearest = dists.argmin(axis=1)            # index into the 6 centers
        face_letters.append([center_names[j] for j in nearest])

    # Orient: which image is which face, keyed by its center's color name.
    face_by_center = {center_names[i]: face_letters[i] for i in range(6)}
    state = ""
    for face in FACE_ORDER:
        want_center = CENTER_COLOR_OF_FACE[face]
        state += "".join(face_by_center[want_center])

    # Validate color balance.
    counts = {c: state.count(c) for c in LETTERS}
    if any(v != 9 for v in counts.values()):
        raise ValueError(f"invalid recognition, color counts = {counts}")
    return state


# ----------------------------------------------------------------------------
# Solver bridge
# ----------------------------------------------------------------------------
def run_cli(args, timeout=90):
    if not os.path.exists(CUBE_CLI):
        sys.exit(f"cube_cli not built. Build it first (see vision/README.md). "
                 f"Expected at {CUBE_CLI}")
    try:
        return subprocess.run([CUBE_CLI, *args], cwd=REPO_ROOT,
                              capture_output=True, text=True, timeout=timeout)
    except subprocess.TimeoutExpired:
        sys.exit(
            f"Solver timed out after {timeout}s. Try a shorter scramble and "
            "check the face orientation if you supplied photos."
        )


def scramble(n):
    r = run_cli(["scramble", str(n), DB_DIR])
    if r.returncode != 0:
        sys.exit(f"scramble failed: {r.stderr}")
    return r.stdout.strip()


def solve(state):
    r = run_cli(["solve", state, DB_DIR])
    if r.returncode != 0:
        sys.exit(f"solve failed: {r.stderr.strip()}")
    return r.stdout.strip(), r.stderr.strip()


# ----------------------------------------------------------------------------
# Commands
# ----------------------------------------------------------------------------
def cmd_selftest(args):
    print(f"[1/4] solver emits a random {args.scramble}-move scramble ...")
    truth = scramble(args.scramble)
    print(f"      state = {truth}")

    print("[2/4] rendering six face images with OpenCV ...")
    out = os.path.join(SCRIPT_DIR, "out", "selftest")
    paths = render_state(truth, out)

    print("[3/4] OpenCV recognition reads the images back ...")
    recovered = recognize(paths)
    print(f"      state = {recovered}")
    if recovered != truth:
        mism = [i for i in range(54) if recovered[i] != truth[i]]
        sys.exit(f"MISMATCH at {len(mism)} stickers (positions {mism[:10]}...)")
    print("      OK: recognition matches the true state exactly.")

    print("[4/4] solving the recognized cube ...")
    moves, info = solve(recovered)
    print(f"      moves   = {moves if moves else '(already solved)'}")
    print(f"      {info}")
    print("\nSELFTEST PASSED: image -> colors -> state -> verified solution.")


def cmd_recognize(args):
    exts = (".png", ".jpg", ".jpeg", ".bmp")
    paths = sorted(
        os.path.join(args.dir, f) for f in os.listdir(args.dir)
        if f.lower().endswith(exts)
    )
    state = recognize(paths)
    print(state)
    if args.solve:
        moves, info = solve(state)
        print(f"moves: {moves if moves else '(already solved)'}")
        print(info)


def cmd_render(args):
    if len(args.state) != 54 or any(c not in LETTERS for c in args.state):
        raise ValueError("state must contain 54 letters from WGRBOY")
    paths = render_state(args.state, args.out)
    print("wrote:")
    for p in paths:
        print(" ", p)


def main():
    ap = argparse.ArgumentParser(description="OpenCV Rubik's cube recognition")
    sub = ap.add_subparsers(dest="cmd", required=True)

    s = sub.add_parser("selftest", help="camera-free end-to-end test")
    s.add_argument("--scramble", type=int, default=5)
    s.set_defaults(func=cmd_selftest)

    r = sub.add_parser("recognize", help="recognize six images in a directory")
    r.add_argument("--dir", required=True)
    r.add_argument("--solve", action="store_true")
    r.set_defaults(func=cmd_recognize)

    d = sub.add_parser("render", help="render a facelet string to images")
    d.add_argument("--state", required=True)
    d.add_argument("--out", default=os.path.join(SCRIPT_DIR, "out"))
    d.set_defaults(func=cmd_render)

    args = ap.parse_args()
    try:
        args.func(args)
    except (ValueError, OSError) as err:
        ap.exit(1, f"Error: {err}\n")


if __name__ == "__main__":
    main()
