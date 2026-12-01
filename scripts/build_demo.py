"""Regenerate the example fit that BikeFit opens on first start (assets/demo/).

Usage:
    python scripts/build_demo.py                      # defaults below
    python scripts/build_demo.py --video videos/testvideo1.mp4 --profile road_endurance --lang de
"""
import argparse
import json
import pathlib
import shutil
import sys

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from src import engine, fit_profiles  # noqa: E402
from src.web import app as studio  # noqa: E402


def parse_args(argv=None):
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument('--video', default='videos/tes2.mp4',
                   help='path relative to assets/examples (default: %(default)s)')
    p.add_argument('--profile', default='tri_tt', choices=sorted(fit_profiles.PROFILES),
                   help='fit profile (default: %(default)s)')
    p.add_argument('--title', default='Example fit · TT bike on a trainer')
    p.add_argument('--rider', default='Example rider')
    p.add_argument('--lang', default='en', choices=('en', 'de'))
    return p.parse_args(argv)


def _progress(fraction, message, *_):
    sys.stdout.write(f"\r[{'#' * int(fraction * 30):<30}] {message[:40]:<40}")
    sys.stdout.flush()


def build(args):
    video = pathlib.Path(studio.SAMPLES_DIR) / args.video
    if not video.is_file():
        raise SystemExit(f"Example video not found: {video}")

    out_dir = pathlib.Path(studio.DEMO_DIR)
    if out_dir.exists():
        shutil.rmtree(out_dir)
    out_dir.mkdir(parents=True)

    result = engine.analyze_video(str(video), profile_key=args.profile,
                                  progress_cb=_progress, lang=args.lang)
    source = {'sample': args.video, 'name': video.name, 'type': 'video'}
    result = studio._finalize(studio.DEMO_ID, result, source, args.title,
                              {'name': args.rider}, lang=args.lang)

    (out_dir / 'result.json').write_text(json.dumps(result, separators=(',', ':')), encoding='utf-8')
    print(f"\nDone: score {result['score']}, capture {result['quality']['grade']} -> {out_dir}")


if __name__ == '__main__':
    build(parse_args())
