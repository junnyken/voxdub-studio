"""Compiler identity only: real zip loaders, no Windows/PyInstaller claim."""
import hashlib
import importlib.util
from pathlib import Path
import py_compile
import sys
import zipfile
import zipimport

import pytest

from autodub import quick_template as qt
from autodub import template_studio as ts


def loaded_compiler(tmp_path, monkeypatch, *, frozen):
    """Import real source zip or sourceless zip bytecode (PYZ-like API)."""
    name = '_quick_identity_fixture'
    raw = Path(qt.__file__).read_bytes()
    archive = tmp_path / 'compiler.zip'
    with zipfile.ZipFile(archive, 'w') as out:
        if frozen:
            source = tmp_path / 'build.py'
            source.write_bytes(raw)
            bytecode = tmp_path / 'build.pyc'
            py_compile.compile(str(source), cfile=str(bytecode), doraise=True)
            out.write(bytecode, name + '.pyc')
            source.unlink()
            bytecode.unlink()
        else:
            out.writestr(name + '.py', raw)
    loader = zipimport.zipimporter(str(archive))
    spec = importlib.util.spec_from_loader(name, loader)
    module = importlib.util.module_from_spec(spec)
    monkeypatch.setitem(sys.modules, name, module)
    loader.exec_module(module)
    monkeypatch.setattr(sys, 'frozen', frozen, raising=False)
    bundle = tmp_path / 'bundle'
    bundled_source = bundle / 'autodub' / 'quick_template.py'
    bundled_source.parent.mkdir(parents=True)
    bundled_source.write_bytes(raw)
    monkeypatch.setattr(sys, '_MEIPASS', str(bundle), raising=False)
    return module, raw, bundled_source


def compiler_input(tmp_path):
    # Synthetic compiler evidence only: no render/decode attestation.
    raw = b'compiler-only fixture'
    (tmp_path / 'one.png').write_bytes(raw)
    digest = hashlib.sha256(raw).hexdigest()
    project = dict(
        schema_version='voxdub.quick-project.v1', revision=0,
        profile=dict(id='product-clean', version=1, sha256=qt.PROFILE_SHA256),
        media=['one'], assets={'one': dict(
            path='one.png', kind='image', size=len(raw), sha256=digest,
            declaration=dict(source='fixture', owner='test', license='owned',
                             consent=True, ai_origin=False))},
        text={}, brand={}, edits={}, audio={'mode': 'none'})
    evidence = dict(
        schema_version='voxdub.quick-media-evidence.v1',
        project_sha256=ts._hash(project),
        assets={'one': dict(sha256=digest, kind='image', width=64, height=96, probe={})},
        tool_versions=dict(ffmpeg='synthetic', ffprobe='synthetic'))
    return project, evidence


@pytest.mark.parametrize('frozen', [False, True])
def test_exact_source_identity_and_deterministic_recompile(tmp_path, monkeypatch, frozen):
    module, raw, _ = loaded_compiler(tmp_path, monkeypatch, frozen=frozen)
    assert not Path(module.__file__).is_file()
    project, evidence = compiler_input(tmp_path)
    kwargs = dict(asset_root=tmp_path, media_evidence=evidence)
    plan = module.compile_quick_project(project, **kwargs)
    assert plan['compiler_version'] == 'voxdub.quick-compiler.v1'
    assert plan['compiler_sha256'] == hashlib.sha256(raw).hexdigest()
    assert plan == module.compile_quick_project(project, **kwargs)
    assert module.validate_quick_plan(plan, project, **kwargs) == plan
    assert plan == qt.compile_quick_project(project, **kwargs)
    plan['compiler_sha256'] = '0' * 64
    with pytest.raises(ts.TemplateStudioError, match='STALE_PLAN'):
        module.validate_quick_plan(plan, project, **kwargs)


@pytest.mark.parametrize('mutation', ['missing', 'different-code', 'invalid-source'])
def test_frozen_identity_fails_closed(tmp_path, monkeypatch, mutation):
    module, raw, source = loaded_compiler(tmp_path, monkeypatch, frozen=True)
    if mutation == 'missing':
        source.unlink()
    elif mutation == 'different-code':
        source.write_bytes(raw + b'\nCOMPILER_VERSION = "changed"\n')
    else:
        source.write_bytes(b'not valid python !!!')
    project, evidence = compiler_input(tmp_path)
    with pytest.raises(ts.TemplateStudioError, match='COMPILER_IDENTITY_UNAVAILABLE'):
        module.compile_quick_project(project, asset_root=tmp_path, media_evidence=evidence)


def test_missing_loader_identity_fails_closed(monkeypatch):
    monkeypatch.setattr(qt, '__spec__', None)
    with pytest.raises(ts.TemplateStudioError, match='COMPILER_IDENTITY_UNAVAILABLE'):
        qt._compiler_sha256()


def test_source_identity_keeps_exact_byte_hash():
    assert qt._compiler_sha256() == hashlib.sha256(Path(qt.__file__).read_bytes()).hexdigest()
