from ab_measurement import summarize_manifest, validate_manifest


def test_ab_manifest_blocks_missing_observations(tmp_path):
    p=tmp_path/'ab.json'; p.write_text('{"schema":"voxdub.ab-measurement.v1","variants":[{"id":"a","observations":null},{"id":"b","observations":null}]}')
    result=summarize_manifest(str(p)); assert result['status']=='blocked'; assert result['observed_variants']==0


def test_ab_manifest_rejects_invalid_ranges():
    data={'schema':'voxdub.ab-measurement.v1','variants':[{'id':'a','observations':{'impressions':10,'views':11}},{'id':'b','observations':{}}]}
    assert validate_manifest(data)
