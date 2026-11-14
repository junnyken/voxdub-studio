import json

from autodub.cli import main


def test_marketing_release_check_returns_blocked_without_approval(tmp_path, capsys):
    video=tmp_path/'v.mp4'; video.write_bytes(b'x')
    quality=tmp_path/'q.json'; quality.write_text(json.dumps({'ready_for_release': True}))
    metadata=tmp_path/'m.json'; metadata.write_text(json.dumps({
        'source_partner_assets_used': False, 'offer_used': 'x', 'requires_review': ['brand']
    }))
    rc=main(['marketing-release-check','--video',str(video),'--quality',str(quality),
             '--metadata',str(metadata),'--output',str(tmp_path/'out.json')])
    assert rc == 2
    assert json.loads((tmp_path/'out.json').read_text())['ready_for_release'] is False
