import contextlib
import io
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

from PIL import Image, ImageChops, ImageDraw

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import art
import layout
import render
import track


class TestOverlay(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.gpx = self.root / '示例.gpx+xml'
        self.gpx.write_text("""<gpx><trk><trkseg>
        <trkpt lat="0" lon="0"><ele>5</ele><time>2026-01-01T00:00:00Z</time></trkpt>
        <trkpt lat=".003" lon=".01"><ele>15</ele><time>2026-01-01T00:02:00Z</time></trkpt>
        </trkseg><trkseg>
        <trkpt lat=".001" lon=".02"><ele>2000</ele><time>2026-01-05T00:00:00Z</time></trkpt>
        <trkpt lat=".01" lon=".03"><ele>2011</ele><time>2026-01-05T00:01:00Z</time></trkpt>
        </trkseg></trk></gpx>""", encoding="utf-8")
        self.segs, _ = track.read_gpx(self.gpx)
        self.photo = Image.new('RGB', (900, 570), '#234360')
        self.art = Image.new('RGBA', (440, 175))
        ImageDraw.Draw(self.art).rectangle((20, 20, 420, 150), fill='white')

    def test_segments_and_outliers(self):
        data = track.statistics(self.segs, dict(Distance=1.65, ElevationGain=50000, TimeUsed=180000))
        self.assertEqual(data['selected']['duration_s'], 180)
        self.assertEqual(data['selected']['gain_m'], 21)
        self.assertTrue(2400 < data['selected']['distance_m'] < 2800)
        self.assertEqual(len(data['warnings']), 2)
        self.assertIn('(ms)', data['source']['duration_s'])
        route = art.route_png(track.project(self.segs), (255, 120, 56), 3)
        self.assertIsNone(route.crop((690, 0, 850, route.height)).getbbox())

    def test_partial_fallback(self):
        result = track.statistics(self.segs, dict(Distance=2600, ElevationGain=50000, TimeUsed=180))
        self.assertEqual(result['selected'], dict(distance_m=2600, gain_m=21, duration_s=180))
        self.assertIn('(s)', result['source']['duration_s'])
        self.assertEqual(len(result['warnings']), 1)

    def test_missing_fields(self):
        self.gpx.write_text('<gpx><rte><rtept lat="1" lon="0"/><rtept lat="2" lon="0"/></rte></gpx>')
        data = track.statistics(*track.read_gpx(self.gpx))
        self.assertEqual(len(art.metric_text(data['selected'])), 1)

    def test_layout_boundaries(self):
        for w, h, expected in [(13, 10, ('top', True)), (10, 13, ('left', False)),
                               (1, 1, ('top', False)), (.78, 1, ('top', False))]:
            self.assertEqual(layout.arrangements(([], w, h), None, False), [expected])
        self.assertEqual(layout.arrangements(([], 5, 1), 'right', False), [('right', False)])

    def test_default_fits(self):
        for frame in [(900, 570), (1080, 1920), (1000, 1000), (3440, 1440)]:
            for size in [(140, 750), (440, 175), (700, 110)]:
                for w, h in layout.fits(frame, size, None, []):
                    self.assertLessEqual(h/frame[1], .5)
                    self.assertLessEqual(w, frame[0])

    def test_avoid_corner(self):
        photo = Image.new('RGB', (1000, 1000), 'white')
        ImageDraw.Draw(photo).rectangle((0, 0, 129, 129), fill='black')
        plan = layout.choose(layout.background(photo, 'white'), photo.size, self.art,
                             [], None, (.1, .1), 0, [])
        self.assertFalse(layout.is_corner(plan[1], photo.size))

    def test_avoid_people(self):
        f = self.root / 'boxes.json'
        f.write_text('[[0,0,0.5,1]]')
        protected = layout.regions(f, self.photo.size)
        bg = layout.background(self.photo, 'white')
        plan = layout.choose(bg, self.photo.size, self.art, [], None, None, .35, protected)
        self.assertGreaterEqual(plan[1][0], 450)
        poster = art.compose(self.photo, self.art, plan[1], plan[2], protected)
        area = protected[0]
        self.assertIsNone(ImageChops.difference(self.photo.crop(area), poster.crop(area).convert('RGB')).getbbox())
        self.assertIsNone(layout.choose(bg, self.photo.size, self.art, [], None, None, None,
                                        [(0, 0, 900, 570)]))

    def test_manual_override(self):
        plan = layout.choose(layout.background(self.photo, 'white'), self.photo.size,
                             self.art, [], (.5, .5), (1, .6), 0, [])
        self.assertGreater(plan[1][3]/570, .5)
        self.assertTrue(layout.audit(plan, self.photo.size, [], True)['warnings'])

    def invoke(self, folder, *args):
        dest = self.root / folder
        with patch.object(sys, 'argv', ['render', '--out', str(dest), *map(str, args)]):
            with contextlib.redirect_stdout(io.StringIO()):
                render.main(render.options())
        return dest

    def test_overlay_no_space(self):
        self.art.save(self.root/'layer.png')
        self.photo.save(self.root/'bg.png')
        boxes = self.root/'avoid.json'
        boxes.write_text('[[0,0,1,1]]')
        d = self.invoke('blocked', '--overlay', self.root/'layer.png', '--photo',
                        self.root/'bg.png', '--avoid-regions', boxes)
        self.assertFalse((d/'poster.png').exists())
        self.assertEqual(json.loads((d/'placement.json').read_text(encoding='utf-8'))['placement'], 'no_space')

    def test_cli_and_replay(self):
        self.photo.save(self.root/'bg.png')
        args = ['--photo', self.root/'bg.png', '--center', '.35', '.54', '--fit', '.60', '.38', '--shade', '.18']
        d = self.invoke('first', '--gpx', self.gpx, '--layout', 'top', '--row', *args)
        for name in ['sticker.png', 'route.png']:
            with Image.open(d/name) as im:
                self.assertEqual(im.getchannel('A').getextrema(), (0, 255))
        stats = json.loads((d/'stats.json').read_text(encoding='utf-8'))
        self.assertLessEqual(stats['composition']['height_ratio'], .4)
        replay = self.invoke('second', '--overlay', d/'sticker.png', *args)
        self.assertEqual((d/'poster.png').read_bytes(), (replay/'poster.png').read_bytes())

    def test_default_auto_photo(self):
        self.photo.save(self.root/'bg.png')
        d = self.invoke('auto', '--gpx', self.gpx, '--photo', self.root/'bg.png')
        report = json.loads((d/'stats.json').read_text(encoding='utf-8'))
        self.assertTrue(report['row'])
        self.assertEqual(report['layout'], 'top')
        self.assertLessEqual(abs(report['composition']['height_ratio']-.38), .03)
        self.assertFalse(report['composition']['corner'])
        self.assertEqual(report['placement'], 'auto')

    def test_portrait_fallback(self):
        photo = Image.new('RGB', (540, 960), '#225577')
        photo.save(self.root/'portrait.png')
        d = self.invoke('portrait', '--gpx', self.gpx, '--photo', self.root/'portrait.png')
        report = json.loads((d/'stats.json').read_text(encoding='utf-8'))
        self.assertLessEqual(report['composition']['height_ratio'], .40)
        self.assertGreaterEqual(report['composition']['height_ratio'], .35)
        self.assertFalse(report['row'])
