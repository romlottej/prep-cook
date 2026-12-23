"""What the program reads from a file."""
from machine.media import probe
def test_pictures_hidden_by_a_quick_cut_are_not_counted(clip, tmp_path):
    import subprocess
    p = tmp_path / 'cut.mp4'; subprocess.run(['ffmpeg', '-v', 'error', '-y', '-ss', '1.2', '-i', str(clip('whole.mp4', seconds=4)), '-c', 'copy', str(p)], check=True); assert probe(p).frames == 70
