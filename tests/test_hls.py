"""Synthetic audiovisual source; does not test scrcpy or physical Shield."""
import shutil, os, subprocess as sp, tempfile, unittest, time
from pathlib import Path
import app

@unittest.skipUnless(shutil.which('ffmpeg') and shutil.which('ffprobe'),'FFmpeg unavailable')
class HLS(unittest.TestCase):
    def test_fifo_to_hls(self):
        with tempfile.TemporaryDirectory() as d:
            folder=Path(d); fifo=folder/'stream.mkv'; os.mkfifo(fifo)
            consumer=sp.Popen(app.ffmpeg_command(fifo,folder),stdout=sp.DEVNULL,stderr=sp.PIPE)
            producer=sp.Popen(['ffmpeg','-nostdin','-hide_banner','-loglevel','error','-f','lavfi','-i','testsrc2=size=320x180:rate=25','-f','lavfi','-i','sine=frequency=440:sample_rate=48000','-t','8','-c:v','libx264','-preset','ultrafast','-g','25','-c:a','aac','-f','matroska','-y',str(fifo)],stderr=sp.PIPE)
            try:
                _,err=producer.communicate(timeout=20);self.assertEqual(producer.returncode,0,err.decode())
                _,err=consumer.communicate(timeout=20);self.assertEqual(consumer.returncode,0,err.decode())
                playlist=(folder/'live.m3u8').read_text();self.assertIn('#EXTINF:',playlist)
                for line in playlist.splitlines():
                    if line and not line.startswith('#'):self.assertRegex(line,r'^seg\d{9}\.ts$')
                segment=next(folder.glob('seg*.ts'))
                output=sp.check_output(['ffprobe','-v','error','-show_entries','stream=codec_name','-of','csv=p=0',str(segment)]).decode()
                self.assertIn('h264',output);self.assertIn('aac',output)
            finally:
                app.terminate(producer);app.terminate(consumer)

    def test_video_only_remux_drops_audio_even_if_input_contains_it(self):
        with tempfile.TemporaryDirectory() as d:
            folder=Path(d); source=folder/'source.mkv'
            sp.run(['ffmpeg','-nostdin','-hide_banner','-loglevel','error','-f','lavfi','-i','testsrc2=size=160x90:rate=25','-f','lavfi','-i','sine=frequency=440','-t','4','-c:v','libx264','-preset','ultrafast','-g','25','-c:a','aac',str(source)],check=True,timeout=20)
            sp.run(app.ffmpeg_command(source,folder,False),check=True,timeout=20)
            segment=next(folder.glob('seg*.ts'))
            codecs=sp.check_output(['ffprobe','-v','error','-show_entries','stream=codec_name','-of','csv=p=0',str(segment)]).decode()
            self.assertIn('h264',codecs)
            self.assertNotIn('aac',codecs)

    def test_segments_before_producer_exits(self):
        with tempfile.TemporaryDirectory() as d:
            folder=Path(d); fifo=folder/'stream.mkv'; os.mkfifo(fifo)
            consumer=sp.Popen(app.ffmpeg_command(fifo,folder),stdout=sp.DEVNULL,stderr=sp.DEVNULL)
            producer=sp.Popen(['ffmpeg','-nostdin','-hide_banner','-loglevel','error','-re','-f','lavfi','-i','testsrc2=size=320x180:rate=25','-re','-f','lavfi','-i','sine=frequency=440:sample_rate=48000','-t','14','-c:v','libx264','-preset','ultrafast','-g','25','-c:a','aac','-f','matroska','-y',str(fifo)],stderr=sp.DEVNULL)
            try:
                deadline=time.monotonic()+12
                while not (folder/'live.m3u8').exists() and time.monotonic()<deadline and producer.poll() is None: time.sleep(.2)
                self.assertTrue((folder/'live.m3u8').exists(),'No HLS playlist while source was live')
                self.assertIsNone(producer.poll(),'Source ended before live playlist was available')
                self.assertIn('#EXTINF:',(folder/'live.m3u8').read_text())
            finally:
                app.terminate(producer); app.terminate(consumer)
