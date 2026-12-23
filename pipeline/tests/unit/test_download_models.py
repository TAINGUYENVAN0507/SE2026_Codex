"""Test download-models (AI-16) với Hub giả: thiếu token, token sai, chưa đồng ý điều kiện."""

import io

import pytest

from meeting_pipeline import cli, models
from meeting_pipeline.models import EXIT_FAILED, EXIT_OK, ModelCheckError, ModelSpec, prepare

TOKEN = "hf_CANARYSECRET123"
SPECS = [
    ModelSpec("ASR large-v3-turbo", "mobiuslabsgmbh/faster-whisper-large-v3-turbo", gated=False),
    ModelSpec("diarization", "pyannote/speaker-diarization-community-1", gated=True),
]


class FakeHub:
    def __init__(self, token=TOKEN, bad_token=False, not_accepted=(), not_cached=()):
        self.token = token
        self.bad_token = bad_token
        self.not_accepted = set(not_accepted)
        self.not_cached = set(not_cached)
        self.downloads: list[tuple[str, str | None, bool]] = []

    def get_token(self):
        return self.token

    def check_token(self, token):
        if self.bad_token:
            raise ModelCheckError("HF_TOKEN không hợp lệ hoặc đã bị thu hồi")

    def check_access(self, repo, token):
        if repo in self.not_accepted:
            raise ModelCheckError(f"tài khoản chưa đồng ý điều kiện của {repo}")

    def download(self, spec, token, local_only):
        repo = spec.repo
        if local_only and repo in self.not_cached:
            raise ModelCheckError(f"chưa có {repo} trong cache")
        self.downloads.append((repo, token, local_only))


def run(hub, check_only=False):
    out = io.StringIO()
    code = prepare(SPECS, hub, check_only=check_only, out=out)
    text = out.getvalue()
    assert TOKEN not in text
    return code, text


def test_downloads_every_model_and_sends_the_token_only_to_gated_repos():
    hub = FakeHub()
    code, text = run(hub)
    assert code == EXIT_OK
    assert hub.downloads == [(SPECS[0].repo, None, False), (SPECS[1].repo, TOKEN, False)]
    assert text.count("ok:") == 2


def test_missing_token_explains_how_to_fix():
    hub = FakeHub(token=None)
    code, text = run(hub)
    assert code == EXIT_FAILED
    assert "HF_TOKEN" in text and "https://huggingface.co/pyannote/" in text
    assert hub.downloads == []


def test_invalid_token_fails_before_downloading():
    hub = FakeHub(bad_token=True)
    code, text = run(hub)
    assert code == EXIT_FAILED and "không hợp lệ" in text
    assert hub.downloads == []


def test_terms_not_accepted_fails_but_asr_still_downloads():
    hub = FakeHub(not_accepted={SPECS[1].repo})
    code, text = run(hub)
    assert code == EXIT_FAILED
    assert "chưa đồng ý điều kiện" in text
    assert [repo for repo, *_ in hub.downloads] == [SPECS[0].repo]


def test_check_mode_reads_cache_only():
    hub = FakeHub(not_cached={SPECS[0].repo})
    code, text = run(hub, check_only=True)
    assert code == EXIT_FAILED
    assert "chưa có" in text and "ok: diarization" in text
    assert all(local for *_, local in hub.downloads)


def test_cli_subcommand_calls_models_main(monkeypatch):
    seen = []
    monkeypatch.setattr(
        models, "main", lambda check_only=False, only=None: seen.append((check_only, only)) or 0
    )
    assert cli.main(["download-models", "--check"]) == 0
    assert cli.main(["download-models", "--only", "asr"]) == 0
    assert seen == [(True, None), (False, "asr")]


def test_only_asr_needs_no_token():
    """Image suy luận tải Whisper lúc build, không có HF_TOKEN."""
    hub = FakeHub(token=None)
    out = io.StringIO()
    assert prepare(models.select_specs(SPECS, "asr"), hub, out=out) == EXIT_OK
    assert hub.downloads == [(SPECS[0].repo, None, False)]


def test_second_asr_model_is_pinned_and_can_be_left_out(monkeypatch):
    pytest.importorskip("faster_whisper")
    monkeypatch.delenv("ASR_SECOND", raising=False)
    [_, second, _] = models.model_specs()
    assert second.repo == "g-group-ai-lab/gipformer1.5-68M-rnnt"
    assert len(second.revision) == 40 and "encoder.int8.onnx" in second.files
    assert not second.gated and "phi thương mại" in second.name
    monkeypatch.setenv("ASR_SECOND", "none")
    assert [s.gated for s in models.model_specs()] == [False, True]


def test_real_hub_reports_a_partly_downloaded_model(tmp_path, monkeypatch):
    hub_module = pytest.importorskip("huggingface_hub")
    seen = {}

    def snapshot(repo, **kw):
        seen.update(kw, repo=repo)
        return str(tmp_path)

    monkeypatch.setattr(hub_module, "snapshot_download", snapshot)
    spec = ModelSpec("m", "org/m", gated=False, revision="abc", files=("a.onnx", "tokens.txt"))
    (tmp_path / "a.onnx").touch()
    with pytest.raises(ModelCheckError, match="thiếu file"):
        models.HuggingFaceHub().download(spec, None, True)
    (tmp_path / "tokens.txt").touch()
    models.HuggingFaceHub().download(spec, None, True)
    assert seen["revision"] == "abc" and seen["allow_patterns"] == ["a.onnx", "tokens.txt"]
    assert seen["local_files_only"] is True


def test_only_diarize_selects_the_gated_model():
    assert models.select_specs(SPECS, "diarize") == [SPECS[1]]
    assert models.select_specs(SPECS, None) == SPECS


def test_real_hub_translates_errors_without_leaking_the_token():
    hub_errors = pytest.importorskip("huggingface_hub.errors")
    import httpx2

    hub = models.HuggingFaceHub()
    request = httpx2.Request("GET", f"https://huggingface.co/api/whoami?token={TOKEN}")
    response = httpx2.Response(401, request=request)

    def raise_(exc):
        def fn():
            raise exc

        return fn

    cases = [
        (hub_errors.GatedRepoError(f"gated {TOKEN}", response=response), "chưa đồng ý"),
        (hub_errors.HfHubHTTPError(f"401 {TOKEN}", response=response), "không hợp lệ"),
        (ConnectionError(TOKEN), "không kết nối được"),
    ]
    for exc, message in cases:
        with pytest.raises(ModelCheckError, match=message) as info:
            hub._call("pyannote/x", raise_(exc))
        assert TOKEN not in str(info.value)
